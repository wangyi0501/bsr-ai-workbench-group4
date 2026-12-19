#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
guard.py 自测：在副本库上跑，不碰主库。

用假的"上游服务"模拟王丹那套工作台，逐条验证网关行为，
重点是伪造身份那条 —— 拿王丹的 cookie 再手塞 X-WB-Member: M1，
上游必须只看到 M4。
"""
import http.client
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
APP = os.path.join(os.path.dirname(HERE), "app")
GUARD = os.path.join(APP, "guard.py")

UP_PORT = 18801
GW_PORT = 18802

SEEN = []          # 上游收到的请求记录


# ---------------------------------------------------------------- 假上游
class Up(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def _do(self):
        n = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(n) if n else b""
        rec = {"method": self.command, "path": self.path,
               "member": self.headers.get("X-WB-Member"),
               "sn": self.headers.get("X-WB-SN"),
               "authed": self.headers.get("X-WB-Authed")}
        SEEN.append(rec)
        if self.path.startswith("/api/team"):
            out = json.dumps({"members": [{"member_id": m, "name": n2}
                                          for m, n2 in zip("M1 M2 M3 M4 M5 M6".split(),
                                                           "傅钰 王爱红 李海峰 王丹 王文娇 周易".split())]},
                             ensure_ascii=False).encode()
            ct = "application/json"
        elif self.path.startswith("/api/complete_task"):
            out = json.dumps({"ok": True, "echo_member": self.headers.get("X-WB-Member")},
                             ensure_ascii=False).encode()
            ct = "application/json"
        else:
            out = (b"<html><body><h1>\xe5\xb7\xa5\xe4\xbd\x9c\xe5\x8f\xb0</h1>"
                   b"<select><option>M1</option><option>M2</option><option>M3</option>"
                   b"<option>M4</option><option>M5</option><option>M6</option></select>"
                   b"</body></html>")
            ct = "text/html"
        self.send_response(200)
        self.send_header("Content-Type", ct)
        self.send_header("Content-Length", str(len(out)))
        self.end_headers()
        self.wfile.write(out)

    do_GET = do_POST = do_PUT = do_DELETE = _do


def req(port, method, path, body=None, cookie=None, hdrs=None, follow=False):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=8)
    h = {"Host": f"127.0.0.1:{port}"}
    if body is not None:
        h["Content-Type"] = "application/json"
        body = json.dumps(body).encode()
        h["Content-Length"] = str(len(body))
    if cookie:
        h["Cookie"] = cookie
    if hdrs:
        h.update(hdrs)
    c.request(method, path, body=body, headers=h)
    r = c.getresponse()
    data = r.read()
    hh = dict(r.getheaders())
    c.close()
    return r.status, hh, data


# ---------------------------------------------------------------- 测试库
def make_db(path):
    c = sqlite3.connect(path)
    c.executescript("""
    CREATE TABLE team_members(member_id TEXT PRIMARY KEY, name TEXT, role TEXT,
        group_key TEXT, seat INT, login_id TEXT, last_seen TEXT, joined_at TEXT);
    CREATE TABLE audit(id INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT, actor TEXT,
        action TEXT, target TEXT, detail TEXT);
    CREATE TABLE workpoints(wp_id TEXT PRIMARY KEY, title TEXT, owner_id TEXT, status TEXT);
    """)
    rows = [("M1", "傅钰", "统筹与集成", "A", 1), ("M2", "王爱红", "功能与界面", "C", 6),
            ("M3", "李海峰", "知识库", "B", 2), ("M4", "王丹", "物资与数据", "D", 3),
            ("M5", "王文娇", "AI 与日报", "E", 4), ("M6", "周易", "测试与交付", "F", 5)]
    for m, n, r, g, s in rows:
        c.execute("INSERT INTO team_members VALUES(?,?,?,?,?,?,?,?)",
                  (m, n, r, g, s, m, "2026-11-01T16:00:00+08:00", "2026-11-01T16:00:00+08:00"))
    c.commit()
    c.close()


# ---------------------------------------------------------------- 主流程
PASS = FAIL = 0
FAILS = []


def ck(name, cond, extra=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  ✓ {name}")
    else:
        FAIL += 1
        FAILS.append(name + ("  | " + str(extra) if extra else ""))
        print(f"  ✗ {name}   {extra}")


def main():
    tmp = tempfile.mkdtemp(prefix="guardtest_")
    dbp = os.path.join(tmp, "workbench.db")
    make_db(dbp)

    up = ThreadingHTTPServer(("127.0.0.1", UP_PORT), Up)
    up.daemon_threads = True
    threading.Thread(target=up.serve_forever, daemon=True).start()

    # 自检 + 初始化
    r = subprocess.run([sys.executable, GUARD, "--check", "--db", dbp],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    print("\n----- --check 输出 -----")
    print(r.stdout.strip()[:1200])
    ck("--check 通过", r.returncode == 0, r.stdout[-200:] if r.returncode else "")

    r = subprocess.run([sys.executable, GUARD, "--init", "--db", dbp],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    print("\n----- --init 输出 -----")
    print(r.stdout.strip()[:1200])
    c = sqlite3.connect(dbp)
    n = c.execute("SELECT COUNT(*) FROM guard_account").fetchone()[0]
    ck("--init 写入六人账号", n == 6, f"实际 {n}")

    # 起网关
    gw = subprocess.Popen([sys.executable, GUARD, "--listen", str(GW_PORT),
                           "--bind", "127.0.0.1", "--upstream", f"127.0.0.1:{UP_PORT}",
                           "--db", dbp],
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                          encoding="utf-8", errors="replace")
    for _ in range(60):
        try:
            req(GW_PORT, "GET", "/login.html")
            break
        except Exception:
            time.sleep(0.1)
    else:
        print("网关没起来：", gw.stdout.read() if gw.stdout else "")
        return 1

    print("\n----- 1. 未登录拦截 -----")
    st, hh, _ = req(GW_PORT, "GET", "/", hdrs={"Accept": "text/html"})
    ck("访问首页 302 去登录页", st == 302 and "/login.html" in hh.get("Location", ""), f"{st} {hh}")
    st, _, d = req(GW_PORT, "GET", "/api/team")
    ck("未登录调接口 401", st == 401, st)
    ck("401 有中文提示", "未登录" in d.decode("utf-8", "replace"), d[:80])
    st, _, _ = req(GW_PORT, "GET", "/login.html")
    ck("登录页可访问", st == 200, st)

    print("\n----- 2. 登录校验 -----")
    st, _, d = req(GW_PORT, "POST", "/api/guard/login", {"login_sn": "HT-A-01", "pin": "wrong"})
    ck("错口令 401", st == 401, st)
    st, _, d = req(GW_PORT, "POST", "/api/guard/login", {"login_sn": "HT-X-99", "pin": "HTA1101"})
    ck("不存在的 SN 401", st == 401, st)
    ck("错误提示不泄漏是否存在该账号",
       json.loads(d)["error"] == json.loads(req(GW_PORT, "POST", "/api/guard/login",
                                                {"login_sn": "HT-A-01", "pin": "x"})[2])["error"],
       d[:80])

    st, hh, d = req(GW_PORT, "POST", "/api/guard/login",
                    {"login_sn": "HT-A-01", "pin": "HTA1101"})
    ck("傅钰登录成功", st == 200, d[:100])
    ck("发放 cookie", "wb_token=" in hh.get("Set-Cookie", ""), hh.get("Set-Cookie"))
    ck("cookie 是 HttpOnly", "HttpOnly" in hh.get("Set-Cookie", ""), hh.get("Set-Cookie"))
    ck("cookie 是 SameSite=Lax", "SameSite=Lax" in hh.get("Set-Cookie", ""), hh.get("Set-Cookie"))
    ck("返回身份是 M1", json.loads(d)["data"]["member_id"] == "M1", d[:100])
    ck("返回 SN 正确", json.loads(d)["data"]["login_sn"] == "HT-A-01", d[:100])
    tok_a = hh["Set-Cookie"].split(";")[0]

    st, _, d = req(GW_PORT, "GET", "/api/guard/whoami", cookie=tok_a)
    ck("whoami 认得傅钰", st == 200 and json.loads(d)["data"]["name"] == "傅钰", d[:120])

    print("\n----- 3. 正常转发 -----")
    SEEN.clear()
    st, _, d = req(GW_PORT, "GET", "/api/team", cookie=tok_a)
    ck("带 cookie 拿得到业务数据", st == 200 and b"members" in d, st)
    ck("上游收到 X-WB-Member=M1", SEEN and SEEN[-1]["member"] == "M1", SEEN[-1] if SEEN else None)
    ck("上游收到 SN 头", SEEN and SEEN[-1]["sn"] == "HT-A-01", SEEN[-1] if SEEN else None)
    ck("上游收到已鉴权标记", SEEN and SEEN[-1]["authed"] == "1", SEEN[-1] if SEEN else None)

    print("\n----- 4. ★ 命门：伪造身份必须失效 -----")
    # 王丹登录
    st, hh, _ = req(GW_PORT, "POST", "/api/guard/login",
                    {"login_sn": "HT-D-04", "pin": "HTD1104"})
    ck("王丹登录成功", st == 200, st)
    tok_d = hh["Set-Cookie"].split(";")[0]

    SEEN.clear()
    st, _, d = req(GW_PORT, "GET", "/api/team", cookie=tok_d,
                   hdrs={"X-WB-Member": "M1"})   # 冒充傅钰
    ck("冒充：上游看到的仍是 M4 王丹", SEEN and SEEN[-1]["member"] == "M4",
       f"上游看到 {SEEN[-1]['member'] if SEEN else '无'}")

    SEEN.clear()
    st, _, d = req(GW_PORT, "POST", "/api/complete_task", {"wp_id": "W22"},
                   cookie=tok_d, hdrs={"X-WB-Member": "M1", "X-WB-SN": "HT-A-01"})
    body = json.loads(d)
    ck("冒充：写操作也被纠正成 M4", body.get("echo_member") == "M4", body)
    ck("冒充：SN 头也被纠正", SEEN[-1]["sn"] == "HT-D-04", SEEN[-1] if SEEN else None)

    print("\n----- 5. 审计留痕 -----")
    c = sqlite3.connect(dbp)
    c.row_factory = sqlite3.Row
    au = c.execute("SELECT * FROM guard_audit ORDER BY id").fetchall()
    ck("登录写入了审计", any(x["action"] == "登录" and x["member_id"] == "M1" for x in au), len(au))
    ck("写操作写入了审计",
       any(x["action"] in ("写操作", "完成任务") and "/api/complete_task" in (x["path"] or "")
           for x in au), [(x["action"], x["path"]) for x in au][-3:])
    # 只有"不存在的 SN 尝试登录"这一种情况允许无身份，其余必须记到人
    def _anon_ok(x):
        # 只有"这个 SN 根本不存在"才允许没有身份；输错口令的必须能指到人
        return x["action"] == "登录失败" and "无此登录标识" in (x["detail"] or "")
    ok_only_anon = all(x["member_id"] for x in au if not _anon_ok(x))
    ck("审计记了是谁（非法SN除外）", ok_only_anon,
       [(x["action"], x["member_id"]) for x in au])
    main_au = c.execute("SELECT * FROM audit").fetchall()
    ck("登录也回写进了原平台 audit 表", len(main_au) > 0, len(main_au))
    ck("原表 actor 是中文姓名", main_au and main_au[0]["actor"] in ("傅钰", "王丹"),
       main_au[0]["actor"] if main_au else None)

    st, _, d = req(GW_PORT, "GET", "/api/guard/audit?limit=5", cookie=tok_a)
    ck("审计可查", st == 200 and len(json.loads(d)["data"]) > 0, st)
    st, _, d = req(GW_PORT, "GET", "/api/guard/audit?member_id=M4", cookie=tok_a)
    ck("审计可按人筛", st == 200 and all(x["member_id"] == "M4" for x in json.loads(d)["data"]), st)
    c.close()

    print("\n----- 6. 口令管理 -----")
    st, _, d = req(GW_PORT, "POST", "/api/guard/change_pin",
                   {"old_pin": "bad", "new_pin": "newpass123"}, cookie=tok_a)
    ck("原口令错则拒绝改", st == 401, st)
    st, _, d = req(GW_PORT, "POST", "/api/guard/change_pin",
                   {"old_pin": "HTA1101", "new_pin": "abc"}, cookie=tok_a)
    ck("新口令太短拒绝", st == 401, st)
    st, _, d = req(GW_PORT, "POST", "/api/guard/change_pin",
                   {"old_pin": "HTA1101", "new_pin": "fuyu2026"}, cookie=tok_a)
    ck("改口令成功", st == 200, d[:100])
    st, _, _ = req(GW_PORT, "POST", "/api/guard/login", {"login_sn": "HT-A-01", "pin": "HTA1101"})
    ck("旧口令失效", st == 401, st)
    st, _, _ = req(GW_PORT, "POST", "/api/guard/login", {"login_sn": "HT-A-01", "pin": "fuyu2026"})
    ck("新口令可登录", st == 200, st)

    print("\n----- 7. 连续错口令锁定 -----")
    for i in range(5):
        req(GW_PORT, "POST", "/api/guard/login", {"login_sn": "HT-F-06", "pin": f"bad{i}"})
    st, _, d = req(GW_PORT, "POST", "/api/guard/login", {"login_sn": "HT-F-06", "pin": "HTF1106"})
    ck("错 5 次后即使口令对也锁住", st == 423, f"{st} {d[:80]}")
    c = sqlite3.connect(dbp)
    lock = c.execute("SELECT lock_until FROM guard_account WHERE member_id='M6'").fetchone()[0]
    c.close()
    ck("锁定时间已写库", bool(lock), lock)

    print("\n----- 8. 登出与过期 -----")
    st, _, _ = req(GW_PORT, "POST", "/api/guard/logout", cookie=tok_d)
    ck("登出 200", st == 200, st)
    st, _, _ = req(GW_PORT, "GET", "/api/team", cookie=tok_d)
    ck("登出后 cookie 失效", st == 401, st)
    c = sqlite3.connect(dbp)
    c.execute("UPDATE guard_session SET expires_at='2020-01-01T00:00:00+08:00'")
    c.commit()
    c.close()
    st, _, _ = req(GW_PORT, "GET", "/api/team", cookie=tok_a)
    ck("过期 token 被拒", st == 401, st)

    print("\n----- 9. 不影响原服务 -----")
    SEEN.clear()
    st, _, d = req(UP_PORT, "GET", "/api/team")   # 直连上游，不经过网关
    ck("原服务直连仍可用（回滚通道）", st == 200 and b"members" in d, st)
    ck("直连时上游收到的是客户端自带的头（说明网关确实是唯一校验点）",
       SEEN[-1]["member"] is None, SEEN[-1])

    print("\n----- 10. 身份条注入（不重做前端的关键）-----")
    st, hh, _ = req(GW_PORT, "POST", "/api/guard/login",
                    {"login_sn": "HT-B-02", "pin": "HTB1102"})
    tok_b = hh["Set-Cookie"].split(";")[0]
    st, hh, d = req(GW_PORT, "GET", "/", cookie=tok_b, hdrs={"Accept": "text/html"})
    page = d.decode("utf-8", "replace")
    ck("页面正常返回 200", st == 200, st)
    ck("注入了身份条", "wbGuardBar" in page, page[:120])
    ck("身份条显示本人姓名", "李海峰" in page, "")
    ck("身份条显示 SN", "HT-B-02" in page, "")
    ck("注入了改口令入口", "wbGuardPwd" in page, "")
    ck("注入了退出入口", "wbGuardOut" in page, "")
    ck("标出了失效的我是下拉框", "wbGuardDim" in page and "切换无效" in page, "")
    ck("原页面内容没丢", "\u5de5\u4f5c\u53f0" in page, "")
    ck("Content-Length 与实际一致",
       int(hh.get("Content-Length", "0")) == len(d), (hh.get("Content-Length"), len(d)))
    st, _, d2 = req(GW_PORT, "GET", "/api/team", cookie=tok_b)
    ck("JSON 响应不被注入", b"wbGuardBar" not in d2, d2[:80])

    gw.terminate()
    try:
        gw.wait(timeout=5)
    except subprocess.TimeoutExpired:
        gw.kill()
    up.shutdown()
    shutil.rmtree(tmp, ignore_errors=True)

    print("\n" + "=" * 64)
    print(f"结果：通过 {PASS} 项，失败 {FAIL} 项")
    if FAILS:
        print("失败项：")
        for f in FAILS:
            print("  -", f)
    print("=" * 64)
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
