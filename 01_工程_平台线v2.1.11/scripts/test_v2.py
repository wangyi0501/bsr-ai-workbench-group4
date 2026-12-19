#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
v2.0 验收用例（V2 系列）—— 在临时副本上跑，不碰主库
用法：python scripts/test_v2.py [--keep]
覆盖：
    V2.1 结构迁移：15 列齐全、索引在位
    V2.2 知识归属：11 行全挂、分布 P01=6/P02=2/P03=3、四条专业资料有署名与引用定位
    V2.3 审计前后值：只记变化字段，变更可对照
    V2.4 项目归档只读：归档后其下任务/知识/日志写入与删除均被拒，恢复后放行
    V2.5 首登改密：新账号 must_change_pin=1 → 登录可见 → 改密后清零
    V2.6 归档不影响读：归档项目数据仍可读
    V2.7 文件区取号与归属：purge 后 ID 不复用、非本人操作被拒（DEF-016/019）
    V2.8 消息通道：建表、写公告留审计、取号不复用（A19）
"""
import json
import os
import sqlite3
import sys
import traceback

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MAIN = os.path.join(ROOT, "data", "workbench.db")
TMP = os.path.join(ROOT, "data", "_t_v2.db")

OK = []


def check(name, cond, detail=""):
    OK.append((name, bool(cond), detail))
    print(f"  {'✓' if cond else '✗'} {name}" + (f"　{detail}" if detail else ""))


def main():
    if not os.path.exists(MAIN):
        print(f"找不到主库：{MAIN}")
        return 2
    if os.path.exists(TMP):
        os.remove(TMP)
    src = sqlite3.connect(MAIN)
    dst = sqlite3.connect(TMP)
    with dst:
        src.backup(dst)
    src.close()
    dst.close()

    os.environ["WB_DB"] = TMP
    sys.path.insert(0, os.path.join(ROOT, "app"))
    import store
    import auth

    assert store.DB_PATH == TMP, store.DB_PATH

    # ---------- V2.1 结构 ----------
    print("\nV2.1 结构迁移")
    con = sqlite3.connect(TMP)
    need = {
        "team_members": ["role_code", "scope_projects", "status", "must_change_pin", "wechat_openid"],
        "audit_log": ["obj_table", "obj_pk", "old_json", "new_json", "legacy"],
        "knowledge": ["project_id", "attribution", "cite_ref"],
        "projects": ["archived_at", "folder"],
    }
    total = 0
    for t, cols in need.items():
        have = [r[1] for r in con.execute(f"PRAGMA table_info({t})")]
        miss = [c for c in cols if c not in have]
        total += len(cols)
        check(f"{t} 五列齐全" if len(cols) == 5 else f"{t} 列齐全", not miss,
              f"缺 {miss}" if miss else f"{len(cols)} 列")
    idx = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='index'")}
    check("索引 ix_audit_obj / ix_kb_project / ix_member_role",
          {"ix_audit_obj", "ix_kb_project", "ix_member_role"} <= idx)
    con.close()

    # ---------- V2.2 知识归属 ----------
    print("\nV2.2 知识归属与署名")
    con = sqlite3.connect(TMP)
    con.row_factory = sqlite3.Row
    kb = [dict(r) for r in con.execute("SELECT * FROM knowledge")]
    con.close()
    unmapped = [k["knowledge_id"] for k in kb if not k["project_id"]]
    check("11 行全部挂项目", len(kb) == 11 and not unmapped,
          f"{len(kb)} 行，未挂 {unmapped or '无'}")
    dist = {}
    for k in kb:
        dist[k["project_id"]] = dist.get(k["project_id"], 0) + 1
    check("分布 P01=6 / P02=2 / P03=3",
          dist.get("P01") == 6 and dist.get("P02") == 2 and dist.get("P03") == 3, str(dist))
    pro = [k for k in kb if k["doc_type"] == "专业资料"]
    check("四条专业资料有署名与引用定位",
          len(pro) == 4 and all(k["attribution"] and k["cite_ref"] for k in pro),
          f"{len(pro)} 条")
    check("中文版标注译者待核对（不编造）",
          any(k["version"] == "v2018-zh" and "待核对" in k["attribution"] for k in pro))
    check("KB02 两个版本同挂 P02",
          {k["project_id"] for k in kb if k["knowledge_id"] == "KB02"} == {"P02"})

    # ---------- V2.3 审计前后值 ----------
    print("\nV2.3 审计前后值")
    con = sqlite3.connect(TMP)
    con.row_factory = sqlite3.Row
    cur_st = con.execute("SELECT status FROM tasks WHERE task_id='K01'").fetchone()["status"]
    con.close()
    new_st = "进行中" if cur_st == "已完成" else "已完成"      # 必须真的翻转，否则不算变化
    r = store.upsert("tasks", {"task_id": "K01", "status": new_st,
                               "updated_at": "2026-11-02T13:40:00+08:00"},
                     changed_by="V2测试")
    chg = r["changed"]
    check("upsert 返回变化字段", set(chg) <= {"status", "updated_at"}, str(list(chg)))
    auth.audit("傅钰", "修改数据", "tasks", "V2.3 用例",
               member_id="M1", actor_sn="HT-A-01", ip="local", authed=1,
               obj_table="tasks", obj_pk='{"task_id": "K01"}',
               old={k: v[0] for k, v in chg.items()},
               new={k: v[1] for k, v in chg.items()})
    con = sqlite3.connect(TMP)
    con.row_factory = sqlite3.Row
    row = con.execute("SELECT obj_table,obj_pk,old_json,new_json,legacy FROM audit_log "
                      "ORDER BY id DESC LIMIT 1").fetchone()
    legacy = con.execute("SELECT COUNT(*) FROM audit_log WHERE legacy=1").fetchone()[0]
    total_a = con.execute("SELECT COUNT(*) FROM audit_log").fetchone()[0]
    con.close()
    old_j = json.loads(row["old_json"] or "{}")
    new_j = json.loads(row["new_json"] or "{}")
    check("审计落 old_json 且只含变化字段",
          old_j.get("status") == cur_st and "title" not in old_j, str(old_j))
    check("审计落 new_json 且与 old 对应",
          new_j.get("status") == new_st and new_j.get("status") != old_j.get("status"), str(new_j))
    check("本次记录 legacy=0", row["legacy"] == 0, f"存量 legacy {legacy}/{total_a}")

    # ---------- V2.4 项目归档只读 ----------
    print("\nV2.4 项目归档只读")
    con = sqlite3.connect(TMP)
    con.row_factory = sqlite3.Row
    t = con.execute("SELECT task_id,status FROM tasks WHERE project_id='P01' "
                    "ORDER BY task_id LIMIT 1").fetchone()
    con.close()
    tid = t["task_id"] if t else "K01"

    store.upsert("projects", {"project_id": "P01", "archived_at": "2026-11-02T13:40:00+08:00"},
                 changed_by="V2测试")
    try:
        store.upsert("tasks", {"task_id": tid, "status": "进行中"}, changed_by="V2测试")
        check("归档后改任务被拒", False, "竟然写成功")
    except store.StoreError as e:
        check("归档后改任务被拒", "已归档" in str(e), str(e)[:40])
    try:
        store.upsert("knowledge", {"knowledge_id": "KB01", "version": "v1",
                                   "cite_ref": "x"}, changed_by="V2测试")
        check("归档后改知识被拒", False, "竟然写成功")
    except store.StoreError as e:
        check("归档后改知识被拒", "已归档" in str(e), str(e)[:40])
    try:
        store.remove("tasks", {"task_id": tid}, changed_by="V2测试")
        check("归档后删任务被拒", False, "竟然删成功")
    except store.StoreError as e:
        check("归档后删任务被拒", "已归档" in str(e), str(e)[:40])

    # ---------- V2.6 归档不影响读 ----------
    rows = store.query("SELECT task_id FROM tasks WHERE project_id='P01'")
    check("归档后项目数据仍可读", len(rows) > 0, f"{len(rows)} 条")

    store.upsert("projects", {"project_id": "P01", "archived_at": ""}, changed_by="V2测试")
    try:
        store.upsert("tasks", {"task_id": tid, "status": t["status"] if t else "进行中"},
                     changed_by="V2测试")
        check("恢复后写入放行", True)
    except store.StoreError as e:
        check("恢复后写入放行", False, str(e)[:40])

    # ---------- V2.5 首登改密 ----------
    print("\nV2.5 首登强制改密")
    import subprocess
    out = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "add_member.py"),
                          "--name", "V2临时账号", "--role", "观察员", "--pin", "246810"],
                         capture_output=True, text=True, env=dict(os.environ, WB_DB=TMP))
    created = out.stdout.strip().splitlines()[0] if out.stdout else ""
    check("开户成功", "已开户" in created, created)
    mid = created.split("｜")[0].replace("已开户：", "").strip() if "｜" in created else ""

    d = auth.login("HT-G-07", "246810", ip="127.0.0.1")
    check("登录返回 must_change_pin=1", d.get("must_change_pin") == 1, str(d.get("must_change_pin")))
    auth.change_pin(d["token"], "246810", "135790")
    d2 = auth.login("HT-G-07", "135790", ip="127.0.0.1")
    check("改密后标记清零", d2.get("must_change_pin") == 0, str(d2.get("must_change_pin")))
    try:
        auth.login("HT-G-07", "246810", ip="127.0.0.1")
        check("旧临时口令失效", False, "旧口令仍可登录")
    except auth.AuthError:
        check("旧临时口令失效", True)

    # ---------- V2.7 文件区：取号与归属（DEF-016/019，v2.1.5） ----------
    print("\nV2.7 文件区取号与归属")
    import base64
    import files as files_mod
    os.environ["WB_ADMIN_SN"] = "HT-A-01"

    f1 = files_mod.upload("v2t_a.txt", base64.b64encode(b"A").decode(), uploaded_by="HT-A-01")
    f2 = files_mod.upload("v2t_b.txt", base64.b64encode(b"B").decode(), uploaded_by="HT-A-01")
    check("两次取号递增", f2["file_id"] != f1["file_id"], f"{f1['file_id']}→{f2['file_id']}")

    files_mod.soft_delete(f1["file_id"], by="HT-A-01")
    files_mod.purge(f1["file_id"], by="HT-A-01")
    f3 = files_mod.upload("v2t_c.txt", base64.b64encode(b"C").decode(), uploaded_by="HT-A-01")
    check("purge 后新号不复用（DEF-016）",
          f3["file_id"] != f1["file_id"] and f3["file_id"] != f2["file_id"],
          f"{f1['file_id']} 已删 → 新号 {f3['file_id']}")
    con = sqlite3.connect(TMP)
    _b = con.execute("SELECT name FROM files WHERE file_id=?", (f2["file_id"],)).fetchone()
    con.close()
    check("旧行未被覆盖", _b is not None and _b[0] == "v2t_b.txt", str(_b))

    try:
        files_mod.soft_delete(f3["file_id"], by="HT-B-02")
        check("非本人删除被拒（DEF-019）", False, "未拦截")
    except files_mod.FileError:
        check("非本人删除被拒（DEF-019）", True)
    files_mod.soft_delete(f3["file_id"], by="HT-A-01")
    check("管理员白名单放行（DEF-019）", True)
    files_mod.purge(f3["file_id"], by="HT-A-01")
    files_mod.soft_delete(f2["file_id"], by="HT-A-01")
    files_mod.purge(f2["file_id"], by="HT-A-01")   # 清场：不留测试文件

    # ---------- V2.8 消息通道：表结构 + 取号不复用（A19，v2.1.6） ----------
    print("\nV2.8 消息通道")
    con = sqlite3.connect(TMP)
    mcols = [r[1] for r in con.execute("PRAGMA table_info(messages)")]
    con.close()
    check("messages 表已建",
          {"msg_id","kind","text","from_sn","from_name","created_at","note"} <= set(mcols),
          str(mcols))

    def _msg_next_seq():
        """与 server.py 同款取号：app_meta 单调序列，COUNT 回落不撞号。"""
        c = sqlite3.connect(TMP)
        try:
            cur = c.execute("SELECT value FROM app_meta WHERE key='messages_seq'").fetchone()
            seq = (int(cur[0]) if cur else
                   c.execute("SELECT COALESCE(MAX(CAST(SUBSTR(msg_id,2) AS INTEGER)),0) FROM messages").fetchone()[0]) + 1
            mid = f"MSG{seq:03d}"
            c.execute("INSERT INTO app_meta(key,value) VALUES('messages_seq',?) "
                      "ON CONFLICT(key) DO UPDATE SET value=excluded.value", (str(seq),))
            c.commit()
        finally:
            c.close()
        return mid

    m1 = _msg_next_seq()
    r = store.upsert("messages", {"msg_id": m1, "kind": "text",
                                  "text": "测试公告一", "from_sn": "HT-A-01",
                                  "from_name": "傅钰", "created_at": auth.now()})
    check("写公告留审计", r["action"] in ("insert", "update"), r["action"])
    c = sqlite3.connect(TMP)
    c.execute("DELETE FROM messages WHERE msg_id=?", (m1,))   # 模拟 purge：制造 COUNT 回落
    c.commit(); c.close()
    m2 = _msg_next_seq()
    check("删除后取号不复用（app_meta 单调序列）", m2 != m1, f"{m1} 已删 → 新号 {m2}")

    # ---------- V2.9 数据层校验与并发（DEF-008/009/E05，v2.1.8） ----------
    print("\nV2.9 数据层校验与并发")
    # ① 日期格式（DEF-008）：2026/13/45 这类脏值必须拦住
    try:
        store.upsert("tasks", {"task_id": "V29BAD", "project_id": "P01",
                               "title": "脏日期", "due_date": "2026/13/45",
                               "status": "待开始", "updated_at": "2026-11-02T09:00:00+08:00"})
        check("非法日期被拒（DEF-008）", False, "未拦截")
    except store.StoreError as e:
        check("非法日期被拒（DEF-008）", "日期格式" in str(e), str(e)[:40])
    check("脏日期未落库", store.get("tasks", {"task_id": "V29BAD"}) is None)

    # ② 空日期转 NULL（不写空串，避免排序把它们顶到最前）
    store.upsert("tasks", {"task_id": "V29NIL", "project_id": "P01",
                           "title": "空日期", "due_date": "", "status": "待开始",
                           "updated_at": "2026-11-02T09:00:00+08:00"})
    _n = store.get("tasks", {"task_id": "V29NIL"})
    check("空日期落库为 NULL（DEF-008）", _n is not None and _n["due_date"] is None,
          str(_n.get("due_date") if _n else None))

    # ③ 同刻不同值：默认推进时间戳，不静默同刻覆盖（DEF-009）
    store.upsert("tasks", {"task_id": "V29CF", "project_id": "P01", "title": "冲突件",
                           "status": "进行中", "updated_at": "2026-11-02T09:00:00+08:00"})
    _r = store.upsert("tasks", {"task_id": "V29CF", "project_id": "P01", "title": "冲突件",
                                "status": "已完成", "updated_at": "2026-11-02T09:00:00+08:00"})
    _after = store.get("tasks", {"task_id": "V29CF"})
    check("同刻不同值默认推进时间戳（DEF-009）",
          _r.get("conflict_bumped") and _after["updated_at"] != "2026-11-02T09:00:00+08:00",
          f"bumped={_r.get('conflict_bumped')} → {_after['updated_at']}")

    # ④ 合并场景：reject 口径必须 409，且旧版本不被改写
    try:
        store.upsert("tasks", {"task_id": "V29CF", "project_id": "P01", "title": "冲突件",
                               "status": "待确认", "updated_at": _after["updated_at"]},
                     on_conflict="reject")
        check("合并冲突返回 409（DEF-009）", False, "未拦截")
    except store.StoreError as e:
        check("合并冲突返回 409（DEF-009）", getattr(e, "code", 0) == 409,
              f"code={getattr(e, 'code', 0)}")
    check("冲突未落库，旧值保留", store.get("tasks", {"task_id": "V29CF"})["status"] == "已完成")

    # ⑤ 必填文本（DEF-011）：空标题不许进库
    try:
        store.upsert("tasks", {"task_id": "V29BLANK", "project_id": "P01", "title": "  ",
                               "status": "待开始", "updated_at": "2026-11-02T09:00:00+08:00"})
        check("空标题被拒（DEF-011）", False, "未拦截")
    except store.StoreError as e:
        check("空标题被拒（DEF-011）", "不能为空" in str(e), str(e)[:30])

    # ⑥ 并发写（DEF-E05）：20 线程同表不同键，不允许出现 readonly/locked
    import threading
    errs = []
    def _w(i):
        try:
            store.upsert("messages", {"msg_id": f"MSG-V29-{i}", "kind": "测试",
                                      "text": f"并发 {i}"})
        except Exception as e:                     # noqa: BLE001
            errs.append(f"{type(e).__name__}:{e}")
    ths = [threading.Thread(target=_w, args=(i,)) for i in range(20)]
    [t.start() for t in ths]
    [t.join() for t in ths]
    check("20 线程并发写全部成功（DEF-E05）", not errs, f"失败 {len(errs)} 次：{errs[:2]}")
    con = sqlite3.connect(TMP)
    _n = con.execute("SELECT COUNT(*) FROM messages WHERE msg_id LIKE 'MSG-V29-%'").fetchone()[0]
    con.close()
    check("并发写入全部落库", _n == 20, f"{_n}/20")

    # 清场
    con = sqlite3.connect(TMP)
    for t, k in (("tasks", "task_id"), ("messages", "msg_id")):
        con.execute(f"DELETE FROM {t} WHERE {k} LIKE 'V29%' OR {k} LIKE 'MSG-V29-%'")
    con.commit(); con.close()

    # ---------- V2.10 队员档案（账号管理，v2.1.9） ----------
    print("\nV2.10 队员档案与账号管理")
    # ① 档案列已迁移到位（12 列，缺一列前端就会显示「待确认」）
    _cols = {r[1] for r in sqlite3.connect(TMP).execute("PRAGMA table_info(members)").fetchall()}
    _need = {"gender", "education", "unit", "phone", "post", "function_tag",
             "ability", "cert", "joined_at", "status", "remark", "updated_at"}
    check("members 档案列齐全（12 列）", _need <= _cols, f"缺 {sorted(_need - _cols)}")

    # ② 档案写入 → 读回一致，且 updated_at 由服务端推进
    store.upsert("members", {"member_id": "V29MEM", "name_code": "测试队员",
                             "gender": "女", "education": "本科", "unit": "测试单位",
                             "phone": "13800001111", "post": "医疗急救",
                             "function_tag": "技术操作", "ability": "急救、驾驶",
                             "cert": "红十字救护员证", "joined_at": "2025-03-08",
                             "status": "在队"}, changed_by="test_v2")
    _m = store.get("members", {"member_id": "V29MEM"})
    check("档案写入读回一致",
          _m and _m["post"] == "医疗急救" and _m["ability"] == "急救、驾驶"
          and _m["joined_at"] == "2025-03-08", str(_m.get("post") if _m else None))
    check("档案 updated_at 由服务端推进", bool(str(_m.get("updated_at") or "").strip()),
          str(_m.get("updated_at"))[:19] if _m else "")

    # ③ 入队日期走同一套日期校验（DEF-008 复用到新列）
    try:
        store.upsert("members", {"member_id": "V29BADD", "name_code": "脏日期",
                                 "joined_at": "2025/03/08"})
        check("档案脏日期被拒", False, "未拦截")
    except store.StoreError as e:
        check("档案脏日期被拒", "日期格式" in str(e), str(e)[:30])

    # ④ 状态枚举给默认值（不写空串，避免列表出现空标签）
    store.upsert("members", {"member_id": "V29DEF", "name_code": "默认状态"})
    _d = store.get("members", {"member_id": "V29DEF"})
    check("档案默认在队状态", (_d.get("status") or "") == "在队", str(_d.get("status")))

    # 清场
    con = sqlite3.connect(TMP)
    con.execute("DELETE FROM members WHERE member_id LIKE 'V29%'")
    con.commit(); con.close()

    # ---------- 汇总 ----------
    bad = [n for n, ok, _ in OK if not ok]
    print(f"\n{'='*46}\nV2 用例 {len(OK) - len(bad)}/{len(OK)} 通过" +
          (f"，失败：{bad}" if bad else "，全部通过"))
    if "--keep" not in sys.argv:
        try:
            os.remove(TMP)
        except OSError:
            pass
    return 0 if not bad else 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        traceback.print_exc()
        print("用例执行异常")
        sys.exit(1)
