#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
v2.0 HTTP 层 E2E 回归（FR-201 / 301 / 302 / 401 / 402 / 404）
覆盖：首登改密链路 ｜ 模块注册表启停 ｜ 文件区上传/下载/回收站 ｜ 白名单 ｜ 归档守卫
用法：python scripts/test_v2_e2e.py
铁律：全部跑在临时副本库上（备份接口复制 + 迁移），跑完自清理，主库零改动。
"""
import base64
import importlib.util
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import time
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PORT = 8893
TMP = os.path.join(ROOT, "data", "_t_e2e.db")
LOG = os.path.join(ROOT, "data", "_t_e2e.log")
BAK = os.path.join(ROOT, "data", "_t_e2e_bak")

ok = total = 0


def check(name, cond, extra=""):
    global ok, total
    total += 1
    ok += 1 if cond else 0
    print(("  ✓ " if cond else "  ✗ ") + name + (("  " + str(extra)) if extra else ""))


def req(p, body=None, tok=None, base=None):
    h = {"Content-Type": "application/json"}
    if tok:
        h["Authorization"] = "Bearer " + tok
    r = urllib.request.Request(base + p,
                               data=(json.dumps(body, ensure_ascii=False).encode()
                                     if body is not None else None),
                               headers=h, method=("POST" if body is not None else "GET"))
    try:
        with urllib.request.urlopen(r, timeout=8) as x:
            return x.status, x.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def jbody(b):
    return json.loads(b.decode())


def main():
    global ok
    base = f"http://127.0.0.1:{PORT}"

    # 0) 临时库：备份接口复制 → 迁移
    if os.path.exists(TMP):
        os.remove(TMP)
    src = sqlite3.connect(os.path.join(ROOT, "data", "workbench.db"))
    dst = sqlite3.connect(TMP)
    with dst:
        src.backup(dst)
    src.close()

    spec = importlib.util.spec_from_file_location("mig", os.path.join(ROOT, "scripts", "migrate_v2.0.py"))
    mig = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mig)
    os.makedirs(BAK, exist_ok=True)
    mig.DB = TMP
    mig.BAK_DIR = BAK
    mig.migrate()

    env = {**os.environ, "WB_DB": TMP}
    r = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "add_member.py"),
                        "--name", "E2E员", "--role", "组员"],
                       capture_output=True, text=True, env=env)
    pin = [l for l in r.stdout.splitlines() if "临时口令" in l][0].split("：")[1].split("　")[0]

    proc = subprocess.Popen([sys.executable, os.path.join(ROOT, "app", "server.py")],
                            env={**env, "WB_PORT": str(PORT), "WB_NO_BROWSER": "1",
                                 "WB_ADMIN_SN": "HT-G-07"},   # DEF-020：模块启停需管理员，测试账号入白名单
                            stdout=open(LOG, "w"), stderr=subprocess.STDOUT)
    time.sleep(3)
    try:
        print("== FR-201 首登改密 ==")
        st, b = req("/api/login", {"login_sn": "HT-G-07", "pin": pin}, base=base)
        tok = jbody(b)["data"]["token"]
        check("登录", st == 200)
        check("登录返回 must_change_pin=1", jbody(b)["data"]["must_change_pin"] == 1)
        st, b = req("/api/whoami", tok=tok, base=base)
        check("whoami 带标记", jbody(b)["data"]["must_change_pin"] == 1)
        st, b = req("/api/change_pin", {"old_pin": pin, "new_pin": "654321"}, tok=tok, base=base)
        check("改密成功", st == 200 and jbody(b)["ok"])
        st, b = req("/api/whoami", tok=tok, base=base)
        check("改密后当前会话标记=0（闸门放行）", jbody(b)["data"]["must_change_pin"] == 0)
        st, b = req("/api/login", {"login_sn": "HT-G-07", "pin": pin}, base=base)
        check("旧口令登录被拒", st != 200, st)

        print("== FR-301/302 模块注册表 ==")
        st, b = req("/api/modules", base=base)
        mods = jbody(b)["data"]
        check("返回 11 项种子模块（含账号管理）", st == 200 and len(mods) == 11
              and any(m["module_key"] == "members" for m in mods), len(mods))
        req("/api/upsert", {"table": "modules", "row": {"module_key": "dashboard", "enabled": 0}}, tok, base)
        st, b = req("/api/modules", base=base)
        d = [m for m in jbody(b)["data"] if m["module_key"] == "dashboard"][0]
        check("停用 enabled=0", d["enabled"] == 0)
        # DEF-020：非白名单成员停模块应被拒
        st2, b2 = req("/api/login", {"login_sn": "HT-B-02", "pin": "1469"}, base=base)
        tok_b = jbody(b2)["data"]["token"] if st2 == 200 else None
        st3, _ = req("/api/upsert", {"table": "modules", "row": {"module_key": "dashboard", "enabled": 0}}, tok_b, base) if tok_b else (0, None)
        if tok_b:
            check("非管理员停模块被拒（DEF-020）", st3 == 403, st3)
        req("/api/upsert", {"table": "modules", "row": {"module_key": "dashboard", "enabled": 1}}, tok, base)
        st, b = req("/api/modules", base=base)
        d = [m for m in jbody(b)["data"] if m["module_key"] == "dashboard"][0]
        check("重新启用（数据未删）", d["enabled"] == 1)

        print("== FR-402/404 文件区 ==")
        content = "黑桃组 E2E 测试文件 " + "x" * 500
        st, b = req("/api/files/upload",
                    {"name": "e2e测试.txt", "data_b64": base64.b64encode(content.encode()).decode(),
                     "project_id": "P01", "note": "E2E"}, tok, base)
        up = jbody(b)
        check("上传成功 F001", st == 200 and up["data"]["file_id"] == "F001", up.get("error", ""))
        st, b = req("/api/files", base=base)
        d = jbody(b)["data"]
        check("active=1 trash=0", len(d["active"]) == 1 and len(d["trash"]) == 0)
        st, b = req("/api/files/F001/download", base=base)
        check("下载内容一致", st == 200 and b.decode() == content)
        st, b = req("/api/files/delete", {"file_id": "F001"}, tok, base)
        check("软删除进回收站", st == 200)
        st, b = req("/api/files", base=base)
        d = jbody(b)["data"]
        check("回收站可见 deleted_at", len(d["trash"]) == 1 and d["trash"][0]["deleted_at"])
        st, b = req("/api/files/F001/download", base=base)
        check("回收站文件仍可下载", st == 200)
        req("/api/files/restore", {"file_id": "F001"}, tok, base)
        st, b = req("/api/files", base=base)
        d = jbody(b)["data"]
        check("恢复回在用列表", len(d["active"]) == 1 and len(d["trash"]) == 0)
        st, b = req("/api/files/upload",
                    {"name": "病毒.exe", "data_b64": base64.b64encode(b"MZ").decode()}, tok, base)
        check("白名单外 .exe 被拒(400)", st == 400, jbody(b).get("error", "")[:36])
        st, b = req("/api/files/upload",
                    {"name": "无扩展名", "data_b64": base64.b64encode(b"x").decode()}, tok, base)
        check("无扩展名被拒(400)", st == 400)
        req("/api/files/delete", {"file_id": "F001"}, tok, base)
        st, b = req("/api/files/purge", {"file_id": "F001"}, tok, base)
        check("彻底删除", st == 200)
        st, b = req("/api/files/F001/download", base=base)
        check("彻底删除后 404", st == 404, st)
        st, b = req("/api/files/purge", {"file_id": "F001"}, tok, base)
        check("再次 purge 拒绝", st == 400)

        print("== FR-401 归档守卫覆盖文件区 ==")
        req("/api/upsert", {"table": "projects",
                            "row": {"project_id": "P02", "archived_at": "2026-11-02T14:20:00+08:00"}}, tok, base)
        st, b = req("/api/files/upload",
                    {"name": "归档项目.txt", "data_b64": base64.b64encode(b"x").decode(),
                     "project_id": "P02"}, tok, base)
        check("归档项目上传被拒", st == 400, jbody(b).get("error", "")[:36])
        st, b = req("/api/upsert", {"table": "projects",
                                    "row": {"project_id": "P02", "archived_at": ""}}, tok, base)
        check("恢复 P02", st == 200)

        print("== A19 消息通道 ==")
        st, b = req("/api/team/messages", base=base)
        check("未登录读消息 401", st == 401, st)
        st, b = req("/api/team/messages", {"text": "E2E 测试公告"}, tok, base)
        check("登录发公告", st == 200 and jbody(b)["data"]["text"] == "E2E 测试公告", st)
        mid = jbody(b)["data"]["msg_id"] if st == 200 else ""
        check("created_at 服务端落值非空", bool(jbody(b).get("data", {}).get("created_at")),
              repr(jbody(b).get("data", {}).get("created_at")))
        st, b = req("/api/team/messages", {"text": ""}, tok, base)
        check("空 text 被拒(400)", st == 400, st)
        st, b = req("/api/team/messages?limit=50", tok=tok, base=base)
        ids = [x["msg_id"] for x in jbody(b)["data"]]
        check("发出的公告在列表里", st == 200 and mid in ids, f"{st} {mid in ids if mid else '-'}")

        # ---------- v2.1.8：读接口收口 / 消息直写补时间 / 合并冲突 409 ----------
        print("== v2.1.8 A岗判责整改 ==")
        st, b = req("/api/list?table=tasks", base=base)
        check("未登录读 /api/list 被拒（DEF-E06）", st in (401, 403), st)
        st, b = req("/api/list?table=tasks", tok=tok, base=base)
        check("登录读 /api/list 正常", st == 200 and isinstance(jbody(b)["data"], list), st)

        st, b = req("/api/upsert", {"table": "messages",
                                    "row": {"msg_id": "MSG-E2E-CT", "kind": "测试",
                                            "text": "脚本直写（不带时间）"}}, tok, base)
        got_ct = (jbody(b).get("data") or {}).get("after", {}).get("created_at", "")
        check("upsert 直写 messages 自动补 created_at（DEF-E08）",
              st == 200 and bool(got_ct), f"{st} {got_ct!r}")

        st, b = req("/api/upsert", {"table": "tasks",
                                    "row": {"task_id": "E2E-CF", "project_id": "P01",
                                            "title": "冲突件", "status": "进行中",
                                            "updated_at": "2026-11-02T09:00:00+08:00"}}, tok, base)
        st2, b2 = req("/api/upsert", {"table": "tasks", "on_conflict": "reject",
                                      "row": {"task_id": "E2E-CF", "project_id": "P01",
                                              "title": "冲突件", "status": "已完成",
                                              "updated_at": "2026-11-02T09:00:00+08:00"}},
                      tok, base)
        check("合并冲突返回 409（DEF-009）", st2 == 409, st2)
        st3, b3 = req("/api/upsert", {"table": "tasks",
                                      "row": {"task_id": "E2E-BAD", "project_id": "P01",
                                              "title": "脏日期", "status": "待开始",
                                              "due_date": "2026/13/45",
                                              "updated_at": "2026-11-02T09:00:00+08:00"}},
                      tok, base)
        check("非法日期返回 400（DEF-008）", st3 == 400, st3)

        print("== 账号管理 / 队员档案（v2.1.9） ==")
        st, b = req("/api/list?table=members", base=base)
        check("未登录读名册被拒（DEF-E06 同口径）", st == 401, st)
        st, b = req("/api/list?table=members", tok=tok, base=base)
        row0 = (jbody(b)["data"] or [{}])[0] if st == 200 else {}
        need = {"gender", "education", "unit", "phone", "post", "function_tag",
                "ability", "cert", "joined_at", "status", "remark", "updated_at"}
        check("名册返回档案字段（12 列）", st == 200 and need <= set(row0.keys()),
              f"{st} 缺 {sorted(need - set(row0.keys()))}")

        st, b = req("/api/upsert", {"table": "members",
                                    "row": {"member_id": "V900", "name_code": "接口测评",
                                            "gender": "男", "post": "绳索技术",
                                            "unit": "测试单位", "phone": "13700001234",
                                            "education": "大专", "cert": "无线电操作证",
                                            "joined_at": "2025-05-06", "status": "在队"}},
                    tok, base)
        after = (jbody(b).get("data") or {}).get("after", {})
        check("档案经接口写入成功", st == 200 and after.get("post") == "绳索技术", st)
        check("档案 updated_at 自动推进", bool(after.get("updated_at")),
              after.get("updated_at"))
        st, b = req("/api/upsert", {"table": "members",
                                    "row": {"member_id": "V901", "name_code": "脏日期",
                                            "joined_at": "2025/05/06"}}, tok, base)
        check("档案脏日期返回 400", st == 400, st)

        print(f"\nE2E 结果 {ok}/{total}")
        return 0 if ok == total else 1
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except Exception:
            proc.kill()
        time.sleep(1)


if __name__ == "__main__":
    code = 1
    try:
        code = main()
    finally:
        for f in (TMP, LOG):
            try:
                if os.path.exists(f):
                    os.remove(f)
            except OSError:
                pass
        shutil.rmtree(BAK, ignore_errors=True)
        shutil.rmtree(os.path.join(ROOT, "data", "files"), ignore_errors=True)
    sys.exit(code)
