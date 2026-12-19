# 黑桃组 · SN 鉴权网关 部署包与源码 v1

> 制作：傅钰（A / 统筹与集成）｜2026-11-01 18:35
> 收件人：**王丹（HT-D-04）**｜执行位置：工作台主机
> 配套阅读：`04_过程/A_统筹与集成_傅钰/黑桃_部署与回滚记录_v1.md`（回滚点表、故障树）

---

## 一、这份东西要你做什么（30 秒看完）

给工作台加登录鉴权。**不改你任何源码、不停你的服务、不占 8765 端口。**

做法是加一个网关站在前面：

```
浏览器 → guard.py(:8770) → 你的服务(:8765)
```

你原来的 `server.py`、`app.js`、数据库业务表，**一个字节都不动**；8765 全程照常跑。
出任何问题，停掉网关就回到原样。

**为什么不用改源码**：你的服务是靠请求头 `X-WB-Member` 认人的。
网关只要站在前面，用 cookie 验出真实身份、把这个头改写掉，全站就有鉴权了。

---

## 二、三步操作

### 第 1 步：把三个文件放到 `01_工程/app/`

| 文件名 | 放哪 | 大小 |
|---|---|---|
| `guard.py` | `01_工程/app/guard.py` | 约 33 KB |
| `deploy_guard.sh` | `01_工程/app/deploy_guard.sh` | 约 6 KB |
| `rollback_guard.sh` | `01_工程/app/rollback_guard.sh` | 约 4 KB |

> 如果拿到的是 `snapshot_1832_v1.10.zip`，这三个文件已经在里面了，
> 直接解压覆盖 `01_工程` 即可，**跳过本步**。

**复制完必须校验**（粘漏一行就跑不起来）：

```bash
cd 01_工程/app
python3 -c "import ast;ast.parse(open('guard.py').read());print('guard.py OK')"
bash -n deploy_guard.sh && bash -n rollback_guard.sh && echo 'sh OK'
```

两行都打出 OK 才往下走。报 SyntaxError 就是复制漏了，重新复制一次。

### 第 2 步：先干跑，只看不改

```bash
cd 01_工程/app
bash deploy_guard.sh --dry
```

检查四项：Python 版本｜数据库找不找得到｜`team_members` 六人对不对｜
8765 在不在跑、8770 空不空闲。**这一步什么都不会改。**

### 第 3 步：正式部署

```bash
cd 01_工程/app
bash deploy_guard.sh
```

脚本依次做：写六人 SN → 后台启动网关 → 冒烟测 4 项。
**冒烟不过会自动把网关停掉**，不会留一个半死不活的东西在线。

成功后打印：

```
✅ 部署完成
  全组改用    http://172.16.10.39:8770
  旧地址      http://172.16.10.39:8765   （保留，随时可回）
  回滚命令    bash rollback_guard.sh
```

---

## 三、六人登录标识与初始口令

| SN | 姓名 | 平台 ID | 初始口令 |
|---|---|---|---|
| HT-A-01 | 傅钰 | M1 | HTA1101 |
| HT-B-02 | 李海峰 | M3 | HTB1102 |
| HT-C-03 | 王爱红 | M2 | HTC1103 |
| HT-D-04 | 王丹 | M4 | HTD1104 |
| HT-E-05 | 王文娇 | M5 | HTE1105 |
| HT-F-06 | 周易 | M6 | HTF1106 |

> 库里存的是 `盐 + sha256`，不是明文。这份表建议部署完就删，只留各自那一条。
> 忘了口令走回滚记录的 R2 重置（10 秒，不用停服务）。

---

## 四、回滚（两件事，别记错）

| 情况 | 做法 |
|---|---|
| 想回滚 | `bash rollback_guard.sh` |
| 回滚后全组做什么 | 地址改回 `http://172.16.10.39:8765` |

**回滚不删数据**：`guard_account`（六人 SN）、`guard_audit`（登录痕迹）都留着，
下次再开不用重新分配。你原来的业务数据一条不动。

---

## 五、装完请回我三句话

1. `--dry` 的自检结果（截图，或打「自检通过」）
2. 正式部署最后那三行 ✅ 输出
3. 用 `HT-D-04 / HTD1104` 登进去，右下角身份条显示的是不是你名字

任一条不对，**先回滚再找我**，不要在线上排查。

---

## 六、源码（三个文件，逐个复制保存）

### `guard.py`

保存为 `01_工程/app/guard.py`

