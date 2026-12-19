#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
黑桃组 · SN 鉴权自测 selftest_auth.py
维护：傅钰（A）｜2026-11-01

作用：起一个隔离服务（副本库 + 8877 端口），对 SN 登录与令牌闸门做 15 项断言。
      全程不碰主库 data/workbench.db —— 通过 WB_DB 指向 data/_selftest/workbench.db。

跑法：python scripts/selftest_auth.py
输出：逐项 PASS/FAIL + 末行结论；有 FAIL 时退出码 1（可直接进 CI / 交给周易复测）
"""
import json, os, shutil, subprocess, sys, time, urllib.request, urllib.error, sqlite3

PROJ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP  = os.path.join(PROJ, "app")
MAIN = os.path.join(PROJ, "data", "workbench.db")
TESTDIR = os.path.join(PROJ, "data", "_selftest")
TESTDB  = os.path.join(TESTDIR, "workbench.db")
PORT = 8877
BASE = f"http://127.0.0.1:{PORT}"

R = []          # [(组, 项, 是否通过, 实际)]
def chk(grp, name, cond, got=""):
    R.append((grp, name, bool(cond), got))
    print(f"  [{'PASS' if cond else 'FAIL'}] {grp} · {name}" + (f"  → {got}" if got else ""))

def call(method, path, body=None, token=None, legacy=None, timeout=8):
    url = BASE + path
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("Authorization", "Bearer " + token)
    if legacy:
        req.add_header("X-WB-Member", legacy)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read().decode("utf-8"))
        except Exception:
            return e.code, {}
    except Exception as e:
        return 0, {"error": str(e)}

def db(sql, args=()):
    c = sqlite3.connect(TESTDB)
    c.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in c.execute(sql, args)]
    finally:
        c.close()

def main():
    # ---- 准备隔离副本库 ----
    os.makedirs(TESTDIR, exist_ok=True)
    for suf in ("", "-wal", "-shm"):
        src = MAIN + suf
        if os.path.exists(src):
            shutil.copy2(src, TESTDB + suf)
    print(f"隔离副本库：{TESTDB}\n主库 SHA 前后比对，确认未改\n")

    def sha(p):
        import hashlib
        h = hashlib.sha256()
        with open(p, "rb") as f:
            for b in iter(lambda: f.read(65536), b""):
                h.update(b)
        return h.hexdigest()
    main_before = sha(MAIN)

    env = dict(os.environ, WB_DB=TESTDB, WB_PORT=str(PORT), WB_NO_BROWSER="1",
               WB_HOST="127.0.0.1")
    proc = subprocess.Popen([sys.executable, os.path.join(APP, "server.py")],
                            env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            text=True, encoding="utf-8", errors="replace")
    try:
        # 等服务起来
        up = False
        for _ in range(60):
            code, _b = call("GET", "/api/whoami")
            if code:
                up = True
                break
            time.sleep(0.25)
        if not up:
            print("服务没起来，日志：")
            print(proc.stdout.read()[:2000] if proc.stdout else "")
            return 2

        print("=" * 66)
        print("组 1 · 身份闸门：没登录不许写")
        print("=" * 66)
        c, b = call("POST", "/api/upsert",
                    {"table": "logs", "row": {"log_id": "T-NOAUTH", "log_date": "2026-11-01",
                                              "content": "未登录尝试写入"}})
        chk("G1", "无任何身份写操作 → 401", c == 401, f"HTTP {c} {b.get('error','')[:40]}")

        c, b = call("POST", "/api/upsert",
                    {"table": "logs", "row": {"log_id": "T-LEGACY", "log_date": "2026-11-01",
                                              "content": "只带 X-WB-Member 的旧写法"}},
                    legacy="M2")
        chk("G1", "兼容期：只带 X-WB-Member 仍可写（不打断大家）", c == 200, f"HTTP {c}")
        rows = db("SELECT * FROM audit_log WHERE action='修改数据' ORDER BY id DESC LIMIT 1")
        chk("G1", "兼容写被标 authed=0 且 detail 注明「未鉴权署名」",
            rows and rows[0]["authed"] == 0 and "未鉴权署名" in (rows[0]["detail"] or ""),
            f"authed={rows[0]['authed'] if rows else '?'}")

        print("\n" + "=" * 66)
        print("组 2 · 登录：口令校验、令牌签发")
        print("=" * 66)
        c, b = call("POST", "/api/login", {"login_sn": "HT-A-01", "pin": "wrongpin"})
        chk("G2", "口令错 → 401 且不签发令牌", c == 401, f"HTTP {c}")

        c, b = call("POST", "/api/login", {"login_sn": "HT-Z-99", "pin": "HTA1101"})
        chk("G2", "SN 不存在 → 401", c == 401, f"HTTP {c}")

        c, b = call("POST", "/api/login", {"login_sn": "ht-a-01", "pin": "HTA1101"})
        tokA = (b.get("data") or {}).get("token", "")
        info = b.get("data") or {}
        chk("G2", "SN 大小写不敏感 + 正确口令 → 拿到令牌", c == 200 and bool(tokA),
            f"HTTP {c} sn={info.get('sn')} name={info.get('name')}")
        chk("G2", "令牌解出的身份正确：HT-A-01 / 傅钰 / M1",
            info.get("sn") == "HT-A-01" and info.get("name") == "傅钰" and info.get("member_id") == "M1")

        c, b = call("GET", "/api/whoami", token=tokA)
        chk("G2", "GET /api/whoami 带令牌 → authed=true",
            c == 200 and b.get("authed") is True, f"HTTP {c} authed={b.get('authed')}")

        c, b = call("GET", "/api/whoami")
        chk("G2", "GET /api/whoami 不带令牌 → authed=false 且无身份",
            c == 200 and b.get("authed") is False and b.get("data") is None)

        print("\n" + "=" * 66)
        print("组 3 · 令牌写操作：审计必须记到正确的人")
        print("=" * 66)
        c, b = call("POST", "/api/upsert",
                    {"table": "logs", "row": {"log_id": "T-AUTH-A", "log_date": "2026-11-01",
                                              "content": "A 本人带令牌写入"}}, token=tokA)
        chk("G3", "带令牌写 → 200", c == 200, f"HTTP {c}")

        rows = db("SELECT * FROM audit_log WHERE action='修改数据' AND target='logs' "
                  "ORDER BY id DESC LIMIT 1")
        r0 = rows[0] if rows else {}
        chk("G3", "审计 actor_sn=HT-A-01、authed=1",
            r0.get("actor_sn") == "HT-A-01" and r0.get("authed") == 1,
            f"sn={r0.get('actor_sn')} authed={r0.get('authed')}")
        chk("G3", "审计带令牌指纹（8 位，可对上会话）",
            bool(r0.get("token_fp")) and len(r0.get("token_fp") or "") == 8,
            f"fp={r0.get('token_fp')}")
        chk("G3", "审计带来源 IP", bool(r0.get("ip")), f"ip={r0.get('ip')}")

        # B 登录后改数据 —— 审计必须记 B，不能记 A
        c, b = call("POST", "/api/login", {"login_sn": "HT-B-02", "pin": "HTB1102"})
        tokB = (b.get("data") or {}).get("token", "")
        chk("G3", "B（李海峰）登录成功", bool(tokB), f"HTTP {c}")
        call("POST", "/api/upsert",
             {"table": "logs", "row": {"log_id": "T-AUTH-B", "log_date": "2026-11-01",
                                       "content": "B 带令牌写入"}}, token=tokB)
        rows = db("SELECT * FROM audit_log WHERE action='修改数据' AND actor_sn='HT-B-02' "
                  "ORDER BY id DESC LIMIT 1")
        chk("G3", "B 的操作记成 HT-B-02，不会算到 A 头上", bool(rows),
            f"sn={rows[0]['actor_sn'] if rows else '无'}")

        # 冒名测试：B 的令牌 + 伪造 X-WB-Member: M1 头
        call("POST", "/api/upsert",
             {"table": "logs", "row": {"log_id": "T-SPOOF", "log_date": "2026-11-01",
                                       "content": "B 的令牌 + 伪造成 M1"}},
             token=tokB, legacy="M1")
        rows = db("SELECT * FROM audit_log WHERE action='修改数据' ORDER BY id DESC LIMIT 1")
        chk("G3", "拿 B 令牌却伪造 M1 头 → 审计仍记 B（令牌优先，头无效）",
            rows and rows[0]["actor_sn"] == "HT-B-02",
            f"实际 sn={rows[0]['actor_sn'] if rows else '?'}（若记成 M1 则鉴权可被绕过）")

        print("\n" + "=" * 66)
        print("组 4 · 口令安全与锁定")
        print("=" * 66)
        rows = db("SELECT pin_hash FROM team_members WHERE login_sn='HT-C-03'")
        ph = rows[0]["pin_hash"] if rows else ""
        chk("G4", "库里不存明文口令（存 salt$sha256）",
            "$" in ph and "HTC1103" not in ph, f"形如 {ph[:18]}…")

        c1, _ = call("POST", "/api/login", {"login_sn": "HT-F-06", "pin": "x1"})
        c2, _ = call("POST", "/api/login", {"login_sn": "HT-F-06", "pin": "x2"})
        c3, _ = call("POST", "/api/login", {"login_sn": "HT-F-06", "pin": "x3"})
        c4, _ = call("POST", "/api/login", {"login_sn": "HT-F-06", "pin": "x4"})
        c5, b5 = call("POST", "/api/login", {"login_sn": "HT-F-06", "pin": "x5"})
        c6, b6 = call("POST", "/api/login", {"login_sn": "HT-F-06", "pin": "HTF1106"})
        chk("G4", "连错 5 次后锁定：第 6 次连正确口令也进不去",
            c6 == 429, f"HTTP {c6} {b6.get('error','')[:30]}")
        chk("G4", "锁定期内提示剩余时间（不是含糊的『失败』）",
            "分钟" in (b6.get("error") or ""), b6.get("error", ""))

        # 解锁，供后续测试
        c = sqlite3.connect(TESTDB)
        c.execute("DELETE FROM auth_lock WHERE login_sn='HT-F-06'")
        c.commit(); c.close()

        print("\n" + "=" * 66)
        print("组 5 · 会话生命周期")
        print("=" * 66)
        c, b = call("POST", "/api/logout", {}, token=tokB)
        chk("G5", "退出登录 → 200", c == 200, f"HTTP {c}")
        c, b = call("GET", "/api/whoami", token=tokB)
        chk("G5", "退出后旧令牌立即失效", b.get("authed") is False)
        c, b = call("POST", "/api/upsert",
                    {"table": "logs", "row": {"log_id": "T-AFTER-OUT", "log_date": "2026-11-01",
                                              "content": "退出后拿旧令牌"}}, token=tokB)
        chk("G5", "退出后拿旧令牌写 → 401（不会退化成匿名可写）", c == 401, f"HTTP {c}")

        print("\n" + "=" * 66)
        print("组 6 · 改口令与主库保护")
        print("=" * 66)
        c, b = call("POST", "/api/change_pin", {"old_pin": "错的口令", "new_pin": "NewPin2026"},
                    token=tokA)
        chk("G6", "改口令时旧口令错 → 401", c == 401, f"HTTP {c}")
        c, b = call("POST", "/api/change_pin", {"old_pin": "HTA1101", "new_pin": "NewPin2026"},
                    token=tokA)
        chk("G6", "旧口令对 → 改密成功", c == 200, f"HTTP {c}")
        c, b = call("POST", "/api/login", {"login_sn": "HT-A-01", "pin": "HTA1101"})
        chk("G6", "改密后初始口令作废", c == 401, f"HTTP {c}")
        c, b = call("POST", "/api/login", {"login_sn": "HT-A-01", "pin": "NewPin2026"})
        chk("G6", "新口令可登录", c == 200, f"HTTP {c}")

        rows = db("SELECT COUNT(*) n FROM audit_log WHERE action='修改口令'")
        chk("G6", "改密动作本身留痕", rows[0]["n"] >= 1, f"{rows[0]['n']} 条")

        main_after = sha(MAIN)
        chk("G6", "全程主库未被改动（自测隔离生效）", main_before == main_after,
            "SHA 一致" if main_before == main_after else "主库被改了！")

    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except Exception:
            proc.kill()

    ok = sum(1 for x in R if x[2])
    print("\n" + "=" * 66)
    print(f"结论：{ok}/{len(R)} 通过" + ("　✅ 全部通过" if ok == len(R) else "　❌ 有失败项"))
    print("=" * 66)
    # 落一份结果，交给周易复测
    out = os.path.join(PROJ, "data", "_selftest", "selftest_auth_result.json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump({"at": time.strftime("%Y-%m-%dT%H:%M:%S+08:00"),
                   "passed": ok, "total": len(R),
                   "items": [{"group": g, "item": n, "pass": p, "got": v} for g, n, p, v in R]},
                  f, ensure_ascii=False, indent=1)
    print(f"结果已存：{out}")
    return 0 if ok == len(R) else 1


if __name__ == "__main__":
    sys.exit(main())
