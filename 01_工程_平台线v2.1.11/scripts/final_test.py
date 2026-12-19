#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
产品轨总测（01_工程）——交付前最后一道自检。

原则：
  · 全程跑在库副本上（WB_DB 指向 data/_final_test/workbench.db），主库一字节不动
  · 覆盖 12 张表的增删改查、四条主流程、备份/演练/清理、静态资源、鉴权
  · 结果同时出 JSON（给机器）与 MD（给人看）

用法：
    python scripts/final_test.py
"""
import json
import os
import shutil
import socket
import sqlite3
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

SCRIPTDIR = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.dirname(SCRIPTDIR)
APPDIR = os.path.join(PROJ, "app")
ROOT = os.path.dirname(PROJ)
TESTDIR = os.path.join(PROJ, "data", "_final_test")
OUT = os.path.join(ROOT, "evidence", "YS08_产品总测")

_results = []


def ck(group, name, ok, actual, expect=""):
    _results.append({"group": group, "name": name, "ok": bool(ok),
                     "actual": str(actual)[:200], "expect": str(expect)[:200]})
    print(f"  {'✅' if ok else '❌'} {group} | {name}"
          + ("" if ok else f"\n      实际={str(actual)[:160]}  期望={expect}"))


def free_port(start=8930):
    for p in range(start, start + 40):
        with socket.socket() as s:
            try:
                s.bind(("127.0.0.1", p))
                return p
            except OSError:
                continue
    raise RuntimeError("无空闲端口")


def req(port, method, path, body=None, token=None):
    url = f"http://127.0.0.1:{port}{path}"
    h = {"Content-Type": "application/json"}
    if token:
        h["Authorization"] = "Bearer " + token
        h["X-WB-Token"] = token
    data = json.dumps(body, ensure_ascii=False).encode() if body is not None else None
    r = urllib.request.Request(url, data=data, headers=h, method=method)
    try:
        with urllib.request.urlopen(r, timeout=20) as resp:
            raw = resp.read()
            try:
                return resp.status, json.loads(raw), resp.headers
            except Exception:
                return resp.status, raw, resp.headers
    except urllib.error.HTTPError as e:
        raw = e.read()
        try:
            return e.code, json.loads(raw), e.headers
        except Exception:
            return e.code, raw, e.headers


def wait_up(port, timeout=25):
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            st, _, _ = req(port, "GET", "/api/ping")
            if st == 200:
                return True
        except Exception:
            pass
        time.sleep(0.4)
    return False


def reset_test_pin(db_path, sn, pin):
    """v2.1.11：把**副本库**里的测试账号口令重置为文档记载的初始口令。

    为什么要有这一步：本脚本复制的是活库，而活库里傅钰的口令早就按 FR-201 首登改密
    改过了（pin_set_at 会变）。脚本再拿硬编码的 HTA1101 去登录，必然 401，于是整轮
    22 项全红——看着像服务崩了，其实是测试夹具依赖了一个只存在于文档里的口令。
    只在副本上改，主库一字节不动。
    """
    import hashlib
    import secrets as _secrets
    salt = _secrets.token_hex(8)
    h = hashlib.sha256((salt + pin).encode("utf-8")).hexdigest()
    c = sqlite3.connect(db_path)
    try:
        c.execute("UPDATE team_members SET pin_hash=?, pin_fail=0, lock_until=NULL, "
                  "must_change_pin=0 WHERE login_sn=?", (f"{salt}${h}", sn))
        c.execute("DELETE FROM auth_lock WHERE login_sn=?", (sn,))
        c.commit()
    finally:
        c.close()


def main():
    os.makedirs(OUT, exist_ok=True)
    os.makedirs(TESTDIR, exist_ok=True)

    src_db = os.path.join(PROJ, "data", "workbench.db")
    tst_db = os.path.join(TESTDIR, "workbench.db")
    if os.path.exists(tst_db):
        os.remove(tst_db)
    shutil.copy2(src_db, tst_db)
    reset_test_pin(tst_db, "HT-A-01", "HTA1101")     # 只在副本上重置，主库不动
    print(f"库副本: {tst_db}  ({os.path.getsize(tst_db)/1024:.0f} KB)\n")

    port = free_port()
    env = dict(os.environ, WB_PORT=str(port), WB_HOST="127.0.0.1",
               WB_NO_BROWSER="1", WB_DB=tst_db)
    log = open(os.path.join(TESTDIR, "server.log"), "w", encoding="utf-8")
    proc = subprocess.Popen([sys.executable, os.path.join(APPDIR, "server.py")],
                            env=env, stdout=log, stderr=subprocess.STDOUT)
    if not wait_up(port):
        proc.terminate()
        print("❌ 服务起不来，看", os.path.join(TESTDIR, "server.log"))
        return 2
    print(f"服务已起: http://127.0.0.1:{port}\n")

    try:
        # ---------- 1. 基础可用 ----------
        print("【1. 基础可用】")
        st, d, _ = req(port, "GET", "/api/ping")
        ck("1 基础", "ping 通", st == 200, st, 200)
        st, d, _ = req(port, "GET", "/api/counts")
        counts = (d or {}).get("data") if isinstance(d, dict) else None
        ck("1 基础", "counts 返回各表条数", isinstance(counts, dict) and counts, counts, "dict")

        # ---------- 2. 十二表读 ----------
        print("\n【2. 十二张表都能读】")
        tables = ["projects", "tasks", "materials", "knowledge", "logs",
                  "resources", "members", "report_packs", "reports",
                  "import_batches", "app_meta"]
        c_live = sqlite3.connect(tst_db)
        # v2.1.8 DEF-E06：/api/list 收口为登录可读，读表前先拿令牌
        st0, d0, _ = req(port, "POST", "/api/login",
                         {"login_sn": "HT-A-01", "pin": "HTA1101"})
        tok_early = (d0 or {}).get("data", {}).get("token") if isinstance(d0, dict) else None
        for t in tables:
            st, d, _ = req(port, "GET", f"/api/list?table={t}", token=tok_early)
            api_n = len((d or {}).get("data") or []) if isinstance(d, dict) else -1
            db_n = c_live.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
            ck("2 表", f"{t} 接口条数==库条数", st == 200 and api_n == db_n,
               f"api={api_n} db={db_n}", "相等")
        # 审计表走专用接口（v2.1.5 起需登录，DEF-018），不走 /api/list
        st0, d0, _ = req(port, "POST", "/api/login", {"login_sn": "HT-A-01", "pin": "HTA1101"})
        tok_early = (d0 or {}).get("data", {}).get("token") if isinstance(d0, dict) else None
        st, d, _ = req(port, "GET", "/api/audit?limit=500", token=tok_early)
        au2 = (d or {}).get("data") or []
        db_au = c_live.execute("SELECT COUNT(*) FROM audit_log").fetchone()[0]
        ck("2 表", "audit_log 审计接口可用", st == 200 and isinstance(au2, list),
           f"{st} 返回{len(au2)} 库{db_au}", "200+list")
        c_live.close()

        # ---------- 3. 鉴权 ----------
        print("\n【3. 鉴权（写操作必须带令牌）】")
        st, d, _ = req(port, "GET", "/api/whoami")
        ck("3 鉴权", "未登录 whoami 不报 500", st in (200, 401, 403), st, "200/401/403")
        st, d, _ = req(port, "POST", "/api/upsert",
                       {"table": "tasks", "row": {"task_id": "HACK", "title": "越权"}})
        ck("3 鉴权", "未登录写操作被拒", st in (401, 403), st, "401/403")
        st, d, _ = req(port, "POST", "/api/login", {"login_sn": "HT-A-01", "pin": "HTA1101"})
        tok = (d or {}).get("data", {}).get("token") if isinstance(d, dict) else None
        ck("3 鉴权", "六人 SN 可登录", st == 200 and bool(tok), f"{st} token={'有' if tok else '无'}", "200")
        st, d, _ = req(port, "POST", "/api/login", {"login_sn": "HT-A-01", "pin": "wrong"})
        ck("3 鉴权", "错误口令被拒", st in (400, 401, 403), st, "401/403")
        st, d, _ = req(port, "GET", "/api/audit", token=tok)
        au = (d or {}).get("data") if isinstance(d, dict) else None
        ck("3 鉴权", "审计记录了登录动作",
           isinstance(au, list) and any("登录" in str(x.get("action", "")) for x in au),
           len(au) if isinstance(au, list) else au, "含登录")
        st, d, _ = req(port, "GET", "/api/audit")
        ck("3 鉴权", "未登录读审计被拒（DEF-018）", st in (401, 403), st, "401/403")

        # ---------- 4. 主流程一：任务三处同步（U02） ----------
        print("\n【4. 主流程一 · 改一条任务，三处同步】")
        st, d, _ = req(port, "GET", "/api/list?table=tasks", token=tok)
        tasks = (d or {}).get("data") or []
        target = tasks[0] if tasks else None
        ck("4 U02", "任务表非空", bool(target), len(tasks), ">0")
        if target:
            tid = target.get("task_id")
            old_status = target.get("status")
            new_status = "已完成" if old_status != "已完成" else "进行中"
            row = dict(target)
            row["status"] = new_status
            st, d, _ = req(port, "POST", "/api/upsert",
                           {"table": "tasks", "row": row, "changed_by": "M1"}, token=tok)
            ck("4 U02", "改任务成功", st == 200, st, 200)
            st, d, _ = req(port, "GET", "/api/get?table=tasks&pk="
                           + urllib.parse.quote(json.dumps({"task_id": tid})))
            got = (d or {}).get("data") if isinstance(d, dict) else None
            ck("4 U02", "① 任务表已改", got and got.get("status") == new_status,
               got.get("status") if got else None, new_status)
            st, d, _ = req(port, "GET", "/api/audit", token=tok)
            au = (d or {}).get("data") or []
            ck("4 U02", "② 审计有这次改动",
               any("修改数据" in str(x.get("action", ""))
                   and str(tid) in (str(x.get("target", "")) + str(x.get("detail", "")))
                   for x in au),
               [(x.get("action"), x.get("target")) for x in au][-2:], f"含 {tid}")
            cc = sqlite3.connect(tst_db)
            try:
                chg = cc.execute("SELECT COUNT(*) FROM material_history").fetchone()[0]
            except sqlite3.Error:
                chg = -1
            cc.close()
            ck("4 U02", "③ 变更留痕表 material_history 可读", chg >= 0, chg, "≥0")

        # ---------- 5. 主流程二：物资台账 ----------
        print("\n【5. 主流程二 · 物资台账】")
        st, d, _ = req(port, "GET", "/api/list?table=materials", token=tok)
        mats = (d or {}).get("data") or []
        ck("5 物资", "物资表非空", len(mats) > 0, len(mats), ">0")
        if mats:
            m = dict(mats[0])
            old_qty = m.get("qty")
            m["qty"] = (old_qty or 0) + 1 if isinstance(old_qty, int) else 1
            st, d, _ = req(port, "POST", "/api/upsert",
                           {"table": "materials", "row": m, "changed_by": "M1"}, token=tok)
            ck("5 物资", "改物资数量成功", st == 200, st, 200)
            st, d, _ = req(port, "GET", "/api/get?table=materials&pk="
                           + urllib.parse.quote(json.dumps({"material_id": m.get("material_id")})))
            got = (d or {}).get("data") if isinstance(d, dict) else None
            ck("5 物资", "数量已落库", got and got.get("qty") == m["qty"],
               got.get("qty") if got else None, m["qty"])

        # 物资改动必须留痕（U06 验收点）
        cc = sqlite3.connect(tst_db)
        try:
            h = cc.execute("SELECT COUNT(*) FROM material_history").fetchone()[0]
        except sqlite3.Error:
            h = -1
        cc.close()
        ck("5 物资", "改数量写入了 material_history", h > 0, h, ">0")

        # ---------- 6. 主流程三：知识库检索 + 历史版本 ----------
        print("\n【6. 主流程三 · 知识库检索（含历史版本口径）】")
        st, d, _ = req(port, "GET", "/api/list?table=knowledge", token=tok)
        kb = (d or {}).get("data") or []
        ck("6 知识", "知识表非空", len(kb) > 0, len(kb), ">0")
        # KB-T02：默认口径只命中当前有效，且返回片段与命中位置
        st, d, _ = req(port, "GET", "/api/knowledge/search?q=" + urllib.parse.quote("先登记"))
        hit0 = (d or {}).get("data") or []
        ck("6 知识", "KB-T02 搜「先登记」默认命中 1 条", st == 200 and len(hit0) == 1, len(hit0), 1)
        ck("6 知识", "KB-T02 命中 KB02@v2",
           bool(hit0) and hit0[0]["knowledge_id"] == "KB02" and hit0[0]["version"] == "v2",
           (hit0[0]["knowledge_id"] + "@" + hit0[0]["version"]) if hit0 else None, "KB02@v2")
        ck("6 知识", "KB-T02 命中位置=正文",
           bool(hit0) and hit0[0].get("hit_in") == "正文",
           hit0[0].get("hit_in") if hit0 else None, "正文")
        ck("6 知识", "KB-T02 返回片段且含关键词",
           bool(hit0) and "先登记" in (hit0[0].get("snippet") or ""),
           (hit0[0].get("snippet") or "")[:40] if hit0 else None, "含「先登记」")
        ck("6 知识", "不吐整篇正文",
           bool(hit0) and "body" not in hit0[0], list(hit0[0].keys())[:6] if hit0 else None, "无 body 字段")

        # KB-T06：勾「包含历史版本」后 v2 + v1 并列
        st, d, _ = req(port, "GET", "/api/knowledge/search?q=" + urllib.parse.quote("先登记") + "&history=1")
        hit1 = (d or {}).get("data") or []
        ck("6 知识", "KB-T06 含历史命中 2 行", st == 200 and len(hit1) == 2, len(hit1), 2)
        vers = sorted(x["version"] for x in hit1)
        ck("6 知识", "KB-T06 是 v1+v2 两版", vers == ["v1", "v2"], vers, "['v1','v2']")
        ck("6 知识", "KB-T06 v1 标注为同ID其他版本",
           any(x["version"] == "v1" and x.get("hit_in") == "同ID其他版本" for x in hit1),
           [(x["version"], x.get("hit_in")) for x in hit1], "v1→同ID其他版本")

        # 搜不到返空，不编造
        st, d, _ = req(port, "GET", "/api/knowledge/search?q=" + urllib.parse.quote("不存在的词条XYZ"))
        hit2 = (d or {}).get("data") or []
        ck("6 知识", "检索无结果时返空不编造", st == 200 and len(hit2) == 0, len(hit2), 0)
        st, d, _ = req(port, "GET", "/api/knowledge/search?q=")
        ck("6 知识", "空关键词返空", st == 200 and len(((d or {}).get("data") or [])) == 0,
           len(((d or {}).get("data") or [])), 0)

        # ---------- 7. 主流程四：日报 ----------
        print("\n【7. 主流程四 · 日报】")
        st, d, _ = req(port, "GET", "/api/list?table=logs", token=tok)
        logs = (d or {}).get("data") or []
        ck("7 日报", "日志表非空", len(logs) > 0, len(logs), ">0")
        st, d, _ = req(port, "GET", "/api/overview")
        ov = (d or {}).get("data") if isinstance(d, dict) else None
        ck("7 日报", "总览返回统计", isinstance(ov, dict) and ov, type(ov).__name__, "dict")

        # ---------- 8. 备份 / 演练 / 清理 ----------
        print("\n【8. 备份 · 演练 · 清理演示数据】")
        st, d, _ = req(port, "POST", "/api/backup",
                       {"operator": "M1", "note": "总测备份", "version": "test"}, token=tok)
        bk = (d or {}).get("data") if isinstance(d, dict) else None
        bid = bk.get("backup_id") if isinstance(bk, dict) else None
        ck("8 备份", "生成备份成功", st == 200 and bool(bid), f"{st} {bid}", "200+id")
        if bid:
            st, d, _ = req(port, "POST", "/api/drill", {"backup_id": bid, "operator": "M1"}, token=tok)
            # DEF-P05 回归：种子六项基准必须全过（按 is_demo=1 计，不是全表）
            # 抽查值（M03/K02）会被前面的物资/任务用例合法改动，故不锁
            _v = ((d or {}).get("data") or {}).get("verify") or []
            _seed = [x for x in _v if str(x.get("项", "")).startswith("种·")]
            _bad = [x for x in _seed if not x.get("通过")]
            ck("8 备份", "隔离恢复演练成功且种子 6 项基准全过",
               st == 200 and len(_seed) == 6 and not _bad,
               f"{st} 基准 {len(_seed)-len(_bad)}/{len(_seed)}" +
               ("；未过：" + "、".join(str(x.get("项")) for x in _bad) if _bad else ""),
               "200 且 6/6")
        st, d, _ = req(port, "POST", "/api/clean_demo", {"confirm": "", "operator": "M1"}, token=tok)
        ck("8 备份", "无确认串的清理被拒", st in (400, 403), st, "400")
        cc = sqlite3.connect(tst_db)
        try:
            demo_n = cc.execute("SELECT COUNT(*) FROM tasks WHERE is_demo=1").fetchone()[0]
        except sqlite3.Error:
            demo_n = -1
        cc.close()
        ck("8 备份", "清理前演示数据仍在", demo_n > 0, demo_n, ">0")

        # ---------- 9. 静态资源 ----------
        print("\n【9. 前端资源完整】")
        for f in ["index.html", "js/core.js", "js/router.js", "style.css"]:
            st, body, _ = req(port, "GET", "/" + f)
            ck("9 前端", f"{f} 可加载", st == 200 and len(body) > 100,
               f"{st} {len(body)}B", "200且>100B")
        js_dir = os.path.join(APPDIR, "static", "js", "views")
        views = sorted(os.listdir(js_dir)) if os.path.isdir(js_dir) else []
        ck("9 前端", "视图文件齐（≥11，含文件区与账号管理）", len(views) >= 11,
           f"{len(views)} 个: {views}", "≥11")

        # ---------- 10. 库结构核对 ----------
        print("\n【10. 库结构】")
        cc = sqlite3.connect(tst_db)
        tabs = sorted(r[0] for r in cc.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"))
        cc.close()
        need = {"projects", "tasks", "materials", "knowledge", "logs", "resources",
                "members", "report_packs", "reports", "import_batches", "app_meta",
                "audit_log", "material_history"}
        missing = sorted(need - set(tabs))
        ck("10 结构", "业务表齐备（13 张）", not missing, f"缺 {missing}" if missing else "齐",
           "无缺失")

        # ---------- 11. DEF-P02 回归：整行回写 ----------
        print("\n【11. DEF-P02 回归 · 读出来改一处再写回】")
        st, d, _ = req(port, "GET", "/api/list?table=tasks&limit=1", token=tok)
        whole = ((d or {}).get("data") or [None])[0]
        if whole:
            whole["status"] = "已完成" if whole.get("status") != "已完成" else "进行中"
            st, d, _ = req(port, "POST", "/api/upsert",
                           {"table": "tasks", "row": whole}, token=tok)
            ck("11 DEF-P02", "任务整行回写不被字段白名单误拒", st == 200, st, 200)
            st, d, _ = req(port, "GET", "/api/get?table=tasks&pk="
                           + urllib.parse.quote(json.dumps({"task_id": whole["task_id"]})))
            got = (d or {}).get("data") if isinstance(d, dict) else None
            ck("11 DEF-P02", "回写后确实落库", got and got.get("status") == whole["status"],
               got.get("status") if got else None, whole["status"])
        st, d, _ = req(port, "POST", "/api/upsert",
                       {"table": "tasks", "row": {"task_id": "A08", "hack_field": 1}}, token=tok)
        ck("11 DEF-P02", "未知字段仍被白名单拦住（修复没把校验架空）",
           st == 400, st, 400)

    finally:
        proc.terminate()
        try:
            proc.wait(timeout=6)
        except subprocess.TimeoutExpired:
            proc.kill()
        log.close()

    # ---------- 汇总 ----------
    ok = sum(1 for r in _results if r["ok"])
    total = len(_results)
    print(f"\n{'='*58}\n总测结果：{ok}/{total} 通过，{total-ok} 失败\n{'='*58}")
    if total - ok:
        print("失败项：")
        for r in _results:
            if not r["ok"]:
                print(f"  · [{r['group']}] {r['name']}  实际={r['actual']}")

    payload = {"at": time.strftime("%Y-%m-%d %H:%M:%S"), "total": total,
               "ok": ok, "fail": total - ok, "items": _results}
    with open(os.path.join(OUT, "final_test_result.json"), "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=1)
    print(f"结果已写 {OUT}/final_test_result.json")
    return 0 if total - ok == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