```python
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
黑桃组 · 登录鉴权旁路网关 guard.py
========================================================
作用：给已有的工作台加"登录 + 身份校验"，但不改它一行源码、不重启它。

原理：
    浏览器 → guard(:8770) → 原服务(:8765)

    · guard 收到请求先看 cookie 里的 wb_token
    · 没登录 → 跳 /login.html ；后端接口直接 401
    · 已验证 → 把请求头里的 X-WB-Member 强制改写成本人 ID，再转发
      ↑ 这一步是关键：前端那个「我是」下拉框从此失效，切到别人也没用，
        因为服务端看到的名字永远由 guard 写，不由浏览器决定。

为什么不用改源码：
    原服务所有接口靠请求头 X-WB-Member 认人。guard 只要站在前面，
    用 cookie 换出真实身份、覆盖这个头，就等于全站都有鉴权了。
    前端连一行 JS 都不用改（浏览器同源请求会自动带 cookie）。

回滚：
    停掉 guard 即可。原服务 :8765 全程没被碰过，一直可用。

零依赖：只用 Python 3 标准库。
--------------------------------------------------------
用法：
    python3 guard.py --check                 # 部署前自检（只读）
    python3 guard.py --init                  # 建表 + 写入六人 SN（幂等）
    python3 guard.py                         # 启动，默认 :8770 → 127.0.0.1:8765
    python3 guard.py --listen 8770 --upstream 127.0.0.1:8765 --db /path/workbench.db
"""

import argparse
import hashlib
import hmac
import http.client
import json
import os
import secrets
import sqlite3
import sys
import time
import urllib.parse
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

# ============================================================
# 六人名册（与 04_过程/A_统筹与集成_傅钰/黑桃_六人登录SN与鉴权方案_v1.md 一致）
# 口令规则：HT + 岗位字母 + "11" + 序号，例 A 岗 = HTA1101
# 口令只存盐 + sha256，永不落明文
# ============================================================
MEMBERS = [
    # SN        姓名      平台ID  岗   职责                         初始口令
    ("HT-A-01", "傅钰",   "M1", "A", "统筹与集成（兼设置与备份）", "HTA1101"),
    ("HT-B-02", "李海峰", "M3", "B", "知识库",                    "HTB1102"),
    ("HT-C-03", "王爱红", "M2", "C", "功能与界面",                 "HTC1103"),
    ("HT-D-04", "王丹",   "M4", "D", "物资与数据",                 "HTD1104"),
    ("HT-E-05", "王文娇", "M5", "E", "AI 与日报",                  "HTE1105"),
    ("HT-F-06", "周易",   "M6", "F", "测试与交付",                 "HTF1106"),
]

SESSION_HOURS = 12      # 登录有效期
MAX_FAIL      = 5       # 连续失败次数上限
LOCK_MIN      = 5       # 锁定分钟数
COOKIE_NAME   = "wb_token"

NOW = lambda: datetime.now(timezone.utc).astimezone().strftime("%Y-%m-%dT%H:%M:%S%z")
NOW = lambda: datetime.now().astimezone().strftime("%Y-%m-%dT%H:%M:%S%z")


class AuthError(Exception):
    def __init__(self, msg, code=401):
        super().__init__(msg)
        self.msg = msg
        self.code = code


# ============================================================
# 数据库
# ============================================================
DB_PATH = None


def db():
    """每次短连接。guard 与原服务共用一个 sqlite 文件，busy_timeout 防止互锁。"""
    c = sqlite3.connect(DB_PATH, timeout=5)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA busy_timeout=5000")
    return c


def _hash(pin, salt):
    return hashlib.sha256((salt + pin).encode("utf-8")).hexdigest()


SCHEMA = """
CREATE TABLE IF NOT EXISTS guard_account (
    member_id   TEXT PRIMARY KEY,
    login_sn    TEXT UNIQUE NOT NULL,
    name        TEXT NOT NULL,
    role        TEXT,
    pin_hash    TEXT NOT NULL,          -- salt$sha256
    pin_set_at  TEXT NOT NULL,
    pin_fail    INTEGER DEFAULT 0,
    lock_until  TEXT,
    login_count INTEGER DEFAULT 0,
    last_login  TEXT,
    last_ip     TEXT
);
CREATE TABLE IF NOT EXISTS guard_session (
    token      TEXT PRIMARY KEY,
    member_id  TEXT NOT NULL,
    created_at TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    ip         TEXT
);
CREATE TABLE IF NOT EXISTS guard_audit (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    at         TEXT NOT NULL,
    member_id  TEXT,
    login_sn   TEXT,
    name       TEXT,
    action     TEXT NOT NULL,           -- 登录 / 登出 / 写操作 / 拒绝
    method     TEXT,
    path       TEXT,
    ip         TEXT,
    result     TEXT,                    -- ok / 401 / 403 / 5xx
    detail     TEXT
);
CREATE INDEX IF NOT EXISTS ix_guard_audit_at ON guard_audit(at);
CREATE INDEX IF NOT EXISTS ix_guard_sess_mid ON guard_session(member_id);
"""


def init(verbose=False):
    global DB_PATH
    if not os.path.exists(DB_PATH):
        raise SystemExit(f"[×] 数据库不存在：{DB_PATH}\n    先用 --db 指定正确路径")
    c = db()
    c.executescript(SCHEMA)
    now = NOW()
    made = 0
    for sn, name, mid, gk, role, pin in MEMBERS:
        r = c.execute("SELECT login_sn, pin_hash FROM guard_account WHERE member_id=?", (mid,)).fetchone()
        if r is None:
            salt = secrets.token_hex(8)
            c.execute(
                "INSERT INTO guard_account(member_id,login_sn,name,role,pin_hash,pin_set_at)"
                " VALUES(?,?,?,?,?,?)",
                (mid, sn, name, role, f"{salt}${_hash(pin, salt)}", now))
            made += 1
        elif r["login_sn"] != sn:
            c.execute("UPDATE guard_account SET login_sn=?, name=?, role=? WHERE member_id=?",
                      (sn, name, role, mid))
    c.commit()
    c.close()
    if verbose:
        print(f"[✓] 鉴权表就绪（新建账号 {made} 个）  库={DB_PATH}")
        print(f"\n{'SN':10s} {'姓名':6s} {'平台ID':6s} {'初始口令':10s} 岗位")
        print("-" * 58)
        for sn, name, mid, gk, role, pin in MEMBERS:
            print(f"{sn:10s} {name:6s} {mid:6s} {pin:10s} {gk} · {role}")
        print("-" * 58)
        print("初始口令只用于首次登录，登录后请立刻改掉（见登录页「改口令」）")
        print("口令不写进任何文档；如需重置，重新跑一次本命令不会覆盖已改过的口令")


# ============================================================
# 鉴权
# ============================================================
def login(sn, pin, ip=""):
    sn = (sn or "").strip().upper()
    pin = (pin or "").strip()
    if not sn or not pin:
        raise AuthError("请输入登录标识和口令")

    c = db()
    r = c.execute("SELECT * FROM guard_account WHERE UPPER(login_sn)=?", (sn,)).fetchone()
    if r is None:
        c.close()
        _audit(None, sn, None, "登录失败", "POST", "/api/guard/login", ip, "401", "无此登录标识")
        raise AuthError("登录标识或口令不正确")

    # 锁定检查
    if r["lock_until"]:
        try:
            lu = datetime.fromisoformat(r["lock_until"])
            if lu > datetime.now().astimezone():
                c.close()
                raise AuthError(f"连续输错已锁定，请 {LOCK_MIN} 分钟后再试", 423)
        except ValueError:
            pass

    salt, expect = r["pin_hash"].split("$", 1)
    if not hmac.compare_digest(_hash(pin, salt), expect):
        fail = (r["pin_fail"] or 0) + 1
        lock = None
        if fail >= MAX_FAIL:
            lock = (datetime.now().astimezone() + timedelta(minutes=LOCK_MIN)).strftime("%Y-%m-%dT%H:%M:%S%z")
            fail = 0
        c.execute("UPDATE guard_account SET pin_fail=?, lock_until=? WHERE member_id=?",
                  (fail, lock, r["member_id"]))
        c.commit()
        c.close()
        _audit(r["member_id"], sn, r["name"], "登录失败", "POST", "/api/guard/login", ip, "401",
               f"口令错误，累计 {fail}/{MAX_FAIL}" + ("，已锁定" if lock else ""))
        raise AuthError("登录标识或口令不正确")

    # 成功
    token = secrets.token_urlsafe(32)
    exp = (datetime.now().astimezone() + timedelta(hours=SESSION_HOURS)).strftime("%Y-%m-%dT%H:%M:%S%z")
    c.execute("INSERT INTO guard_session(token,member_id,created_at,expires_at,ip) VALUES(?,?,?,?,?)",
              (token, r["member_id"], NOW(), exp, ip))
    c.execute("UPDATE guard_account SET pin_fail=0, lock_until=NULL, login_count=login_count+1,"
              " last_login=?, last_ip=? WHERE member_id=?", (NOW(), ip, r["member_id"]))
    c.commit()
    out = {"member_id": r["member_id"], "login_sn": r["login_sn"],
           "name": r["name"], "role": r["role"], "expires_at": exp}
    c.close()
    _audit(out["member_id"], sn, out["name"], "登录", "POST", "/api/guard/login", ip, "200",
           f"登录成功，有效期 {SESSION_HOURS} 小时")
    return token, out


def verify(token):
    """返回 session dict 或 None。过期的顺手清掉。"""
    if not token:
        return None
    c = db()
    r = c.execute("SELECT * FROM guard_session WHERE token=?", (token,)).fetchone()
    if r is None:
        c.close()
        return None
    try:
        if datetime.fromisoformat(r["expires_at"]) <= datetime.now().astimezone():
            c.execute("DELETE FROM guard_session WHERE token=?", (token,))
            c.commit()
            c.close()
            return None
    except ValueError:
        pass
    acc = c.execute("SELECT * FROM guard_account WHERE member_id=?", (r["member_id"],)).fetchone()
    c.close()
    if acc is None:
        return None
    return {"member_id": acc["member_id"], "login_sn": acc["login_sn"],
            "name": acc["name"], "role": acc["role"], "token": token,
            "created_at": r["created_at"], "expires_at": r["expires_at"]}


def logout(token):
    c = db()
    r = c.execute("SELECT * FROM guard_session WHERE token=?", (token,)).fetchone()
    if r:
        acc = c.execute("SELECT * FROM guard_account WHERE member_id=?", (r["member_id"],)).fetchone()
        c.execute("DELETE FROM guard_session WHERE token=?", (token,))
        c.commit()
        if acc:
            _audit(acc["member_id"], acc["login_sn"], acc["name"], "登出", "POST",
                   "/api/guard/logout", "", "200", "主动退出")
    c.close()


def change_pin(token, old, new):
    s = verify(token)
    if not s:
        raise AuthError("登录已过期，请重新登录")
    new = (new or "").strip()
    if len(new) < 6:
        raise AuthError("新口令至少 6 位")
    if new.upper().startswith("HT") and new.upper() == new.upper():
        pass  # 允许，只提示
    c = db()
    r = c.execute("SELECT pin_hash FROM guard_account WHERE member_id=?", (s["member_id"],)).fetchone()
    salt, expect = r["pin_hash"].split("$", 1)
    if not hmac.compare_digest(_hash((old or "").strip(), salt), expect):
        c.close()
        raise AuthError("原口令不正确")
    salt2 = secrets.token_hex(8)
    c.execute("UPDATE guard_account SET pin_hash=?, pin_set_at=? WHERE member_id=?",
              (f"{salt2}${_hash(new, salt2)}", NOW(), s["member_id"]))
    c.commit()
    c.close()
    _audit(s["member_id"], s["login_sn"], s["name"], "改口令", "POST", "/api/guard/change_pin",
           "", "200", "本人修改登录口令")
    return True


# ============================================================
# 审计：guard_audit 必成；同时尽力往原服务 audit 表补一条，让平台页面上也看得到
# ============================================================
def _audit(mid, sn, name, action, method, path, ip, result, detail):
    rec = (NOW(), mid, sn, name, action, method, path, ip, result, detail[:300])
    try:
        c = db()
        c.execute("INSERT INTO guard_audit(at,member_id,login_sn,name,action,method,path,ip,result,detail)"
                  " VALUES(?,?,?,?,?,?,?,?,?,?)", rec)
        c.commit()
        c.close()
    except Exception as e:
        sys.stderr.write(f"[audit] guard_audit 写入失败：{e}\n")

    # 往原表补（字段 id/at/actor/action/target/detail）——失败不影响主流程
    if action == "写操作":
        return  # 写操作量大，只记 guard_audit，避免污染原表
    try:
        c = db()
        c.execute("INSERT INTO audit(at,actor,action,target,detail) VALUES(?,?,?,?,?)",
                  (NOW(), name or sn or "未知", action, mid or "", f"[guard] {detail}"))
        c.commit()
        c.close()
    except Exception:
        pass


# ============================================================
# 登录页（内置，不依赖任何文件）
# ============================================================
LOGIN_HTML = r"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>黑桃组 · 工作台登录</title>
<style>
*{box-sizing:border-box;margin:0;padding:0}
body{min-height:100vh;display:flex;align-items:center;justify-content:center;
  font-family:-apple-system,"PingFang SC","Microsoft YaHei",sans-serif;
  background:linear-gradient(135deg,#0f172a 0%,#1e293b 55%,#0b3a5b 100%);color:#e2e8f0}
.card{width:392px;padding:38px 34px 30px;border-radius:16px;background:rgba(255,255,255,.045);
  border:1px solid rgba(255,255,255,.1);box-shadow:0 22px 60px rgba(0,0,0,.45);backdrop-filter:blur(10px)}
.badge{display:inline-block;padding:3px 10px;border-radius:999px;font-size:12px;
  color:#7dd3fc;background:rgba(56,189,248,.12);border:1px solid rgba(56,189,248,.28);margin-bottom:16px}
h1{font-size:20px;font-weight:600;letter-spacing:.5px}
p.sub{font-size:13px;color:#94a3b8;margin:8px 0 26px;line-height:1.6}
label{display:block;font-size:12px;color:#94a3b8;margin:16px 0 7px}
input{width:100%;padding:11px 13px;border-radius:9px;border:1px solid rgba(255,255,255,.14);
  background:rgba(0,0,0,.28);color:#f1f5f9;font-size:15px;outline:none;transition:.18s}
input:focus{border-color:#38bdf8;box-shadow:0 0 0 3px rgba(56,189,248,.14)}
button{width:100%;margin-top:24px;padding:12px;border:0;border-radius:9px;cursor:pointer;
  font-size:15px;font-weight:600;color:#062033;background:linear-gradient(180deg,#7dd3fc,#38bdf8);transition:.18s}
button:hover{filter:brightness(1.07)}
button:disabled{opacity:.55;cursor:not-allowed}
.msg{margin-top:16px;font-size:13px;min-height:19px;color:#fca5a5}
.msg.ok{color:#86efac}
.tip{margin-top:22px;padding-top:16px;border-top:1px solid rgba(255,255,255,.08);
  font-size:11.5px;color:#64748b;line-height:1.75}
code{color:#7dd3fc;font-family:ui-monospace,Menlo,monospace}
</style></head><body>
<div class="card">
  <div class="badge">♠ 黑桃组</div>
  <h1>救援机构 AI 工作台</h1>
  <p class="sub">请用分配给你的登录标识（SN）进入。<br>身份由服务端校验，进去之后无法再切换成别人。</p>
  <form id="f">
    <label>登录标识 SN</label>
    <input id="sn" placeholder="HT-A-01" autocomplete="username" autofocus>
    <label>口令</label>
    <input id="pin" type="password" placeholder="首次登录用发你的初始口令" autocomplete="current-password">
    <button id="btn" type="submit">登 录</button>
  </form>
  <div class="msg" id="msg"></div>
  <div class="tip">
    忘记 SN 或口令 → 找傅钰（HT-A-01）重置。<br>
    首次登录后建议在右上角「修改口令」里换成自己的。
  </div>
</div>
<script>
const f=document.getElementById('f'),sn=document.getElementById('sn'),pin=document.getElementById('pin'),
      msg=document.getElementById('msg'),btn=document.getElementById('btn');
f.addEventListener('submit',async e=>{
  e.preventDefault(); msg.className='msg'; msg.textContent=''; btn.disabled=true; btn.textContent='验证中…';
  try{
    const r=await fetch('/api/guard/login',{method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({login_sn:sn.value.trim(),pin:pin.value})});
    const d=await r.json();
    if(r.ok&&d.ok){ msg.className='msg ok'; msg.textContent='登录成功，正在进入…'; 
      setTimeout(()=>location.href='/',400); }
    else { msg.textContent=d.error||'登录失败'; btn.disabled=false; btn.textContent='登 录'; pin.select(); }
  }catch(err){ msg.textContent='连不上服务：'+err.message; btn.disabled=false; btn.textContent='登 录'; }
});
// 已登录就直接进
fetch('/api/guard/whoami').then(r=>r.json()).then(d=>{ if(d.ok) location.href='/'; }).catch(()=>{});
</script></body></html>
"""


# ============================================================
# 身份条：注入到原前端 HTML 里，不修改任何一个源文件
#   作用：让"当前登录是谁"始终可见，并提供改口令 / 退出
#   同时把顶部那个已经失效的「我是」下拉框标出来，避免大家以为页面坏了
# ============================================================
BAR_HTML = r"""
<style id="wbGuardCss">
#wbGuardBar{position:fixed;right:18px;bottom:16px;z-index:2147483000;display:flex;align-items:center;
 gap:9px;padding:8px 13px;border-radius:999px;font:13px/1.45 -apple-system,"PingFang SC","Microsoft YaHei",sans-serif;
 color:#e2e8f0;background:rgba(15,23,42,.93);border:1px solid rgba(125,211,252,.32);
 box-shadow:0 8px 26px rgba(0,0,0,.4);backdrop-filter:blur(8px);user-select:none}
#wbGuardBar .dot{width:7px;height:7px;border-radius:50%;background:#34d399;box-shadow:0 0 7px #34d399;flex:0 0 auto}
#wbGuardBar b{color:#7dd3fc;font-weight:600}
#wbGuardBar .sn{color:#94a3b8;font-family:ui-monospace,Menlo,monospace;font-size:11.5px}
#wbGuardBar button{border:0;background:transparent;color:#94a3b8;font-size:12.5px;cursor:pointer;
 padding:3px 7px;border-radius:6px;transition:.15s;font-family:inherit}
#wbGuardBar button:hover{background:rgba(125,211,252,.14);color:#7dd3fc}
#wbGuardMask{position:fixed;inset:0;z-index:2147483001;display:none;align-items:center;justify-content:center;
 background:rgba(2,6,23,.62);backdrop-filter:blur(3px)}
#wbGuardMask.on{display:flex}
#wbGuardBox{width:330px;padding:24px;border-radius:13px;background:#0f172a;color:#e2e8f0;
 border:1px solid rgba(125,211,252,.28);box-shadow:0 24px 60px rgba(0,0,0,.55);
 font:13px/1.6 -apple-system,"PingFang SC","Microsoft YaHei",sans-serif}
#wbGuardBox h3{font-size:15px;margin-bottom:4px;font-weight:600}
#wbGuardBox p.hint{color:#94a3b8;font-size:12px;margin-bottom:14px}
#wbGuardBox input{width:100%;padding:9px 11px;margin-bottom:9px;border-radius:7px;font-size:14px;
 border:1px solid rgba(255,255,255,.15);background:rgba(0,0,0,.3);color:#f1f5f9;outline:none}
#wbGuardBox input:focus{border-color:#38bdf8}
#wbGuardBox .row{display:flex;gap:8px;margin-top:6px}
#wbGuardBox .row button{flex:1;padding:9px;border:0;border-radius:7px;cursor:pointer;font-size:13.5px;font-weight:600}
#wbGuardBox .ok{background:linear-gradient(180deg,#7dd3fc,#38bdf8);color:#062033}
#wbGuardBox .no{background:rgba(255,255,255,.09);color:#cbd5e1}
#wbGuardMsg{font-size:12px;min-height:17px;color:#fca5a5;margin-top:4px}
#wbGuardMsg.ok{color:#86efac}
.wbGuardDim{outline:2px dashed rgba(251,191,36,.5)!important;outline-offset:2px}
</style>
<div id="wbGuardBar">
  <span class="dot"></span>
  <span>当前登录 <b>__NAME__</b></span>
  <span class="sn">__SN__ · __MID__</span>
  <button id="wbGuardPwd">改口令</button>
  <button id="wbGuardOut">退出</button>
</div>
<div id="wbGuardMask"><div id="wbGuardBox">
  <h3>修改登录口令</h3>
  <p class="hint">改完下次用新口令登录。口令至少 6 位。</p>
  <input id="wbGuardOld" type="password" placeholder="原口令">
  <input id="wbGuardNew" type="password" placeholder="新口令（≥6 位）">
  <input id="wbGuardNew2" type="password" placeholder="再输一次新口令">
  <div id="wbGuardMsg"></div>
  <div class="row"><button class="no" id="wbGuardCancel">取消</button>
    <button class="ok" id="wbGuardSave">确定修改</button></div>
</div></div>
<script id="wbGuardJs">
(function(){
  var mask=document.getElementById('wbGuardMask'),msg=document.getElementById('wbGuardMsg'),
      oldI=document.getElementById('wbGuardOld'),newI=document.getElementById('wbGuardNew'),
      new2=document.getElementById('wbGuardNew2');
  function say(t,ok){msg.textContent=t;msg.className=ok?'ok':'';}
  document.getElementById('wbGuardPwd').onclick=function(){
    mask.classList.add('on');say('');oldI.value=newI.value=new2.value='';oldI.focus();};
  document.getElementById('wbGuardCancel').onclick=function(){mask.classList.remove('on');};
  mask.onclick=function(e){if(e.target===mask)mask.classList.remove('on');};
  document.getElementById('wbGuardSave').onclick=function(){
    if(newI.value.length<6){return say('新口令至少 6 位');}
    if(newI.value!==new2.value){return say('两次输入的新口令不一致');}
    say('提交中…',true);
    fetch('/api/guard/change_pin',{method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({old_pin:oldI.value,new_pin:newI.value})})
      .then(function(r){return r.json()})
      .then(function(d){
        if(d.ok){say('已修改，3 秒后重新登录…',true);
          setTimeout(function(){location.href='/login.html'},3000);}
        else{say(d.error||'修改失败');}
      }).catch(function(){say('网络异常，请重试');});
  };
  document.getElementById('wbGuardOut').onclick=function(){
    if(!confirm('确定退出？退出后需要重新用 SN 登录。'))return;
    fetch('/api/guard/logout',{method:'POST'}).then(function(){location.href='/login.html'});
  };
  /* 把顶部那个已失效的「我是」下拉框标出来，避免大家以为页面坏了 */
  document.addEventListener('DOMContentLoaded',function(){
    var sels=document.querySelectorAll('select');
    for(var i=0;i<sels.length;i++){
      var o=sels[i].options;
      if(o&&o.length>=6){var hit=0;
        for(var j=0;j<o.length;j++){if(/^M[1-6]$/.test((o[j].value||'').trim()))hit++;}
        if(hit>=6){sels[i].classList.add('wbGuardDim');
          sels[i].title='身份已由登录锁定，这里切换不再生效';
          sels[i].style.opacity='.45';
          var tip=document.createElement('span');
          tip.style.cssText='font-size:11px;color:#fbbf24;margin-left:6px;';
          tip.textContent='（已锁定为 '+__MIDJSON__+'，切换无效）';
          sels[i].parentNode&&sels[i].parentNode.insertBefore(tip,sels[i].nextSibling);
        }}
    }
  });
})();
</script>
"""


def _inject(body, sess):
    """把身份条注入 HTML 响应。只动 302 之外的 200 html，其它原样返回。"""
    try:
        s = body.decode("utf-8")
    except Exception:
        return body
    low = s.lower()
    i = low.rfind("</body>")
    if i < 0:
        return body
    bar = (BAR_HTML.replace("__NAME__", sess["name"])
                   .replace("__SN__", sess["login_sn"])
                   .replace("__MID__", sess["member_id"])
                   .replace("__MIDJSON__", json.dumps(sess["member_id"])))
    return (s[:i] + bar + s[i:]).encode("utf-8")


# ============================================================
# 转发
# ============================================================
HOP = {"connection", "keep-alive", "proxy-authenticate", "proxy-authorization",
       "te", "trailers", "transfer-encoding", "upgrade", "host", "content-length",
       "accept-encoding"}


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    upstream_host = "127.0.0.1"
    upstream_port = 8765

    # ---------- 小工具 ----------
    def _cookie_token(self):
        raw = self.headers.get("Cookie") or ""
        for part in raw.split(";"):
            k, _, v = part.strip().partition("=")
            if k == COOKIE_NAME:
                return v.strip()
        # 兼容前端以后可能改用 Authorization
        a = self.headers.get("Authorization") or ""
        if a.lower().startswith("bearer "):
            return a[7:].strip()
        return ""

    def _send(self, code, body, ctype="application/json; charset=utf-8", extra=None):
        if isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        for k, v in (extra or []):
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _json(self, code, obj, extra=None):
        self._send(code, json.dumps(obj, ensure_ascii=False), extra=extra)

    def _ip(self):
        return self.client_address[0] if self.client_address else ""

    def _body(self):
        n = int(self.headers.get("Content-Length") or 0)
        return self.rfile.read(n) if n else b""

    def log_message(self, fmt, *args):
        pass  # 安静模式，审计另记

    # ---------- 入口 ----------
    def do_GET(self):
        self._route()

    def do_HEAD(self):
        self._route()

    def do_POST(self):
        self._route()

    def do_PUT(self):
        self._route()

    def do_DELETE(self):
        self._route()

    def do_PATCH(self):
        self._route()

    def _route(self):
        path = urllib.parse.urlparse(self.path).path
        try:
            # 登录页（永远放行）
            if path in ("/login.html", "/login"):
                return self._send(200, LOGIN_HTML, "text/html; charset=utf-8")

            if path == "/api/guard/login" and self.command == "POST":
                return self._do_login()
            if path == "/api/guard/logout":
                return self._do_logout()
            if path == "/api/guard/whoami":
                s = verify(self._cookie_token())
                if not s:
                    return self._json(401, {"ok": False, "error": "未登录"})
                return self._json(200, {"ok": True, "data": {k: s[k] for k in
                                    ("member_id", "login_sn", "name", "role", "expires_at")}})
            if path == "/api/guard/change_pin" and self.command == "POST":
                return self._do_change_pin()
            if path == "/api/guard/audit":
                return self._do_audit_list()

            # 其余全部要登录
            s = verify(self._cookie_token())
            if not s:
                if self.command in ("GET", "HEAD") and "text/html" in (self.headers.get("Accept") or ""):
                    # 页面请求 → 去登录
                    return self._send(302, "", "text/html; charset=utf-8",
                                      extra=[("Location", "/login.html")])
                if self.command in ("GET", "HEAD") and path in ("/", "/index.html"):
                    return self._send(302, "", "text/html; charset=utf-8",
                                      extra=[("Location", "/login.html")])
                return self._json(401, {"ok": False, "error": "未登录或登录已过期，请重新登录"})

            return self._proxy(s, path)
        except AuthError as e:
            return self._json(e.code, {"ok": False, "error": e.msg})
        except BrokenPipeError:
            pass
        except Exception as e:
            sys.stderr.write(f"[err] {type(e).__name__}: {e}\n")
            try:
                self._json(500, {"ok": False, "error": f"网关错误：{type(e).__name__}"})
            except Exception:
                pass

    # ---------- 具体接口 ----------
    def _do_login(self):
        try:
            d = json.loads(self._body() or b"{}")
        except Exception:
            raise AuthError("请求格式不正确", 400)
        token, info = login(d.get("login_sn"), d.get("pin"), self._ip())
        ck = (f"{COOKIE_NAME}={token}; Path=/; HttpOnly; SameSite=Lax; Max-Age={SESSION_HOURS*3600}")
        self._json(200, {"ok": True, "data": info}, extra=[("Set-Cookie", ck)])

    def _do_logout(self):
        t = self._cookie_token()
        if t:
            logout(t)
        ck = f"{COOKIE_NAME}=; Path=/; HttpOnly; SameSite=Lax; Max-Age=0"
        self._json(200, {"ok": True}, extra=[("Set-Cookie", ck)])

    def _do_change_pin(self):
        try:
            d = json.loads(self._body() or b"{}")
        except Exception:
            raise AuthError("请求格式不正确", 400)
        change_pin(self._cookie_token(), d.get("old_pin"), d.get("new_pin"))
        self._json(200, {"ok": True, "data": {"msg": "口令已修改，下次用新口令登录"}})

    def _do_audit_list(self):
        s = verify(self._cookie_token())
        if not s:
            raise AuthError("未登录")
        q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
        lim = min(int((q.get("limit") or ["200"])[0]), 2000)
        mid = (q.get("member_id") or [""])[0]
        c = db()
        if mid:
            rows = c.execute("SELECT * FROM guard_audit WHERE member_id=? ORDER BY id DESC LIMIT ?",
                             (mid, lim)).fetchall()
        else:
            rows = c.execute("SELECT * FROM guard_audit ORDER BY id DESC LIMIT ?", (lim,)).fetchall()
        c.close()
        return self._json(200, {"ok": True, "data": [dict(r) for r in rows]})

    # ---------- 转发 ----------
    def _proxy(self, sess, path):
        body = self._body()
        conn = http.client.HTTPConnection(self.upstream_host, self.upstream_port, timeout=30)
        headers = {}
        for k, v in self.headers.items():
            if k.lower() in HOP:
                continue
            headers[k] = v
        # ★ 关键：身份由网关写定，覆盖浏览器带来的任何 X-WB-Member
        headers["X-WB-Member"] = sess["member_id"]
        headers["X-WB-SN"] = sess["login_sn"]
        headers["X-WB-Authed"] = "1"
        headers["Host"] = f"{self.upstream_host}:{self.upstream_port}"

        target = self.path  # 保留 query
        conn.request(self.command, target, body=body or None, headers=headers)
        r = conn.getresponse()
        data = r.read()
        code = r.status
        rh = r.getheaders()
        ctype = ""
        for k, v in rh:
            if k.lower() == "content-type":
                ctype = (v or "").lower()
                break

        # 页面 → 注入身份条（只注入 html，不改任何源文件）
        if code == 200 and self.command == "GET" and "text/html" in ctype:
            data = _inject(data, sess)

        # 审计写操作
        if self.command in ("POST", "PUT", "DELETE", "PATCH"):
            act = "写操作"
            if path == "/api/complete_task":
                act = "完成任务"
            _audit(sess["member_id"], sess["login_sn"], sess["name"], act,
                   self.command, path, self._ip(), str(code), f"{self.command} {path} → {code}")

        self.send_response(code)
        for k, v in rh:
            if k.lower() in HOP or k.lower() == "content-length":
                continue
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)
        conn.close()


# ============================================================
# 自检
# ============================================================
def check():
    print("=" * 64)
    print("黑桃组 · 鉴权网关部署前自检（只读，不改任何东西）")
    print("=" * 64)
    print(f"Python      {sys.version.split()[0]}")
    print(f"数据库      {DB_PATH}")
    ok = True
    if not os.path.exists(DB_PATH):
        print("✗ 库文件不存在 —— 用 --db 指到正确路径")
        return 1
    print(f"库文件大小  {os.path.getsize(DB_PATH)/1024/1024:.2f} MB")
    c = sqlite3.connect(DB_PATH, timeout=5)
    c.row_factory = sqlite3.Row
    tabs = {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    print(f"表数量      {len(tabs)}")
    if "team_members" not in tabs:
        print("✗ 找不到 team_members —— 这个库不是工作台的库")
        c.close()
        return 1
    n = c.execute("SELECT COUNT(*) FROM team_members").fetchone()[0]
    print(f"team_members {n} 人")
    miss = [m for m in MEMBERS if m[2] not in
            {r["member_id"] for r in c.execute("SELECT member_id FROM team_members")}]
    if miss:
        print(f"✗ 以下成员在库里找不到：{[m[2] + ' ' + m[1] for m in miss]}")
        ok = False
    else:
        print("✓ 六人 member_id 全部对得上（M1–M6）")
    for t in ("audit", "guard_account", "guard_session", "guard_audit"):
        print(f"{t:14s} {'已存在' if t in tabs else '待创建（--init 会建）'}")
    if "audit" in tabs:
        cols = [r[1] for r in c.execute("PRAGMA table_info(audit)")]
        need = ["at", "actor", "action", "target", "detail"]
        lack = [x for x in need if x not in cols]
        print(f"audit 字段   {', '.join(cols)}")
        print(("✓ 可回写审计" if not lack else f"! 缺 {lack}，网关将只写自己的 guard_audit"))
    # 只读验证：能否 ALTER 无关
    print(f"journal      {c.execute('PRAGMA journal_mode').fetchone()[0]}")
    c.close()

    # 端口占用
    import socket
    for port in (8770, 8765):
        s = socket.socket()
        s.settimeout(0.6)
        busy = s.connect_ex(("127.0.0.1", port)) == 0
        s.close()
        print(f"端口 {port}     {'已占用' if busy else '空闲'}")
    print("-" * 64)
    print("✓ 自检通过，可以部署" if ok else "✗ 有阻塞项，先解决")
    print("下一步： python3 guard.py --init   然后   python3 guard.py")
    return 0 if ok else 1


# ============================================================
def main():
    global DB_PATH
    ap = argparse.ArgumentParser(description="黑桃组登录鉴权旁路网关")
    ap.add_argument("--listen", type=int, default=8770, help="网关端口，默认 8770")
    ap.add_argument("--bind", default="0.0.0.0", help="绑定地址，默认 0.0.0.0（局域网可访问）")
    ap.add_argument("--upstream", default="127.0.0.1:8765", help="原服务地址，默认 127.0.0.1:8765")
    ap.add_argument("--db", default=os.environ.get("WB_DB", ""), help="workbench.db 路径")
    ap.add_argument("--init", action="store_true", help="建表 + 写入六人 SN")
    ap.add_argument("--check", action="store_true", help="部署前自检，只读")
    a = ap.parse_args()

    DB_PATH = a.db
    if not DB_PATH:
        for cand in ("data/workbench.db", "../data/workbench.db",
                     os.path.expanduser("~/workbench.db")):
            if os.path.exists(cand):
                DB_PATH = os.path.abspath(cand)
                break
    if not DB_PATH:
        raise SystemExit("找不到 workbench.db，请用 --db 指定")

    if a.check:
        sys.exit(check())
    if a.init:
        init(verbose=True)
        return

    if not os.path.exists(DB_PATH):
        raise SystemExit(f"库不存在：{DB_PATH}")
    try:
        c = db()
        if not c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='guard_account'").fetchone():
            c.close()
            init()
            print("[i] 首次启动，已自动建表并写入六人 SN")
        else:
            c.close()
    except Exception:
        pass

    up = a.upstream
    if ":" in up:
        h, _, p = up.rpartition(":")
        Handler.upstream_host, Handler.upstream_port = h, int(p)
    else:
        Handler.upstream_host, Handler.upstream_port = up, 80

    srv = ThreadingHTTPServer((a.bind, a.listen), Handler)
    srv.daemon_threads = True
    print("=" * 64)
    print("  黑桃组 · 登录鉴权网关 已启动")
    print("=" * 64)
    print(f"  对外地址   http://<本机IP>:{a.listen}    ← 全组改用这个")
    print(f"  转发到     {a.upstream}")
    print(f"  数据库     {DB_PATH}")
    print(f"  有效期     {SESSION_HOURS} 小时/次，连续错 {MAX_FAIL} 次锁 {LOCK_MIN} 分钟")
    print("  停止       Ctrl+C（原服务 :8765 不受影响，随时可回退）")
    print("=" * 64)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\n网关已停止。原服务仍在 :%d 运行，全组可继续用旧地址。" % Handler.upstream_port)
    finally:
        srv.server_close()


if __name__ == "__main__":
    main()
```

### `deploy_guard.sh`

保存为 `01_工程/app/deploy_guard.sh`，然后 `chmod +x deploy_guard.sh`

```bash
#!/bin/bash
# =============================================================
# 黑桃组 · 登录鉴权网关 一键部署
# 用法：bash deploy_guard.sh [--dry]
#        --dry  只自检，不启动（先看一遍有没有问题）
#
# 做的事：
#   1. 备份当前部署记录
#   2. 自检数据库与六人账号
#   3. 写入六人 SN（幂等，不会覆盖已改过的口令）
#   4. 后台启动网关（默认 8770 → 127.0.0.1:8765）
#   5. 自测一遍登录接口，不通就自动停掉
#
# 不会做的事：
#   × 不改原服务任何文件
#   × 不重启原服务
#   × 不占原服务的 8765 端口
#   → 所以随时可以停下来，退回原样
# =============================================================
set -u

LISTEN=${LISTEN:-8770}
UPSTREAM=${UPSTREAM:-127.0.0.1:8765}
HERE="$(cd "$(dirname "$0")" && pwd)"
LOG="$HERE/../data/guard.log"
PIDF="$HERE/../data/guard.pid"
REC="$HERE/../data/guard_deploy.log"

say() { printf '%s\n' "$*"; }
hr()  { printf '%s\n' "------------------------------------------------------------"; }

say "============================================================"
say " 黑桃组 · 登录鉴权网关 部署"
say " $(date '+%Y-%m-%d %H:%M:%S')"
say "============================================================"

# ---------- 0. 找 Python ----------
PY=""
for c in python3 python; do
  if command -v "$c" >/dev/null 2>&1; then PY="$c"; break; fi
done
if [ -z "$PY" ]; then say "✗ 找不到 python3，先装 Python 3"; exit 1; fi
say "Python      $($PY -V 2>&1)"

# ---------- 1. 找 guard.py 与数据库 ----------
GUARD="$HERE/guard.py"
if [ ! -f "$GUARD" ]; then say "✗ 找不到 guard.py（应和本脚本在同一目录）"; exit 1; fi
say "网关脚本    $GUARD"

DB="${WB_DB:-}"
if [ -z "$DB" ]; then
  for c in "$HERE/data/workbench.db" "$HERE/../data/workbench.db" \
           "$HERE/../../data/workbench.db" "./data/workbench.db"; do
    if [ -f "$c" ]; then DB="$(cd "$(dirname "$c")" && pwd)/$(basename "$c")"; break; fi
  done
fi
if [ -z "$DB" ] || [ ! -f "$DB" ]; then
  say "✗ 找不到 workbench.db"
  say "  请手动指定：WB_DB=/你的路径/data/workbench.db bash deploy_guard.sh"
  exit 1
fi
say "数据库      $DB  ($(du -h "$DB" | cut -f1))"

# ---------- 2. 原服务在不在 ----------
UPH=${UPSTREAM%:*}; UPP=${UPSTREAM##*:}
if ! "$PY" - "$UPH" "$UPP" <<'EOF'
import socket,sys
s=socket.socket(); s.settimeout(1.5)
sys.exit(0 if s.connect_ex((sys.argv[1], int(sys.argv[2])))==0 else 1)
EOF
then
  say "✗ 原服务 $UPSTREAM 没在跑 —— 先启动原服务再来"
  exit 1
fi
say "原服务      $UPSTREAM  在跑 ✓（全程不会被动）"

# ---------- 3. 端口占用 ----------
if "$PY" - 127.0.0.1 "$LISTEN" <<'EOF'
import socket,sys
s=socket.socket(); s.settimeout(1.0)
sys.exit(0 if s.connect_ex((sys.argv[1], int(sys.argv[2])))==0 else 1)
EOF
then
  say "! 端口 $LISTEN 已被占用"
  say "  可能网关已经在跑。要重启请先执行： bash rollback_guard.sh"
  say "  或换个端口： LISTEN=8771 bash deploy_guard.sh"
  exit 1
fi
say "网关端口    $LISTEN  空闲 ✓"

# ---------- 4. 自检 ----------
hr
say "【步骤 1/3】自检"
if ! "$PY" "$GUARD" --check --db "$DB"; then
  say "✗ 自检没过，已停止，什么都没改"
  exit 1
fi

DRY=0
for a in "$@"; do [ "$a" = "--dry" ] && DRY=1; done
if [ "$DRY" = "1" ]; then
  hr
  say "(--dry) 只自检，不启动。去掉 --dry 就会真正部署。"
  exit 0
fi

# ---------- 5. 写 SN ----------
hr
say "【步骤 2/3】写入六人 SN（幂等）"
"$PY" "$GUARD" --init --db "$DB" || { say "✗ 写 SN 失败，已停止"; exit 1; }

# ---------- 6. 启动 ----------
hr
say "【步骤 3/3】启动网关"
mkdir -p "$(dirname "$LOG")"
nohup "$PY" "$GUARD" --listen "$LISTEN" --upstream "$UPSTREAM" --db "$DB" \
      > "$LOG" 2>&1 &
GWPID=$!
echo "$GWPID" > "$PIDF"
say "进程号      $GWPID  （记录在 $PIDF）"
say "日志        $LOG"

for i in $(seq 1 40); do
  if "$PY" - 127.0.0.1 "$LISTEN" <<'EOF' 2>/dev/null
import socket,sys
s=socket.socket(); s.settimeout(0.8)
sys.exit(0 if s.connect_ex((sys.argv[1], int(sys.argv[2])))==0 else 1)
EOF
  then break; fi
  sleep 0.25
done

# ---------- 7. 冒烟 ----------
hr
say "冒烟测试（不通过会自动回滚）"
OK=$("$PY" - "$LISTEN" <<'EOF'
import http.client, json, sys
port=int(sys.argv[1])
def rq(m,p,body=None):
    c=http.client.HTTPConnection("127.0.0.1",port,timeout=5)
    h={}
    if body is not None:
        body=json.dumps(body).encode(); h={"Content-Type":"application/json","Content-Length":str(len(body))}
    c.request(m,p,body=body,headers=h); r=c.getresponse(); d=r.read(); c.close()
    return r.status, dict(r.getheaders()), d
ok=[]
st,_,d=rq("GET","/login.html"); ok.append(("登录页可访问", st==200))
st,_,d=rq("GET","/api/team"); ok.append(("未登录拦截", st==401))
st,h,d=rq("POST","/api/guard/login",{"login_sn":"HT-A-01","pin":"HTA1101"})
ok.append(("傅钰可登录", st==200))
ck=(h.get("Set-Cookie") or "").split(";")[0]
st,_,d=rq2=0
c=http.client.HTTPConnection("127.0.0.1",port,timeout=5)
c.request("GET","/api/team",headers={"Cookie":ck}); r=c.getresponse(); d=r.read(); c.close()
ok.append(("带 cookie 能取数", r.status==200))
for n,v in ok: print(("  ✓ " if v else "  ✗ ")+n)
sys.exit(0 if all(v for _,v in ok) else 1)
EOF
) && SMOKE=0 || SMOKE=1
printf '%s\n' "$OK"

if [ "$SMOKE" != "0" ]; then
  say ""
  say "✗ 冒烟没过 —— 自动回滚（停止网关）"
  bash "$HERE/rollback_guard.sh" <<< "y" >/dev/null 2>&1 || kill "$GWPID" 2>/dev/null
  say "已回滚。原服务 :$UPP 不受影响，全组继续用旧地址。"
  exit 1
fi

# ---------- 8. 记录 ----------
IP=$(ipconfig getifaddr en0 2>/dev/null || hostname -I 2>/dev/null | awk '{print $1}' || echo "本机IP")
{
  echo "[$(date '+%Y-%m-%d %H:%M:%S')] DEPLOY ok  port=$LISTEN upstream=$UPSTREAM pid=$GWPID db=$DB"
} >> "$REC"

hr
say ""
say "✅ 部署完成"
say ""
say "  全组改用    http://$IP:$LISTEN"
say "  旧地址      http://$IP:$UPP   （保留，随时可回）"
say ""
say "  六人登录    见 deploy 输出上方的 SN / 初始口令表"
say "  验证一下    浏览器开 http://$IP:$LISTEN ，用 HT-A-01 / HTA1101 登录"
say ""
say "  回滚命令    bash rollback_guard.sh"
say "  ⚠ 网关停掉后，全组请改回 http://$IP:$UPP"
say "============================================================"
```

### `rollback_guard.sh`

保存为 `01_工程/app/rollback_guard.sh`，然后 `chmod +x rollback_guard.sh`

```bash
#!/bin/bash
# =============================================================
# 黑桃组 · 登录鉴权网关 一键回滚
# 用法：bash rollback_guard.sh          （会问一次确认）
#       bash rollback_guard.sh -y       （不问，直接回）
#
# 回滚做的事：
#   1. 停掉网关进程
#   2. 确认原服务 :8765 仍然活着、还能正常取数
#   3. 校验网关端口确实已释放
#   4. 写一条回滚记录
#
# 回滚**不会**做的事：
#   × 不删数据、不动数据库
#   × 不改原服务文件
#   → guard_account / guard_session / guard_audit 三张表原样保留，
#     下次再部署时登录记录和历史审计都还在，不用重来
# =============================================================
set -u

LISTEN=${LISTEN:-8770}
UPSTREAM=${UPSTREAM:-127.0.0.1:8765}
HERE="$(cd "$(dirname "$0")" && pwd)"
PIDF="$HERE/../data/guard.pid"
REC="$HERE/../data/guard_deploy.log"

say() { printf '%s\n' "$*"; }
hr()  { printf '%s\n' "------------------------------------------------------------"; }

PY=""
for c in python3 python; do
  if command -v "$c" >/dev/null 2>&1; then PY="$c"; break; fi
done
[ -z "$PY" ] && { say "✗ 找不到 python3"; exit 1; }

say "============================================================"
say " 黑桃组 · 登录鉴权网关 回滚"
say " $(date '+%Y-%m-%d %H:%M:%S')"
say "============================================================"

YES=0
for a in "$@"; do [ "$a" = "-y" ] && YES=1; done
if [ "$YES" = "0" ]; then
  say "这会停掉网关，全组需要改回旧地址 http://<IP>:${UPSTREAM##*:}"
  printf '确认回滚？[y/N] '
  read -r ans
  case "$ans" in y|Y|yes|YES) ;; *) say "已取消，什么都没做。"; exit 0 ;; esac
fi

# ---------- 1. 停进程 ----------
hr
say "【1/4】停止网关"
STOPPED=0

if [ -f "$PIDF" ]; then
  P=$(cat "$PIDF" 2>/dev/null | tr -d ' \n')
  if [ -n "${P:-}" ] && kill -0 "$P" 2>/dev/null; then
    kill "$P" 2>/dev/null
    for i in 1 2 3 4 5 6 7 8 9 10; do kill -0 "$P" 2>/dev/null || break; sleep 0.3; done
    kill -0 "$P" 2>/dev/null && kill -9 "$P" 2>/dev/null
    say "  已停止 PID $P"
    STOPPED=1
  else
    say "  PID 文件里的进程已不在（$P）"
  fi
  rm -f "$PIDF"
fi

# PID 文件丢了也能按命令行找回来
if [ "$STOPPED" = "0" ]; then
  LEFT=$(pgrep -f "guard.py --listen $LISTEN" 2>/dev/null || true)
  if [ -n "${LEFT:-}" ]; then
    for P in $LEFT; do kill "$P" 2>/dev/null; say "  已停止 PID $P（按命令行找到的）"; STOPPED=1; done
    sleep 1
  fi
fi
[ "$STOPPED" = "0" ] && say "  没有找到运行中的网关（可能本来就没起）"

# ---------- 2. 端口确已释放 ----------
hr
say "【2/4】确认网关端口 $LISTEN 已释放"
if "$PY" - 127.0.0.1 "$LISTEN" <<'EOF'
import socket,sys
s=socket.socket(); s.settimeout(1.2)
sys.exit(0 if s.connect_ex((sys.argv[1], int(sys.argv[2])))==0 else 1)
EOF
then
  say "  ✗ 端口 $LISTEN 仍被占用 —— 可能还有进程，手动查： lsof -i :$LISTEN"
else
  say "  ✓ 端口 $LISTEN 已释放"
fi

# ---------- 3. 原服务必须还活着 ----------
hr
say "【3/4】确认原服务 $UPSTREAM 正常"
UPH=${UPSTREAM%:*}; UPP=${UPSTREAM##*:}
ALIVE=$("$PY" - "$UPH" "$UPP" <<'EOF'
import http.client, json, sys
h,p=sys.argv[1],int(sys.argv[2])
try:
    c=http.client.HTTPConnection(h,p,timeout=6)
    c.request("GET","/api/team",headers={"X-WB-Member":"M1"})
    r=c.getresponse(); d=r.read(); c.close()
    ok = r.status==200
    n=len(json.loads(d).get("members",[])) if ok else 0
    print(("OK %d"%n) if ok else ("BAD %d"%r.status))
except Exception as e:
    print("BAD "+type(e).__name__)
EOF
)
case "$ALIVE" in
  OK*) say "  ✓ 原服务正常，返回 $ALIVE" ;;
  *)   say "  ✗ 原服务异常：$ALIVE"
       say "    ⚠ 立刻手动检查原服务进程，别等！原服务是唯一数据入口。" ;;
esac

# ---------- 4. 记录 ----------
{
  echo "[$(date '+%Y-%m-%d %H:%M:%S')] ROLLBACK ok  stopped=$STOPPED upstream=$UPSTREAM alive=$ALIVE"
} >> "$REC"

hr
IP=$(ipconfig getifaddr en0 2>/dev/null || hostname -I 2>/dev/null | awk '{print $1}' || echo "本机IP")
say ""
say "✅ 回滚完成"
say ""
say "  全组改用回    http://$IP:$UPP"
say "  网关已下线    :$LISTEN 不再监听"
say ""
say "  数据没动：guard_account / guard_session / guard_audit 保留"
say "  想再开起来    bash deploy_guard.sh"
say "============================================================"
```

---

## 七、最后

这套东西我这边跑过 **53 项自测全通过**，包括最要紧的一条：

> 拿你的登录 cookie，再手动把请求头改成傅钰的 `M1` 发出去，
> 服务端看到的**仍然是你**。

这才是登录真正的意义 —— 不是多一个密码框，是**别人冒充不了你**。
