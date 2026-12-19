#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
黑桃组 · 救援机构 AI 工作台 · 登录与审计 auth.py
契约版本：v1.1（SN 鉴权新增，2026-11-01 17:50）
维护：傅钰（A / 统筹与集成）｜复核：周易（F）

设计原则
  1. 只用标准库（hashlib / hmac / secrets / sqlite3），零新依赖，跟王丹的技术栈一致
  2. **不改动已冻结的 12 张业务表**，新增 3 张独立表：team_members / audit_log / auth_lock
     —— 符合 store.py 头注释「只加不改」
  3. 口令永不落明文：存 sha256(salt + pin)，盐每人一串
  4. 令牌只存在服务端内存 → 服务重启即失效（可接受：重启后重新登录）

对外只有 5 个函数，server.py 只调这 5 个：
    auth.init()                      建表 + 回填六人 SN（幂等，可反复跑）
    auth.login(sn, pin, ip)          登录，返回 token
    auth.whoami(token)               令牌 → 成员信息 / None
    auth.logout(token)               注销
    auth.audit(actor, action, target, detail)   写一条审计

铁律：任何写操作都必须先 whoami 成功，否则 401。审计里的 actor_sn 由令牌解析得出，
不读请求头、不读前端传的名字 —— 这是「轨迹可证明」的地基。
"""
import hashlib, hmac, json, os, secrets, sqlite3, sys
from datetime import datetime, timedelta

BASE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.dirname(BASE)
sys.path.insert(0, BASE)
import store

TZ = "+08:00"
TOKEN_TTL_MIN = 8 * 60          # 令牌有效期 8 小时（一个工作日）
MAX_FAIL      = 5               # 连续失败上限
LOCK_MIN      = 10              # 锁定时长

# ----------------------------------------------------------------
# 六人登录标识（SN）分配表 —— 与《黑桃_六人登录SN与鉴权方案_v1》第二节一致
# 规则：HT - 岗位字母 - 序号      平台 M 号保持不动，SN 叠加在它上面
# ----------------------------------------------------------------
MEMBERS = [
    # SN          姓名     平台ID  岗位  职责                         初始口令
    ("HT-A-01", "傅钰",   "M1", "A", "统筹与集成（兼设置与备份）", "HTA1101"),
    ("HT-B-02", "李海峰", "M3", "B", "知识库",                    "HTB1102"),
    ("HT-C-03", "王爱红", "M2", "C", "功能与界面",                 "HTC1103"),
    ("HT-D-04", "王丹",   "M4", "D", "物资与数据",                 "HTD1104"),
    ("HT-E-05", "王文娇", "M5", "E", "AI 与日报",                  "HTE1105"),
    ("HT-F-06", "周易",   "M6", "F", "测试与交付",                 "HTF1106"),
]

COLORS = {"A": "#1f5fbf", "B": "#7c3aed", "C": "#0e7490",
          "D": "#b45309", "E": "#be123c", "F": "#15803d"}

# 内存会话：{token: {"member_id","sn","name","group_key","exp"}}
_SESS = {}


# ---------------- 基础 ----------------
def _conn():
    c = sqlite3.connect(store.DB_PATH, timeout=10)
    c.row_factory = sqlite3.Row
    return c


def now():
    return datetime.now().astimezone().isoformat(timespec="seconds") if False else \
        datetime.now().strftime("%Y-%m-%dT%H:%M:%S") + TZ


def _hash(pin: str, salt: str) -> str:
    return hashlib.sha256((salt + pin).encode("utf-8")).hexdigest()


def _fp(token: str) -> str:
    """令牌指纹：审计里留 8 位，既能对上人又不泄露令牌本身。"""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()[:8]


# ---------------- 建表 + 回填 ----------------
def init(verbose=False):
    """幂等：反复跑不会重复插、不会覆盖已改过的口令。"""
    c = _conn()
    c.executescript("""
    CREATE TABLE IF NOT EXISTS team_members (
        member_id     TEXT PRIMARY KEY,
        name          TEXT NOT NULL,
        group_key     TEXT NOT NULL,
        role          TEXT NOT NULL,
        color         TEXT,
        seat          INTEGER,
        joined_at     TEXT,
        last_seen     TEXT,
        login_sn      TEXT UNIQUE,
        pin_hash      TEXT,
        pin_set_at    TEXT,
        pin_fail      INTEGER DEFAULT 0,
        lock_until    TEXT,
        last_login_at TEXT,
        login_count   INTEGER DEFAULT 0,
        role_code     TEXT DEFAULT 'member',   -- v2.0 admin|owner|member|guest
        scope_projects TEXT DEFAULT '',        -- v2.0 'P01,P02'；空=全部
        status        TEXT DEFAULT 'active',   -- v2.0 active|disabled
        must_change_pin INTEGER DEFAULT 0,     -- v2.0 首登强制改密
        wechat_openid TEXT DEFAULT ''          -- v2.0 预留，不启用
    );
    CREATE TABLE IF NOT EXISTS audit_log (
        id        INTEGER PRIMARY KEY AUTOINCREMENT,
        at        TEXT NOT NULL,
        actor     TEXT NOT NULL,          -- 平台名（M 号对应的姓名）
        actor_sn  TEXT,                   -- 登录标识，鉴权后的唯一可信来源
        member_id TEXT,
        token_fp  TEXT,                   -- 令牌指纹，可对上具体会话
        action    TEXT NOT NULL,
        target    TEXT,
        detail    TEXT,
        ip        TEXT,
        authed    INTEGER DEFAULT 0,      -- 1=经过令牌校验  0=未鉴权署名（兼容期）
        obj_table TEXT DEFAULT '',        -- v2.0 对象表
        obj_pk    TEXT DEFAULT '',        -- v2.0 主键 JSON
        old_json  TEXT DEFAULT '',        -- v2.0 原值（仅变化字段）
        new_json  TEXT DEFAULT '',        -- v2.0 新值（仅变化字段）
        legacy    INTEGER DEFAULT 0       -- v2.0 1=历史行，无前后值
    );
    CREATE TABLE IF NOT EXISTS auth_lock (
        login_sn   TEXT PRIMARY KEY,
        fail_count INTEGER DEFAULT 0,
        lock_until TEXT,
        updated_at TEXT
    );
    CREATE INDEX IF NOT EXISTS ix_audit_at      ON audit_log(at);
    CREATE INDEX IF NOT EXISTS ix_audit_sn      ON audit_log(actor_sn);
    CREATE INDEX IF NOT EXISTS ix_audit_member  ON audit_log(member_id);
    """)

    # 加列（老库升级用；已存在就跳过）
    have = {r[1] for r in c.execute("PRAGMA table_info(team_members)")}
    for col, ddl in [("login_sn", "TEXT"), ("pin_hash", "TEXT"), ("pin_set_at", "TEXT"),
                     ("pin_fail", "INTEGER DEFAULT 0"), ("lock_until", "TEXT"),
                     ("last_login_at", "TEXT"), ("login_count", "INTEGER DEFAULT 0")]:
        if col not in have:
            c.execute(f"ALTER TABLE team_members ADD COLUMN {col} {ddl}")

    added = 0
    for sn, name, mid, gk, role, pin in MEMBERS:
        row = c.execute("SELECT member_id, pin_hash FROM team_members WHERE member_id=?",
                        (mid,)).fetchone()
        if row is None:
            salt = secrets.token_hex(8)
            c.execute("""INSERT INTO team_members
                (member_id,name,group_key,role,color,seat,joined_at,last_seen,
                 login_sn,pin_hash,pin_set_at,pin_fail,login_count)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,0,0)""",
                      (mid, name, gk, role, COLORS[gk], int(mid[1:]),
                       now(), now(), sn, f"{salt}${_hash(pin, salt)}", now()))
            added += 1
        else:
            # 只补 SN，不动已改过的口令
            c.execute("UPDATE team_members SET login_sn=?, role=?, group_key=?, color=? "
                      "WHERE member_id=? AND (login_sn IS NULL OR login_sn='')",
                      (sn, role, gk, COLORS[gk], mid))
            if row["pin_hash"] is None:
                salt = secrets.token_hex(8)
                c.execute("UPDATE team_members SET pin_hash=?, pin_set_at=? WHERE member_id=?",
                          (f"{salt}${_hash(pin, salt)}", now(), mid))
    c.commit()
    n = c.execute("SELECT COUNT(*) FROM team_members").fetchone()[0]
    c.close()
    if verbose:
        print(f"[auth.init] team_members={n}（新增 {added}）｜audit_log 就绪")
    return {"members": n, "added": added}


# ---------------- 登录 ----------------
def _locked(sn):
    c = _conn()
    r = c.execute("SELECT lock_until FROM auth_lock WHERE login_sn=?", (sn,)).fetchone()
    c.close()
    if not r or not r["lock_until"]:
        return 0
    try:
        until = datetime.strptime(r["lock_until"], "%Y-%m-%dT%H:%M:%S")
    except Exception:
        return 0
    left = (until - datetime.now()).total_seconds()
    return int(left) if left > 0 else 0


def _bump_fail(sn, ok):
    c = _conn()
    if ok:
        c.execute("INSERT INTO auth_lock(login_sn,fail_count,lock_until,updated_at) "
                  "VALUES(?,0,NULL,?) ON CONFLICT(login_sn) DO UPDATE SET "
                  "fail_count=0, lock_until=NULL, updated_at=excluded.updated_at",
                  (sn, now()))
    else:
        r = c.execute("SELECT fail_count FROM auth_lock WHERE login_sn=?", (sn,)).fetchone()
        n = (r["fail_count"] if r else 0) + 1
        lock = (datetime.now() + timedelta(minutes=LOCK_MIN)).strftime("%Y-%m-%dT%H:%M:%S") \
            if n >= MAX_FAIL else None
        c.execute("INSERT INTO auth_lock(login_sn,fail_count,lock_until,updated_at) "
                  "VALUES(?,?,?,?) ON CONFLICT(login_sn) DO UPDATE SET "
                  "fail_count=excluded.fail_count, lock_until=excluded.lock_until, "
                  "updated_at=excluded.updated_at", (sn, n, lock, now()))
    c.commit()
    c.close()


def login(sn, pin, ip=""):
    """成功返回 dict(token, member_id, sn, name, role, group_key, exp)；失败抛 AuthError。"""
    sn = (sn or "").strip().upper()
    pin = (pin or "").strip()
    if not sn or not pin:
        raise AuthError("登录标识和口令都要填")

    left = _locked(sn)
    if left:
        raise AuthError(f"连续输错已锁定，请 {left // 60 + 1} 分钟后再试", 429)

    c = _conn()
    r = c.execute("SELECT * FROM team_members WHERE login_sn=?", (sn,)).fetchone()
    if r is None or not r["pin_hash"]:
        c.close()
        _bump_fail(sn, False)
        raise AuthError("登录标识或口令不正确", 401)

    try:
        salt, expect = r["pin_hash"].split("$", 1)
    except ValueError:
        c.close()
        raise AuthError("账号口令数据损坏，请联系傅钰重置", 500)

    if not hmac.compare_digest(_hash(pin, salt), expect):
        c.close()
        _bump_fail(sn, False)
        raise AuthError("登录标识或口令不正确", 401)

    _bump_fail(sn, True)
    token = secrets.token_urlsafe(24)
    exp = datetime.now() + timedelta(minutes=TOKEN_TTL_MIN)
    info = {"member_id": r["member_id"], "sn": r["login_sn"], "name": r["name"],
            "role": r["role"], "group_key": r["group_key"],
            "must_change_pin": (int(r["must_change_pin"] or 0)
                                if "must_change_pin" in r.keys() else 0),
            "exp": exp.strftime("%Y-%m-%dT%H:%M:%S") + TZ}
    _SESS[token] = info

    c.execute("UPDATE team_members SET last_login_at=?, login_count=COALESCE(login_count,0)+1, "
              "last_seen=? WHERE member_id=?", (now(), now(), r["member_id"]))
    c.commit()
    c.close()

    audit(info["name"], "登录", "平台", f"{info['sn']} 登录成功",
          member_id=info["member_id"], token=token, ip=ip, authed=1)
    return dict(info, token=token, exp=info["exp"])


def whoami(token):
    if not token:
        return None
    s = _SESS.get(token)
    if not s:
        return None
    try:
        exp = datetime.strptime(s["exp"][:19], "%Y-%m-%dT%H:%M:%S")
    except Exception:
        exp = None
    if exp and datetime.now() > exp:
        _SESS.pop(token, None)
        return None
    return s


def logout(token, ip=""):
    s = _SESS.pop(token, None)
    if s:
        audit(s["name"], "退出登录", "平台", f"{s['sn']} 主动退出",
              member_id=s["member_id"], token=token, ip=ip, authed=1)
    return bool(s)


def sessions():
    """当前在线会话（不含令牌本体），设置页展示用。"""
    return [{"sn": v["sn"], "name": v["name"], "role": v["role"],
             "exp": v["exp"]} for v in _SESS.values()]


# ---------------- 审计 ----------------
_AUDIT_V2 = None


def _has_audit_cols(con):
    """v2.0 列是否已迁移；未迁移时降级为 v1.21 写法，保证老库能跑。"""
    global _AUDIT_V2
    if _AUDIT_V2 is None:
        _AUDIT_V2 = "old_json" in [r[1] for r in con.execute("PRAGMA table_info(audit_log)")]
    return _AUDIT_V2


def audit(actor, action, target="", detail="", member_id=None, token=None,
          ip="", authed=0, actor_sn=None, obj_table="", obj_pk="", old=None, new=None):
    """写一条审计。authed=1 表示身份来自令牌；0 表示未鉴权署名（兼容期，会被标黄）。

    v2.0 / FR-204：old / new 传 dict 时落结构化前后值（old_json / new_json），
    未传则写空串，由 legacy 标记区分「历史无前后值」与「本次未变更」。
    """
    row = None
    if token:
        s = _SESS.get(token)
        if s:
            actor, member_id, actor_sn = s["name"], s["member_id"], s["sn"]
            authed = 1
    if actor_sn is None and member_id:
        c0 = _conn()
        r0 = c0.execute("SELECT login_sn FROM team_members WHERE member_id=?",
                        (member_id,)).fetchone()
        c0.close()
        actor_sn = r0["login_sn"] if r0 else None
    if authed and not actor_sn:
        authed = 0                      # 有令牌却查不到 SN，按未鉴权处理，宁可标低

    c = _conn()
    base = (now(), actor or "未知", actor_sn, member_id, _fp(token) if token else None,
            action, target, detail, ip, 1 if authed else 0)
    if _has_audit_cols(c):
        cur = c.execute("""INSERT INTO audit_log(at,actor,actor_sn,member_id,token_fp,
                           action,target,detail,ip,authed,obj_table,obj_pk,old_json,new_json)
                           VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                        base + (obj_table, obj_pk,
                                json.dumps(old, ensure_ascii=False, default=str) if old is not None else "",
                                json.dumps(new, ensure_ascii=False, default=str) if new is not None else ""))
    else:
        cur = c.execute("""INSERT INTO audit_log(at,actor,actor_sn,member_id,token_fp,
                           action,target,detail,ip,authed) VALUES(?,?,?,?,?,?,?,?,?,?)""",
                        base)
    rid = cur.lastrowid
    c.commit()
    c.close()
    return rid


def audit_rows(limit=200, sn=None, member_id=None, authed=None):
    c = _conn()
    sql = "SELECT * FROM audit_log WHERE 1=1"
    args = []
    if sn:
        sql += " AND actor_sn=?"
        args.append(sn)
    if member_id:
        sql += " AND member_id=?"
        args.append(member_id)
    if authed is not None:
        sql += " AND authed=?"
        args.append(1 if authed else 0)
    sql += " ORDER BY id DESC LIMIT ?"
    args.append(int(limit))
    rows = [dict(r) for r in c.execute(sql, args)]
    c.close()
    return rows


def members():
    c = _conn()
    rows = [dict(r) for r in c.execute(
        "SELECT member_id,name,group_key,role,login_sn,last_login_at,login_count,"
        "pin_set_at FROM team_members ORDER BY seat")]  # DEF-018：去掉 pin_fail，防口令枚举辅助
    c.close()
    return rows


def change_pin(token, old_pin, new_pin):
    """本人改口令：必须先验旧口令。初始口令一改，原表里的示例口令就作废了。"""
    s = whoami(token)
    if not s:
        raise AuthError("未登录或会话已过期", 401)
    if not new_pin or len(new_pin) < 6:
        raise AuthError("新口令至少 6 位")
    c = _conn()
    r = c.execute("SELECT pin_hash FROM team_members WHERE member_id=?", (s["member_id"],)).fetchone()
    salt, expect = r["pin_hash"].split("$", 1)
    if not hmac.compare_digest(_hash(old_pin or "", salt), expect):
        c.close()
        raise AuthError("原口令不正确", 401)
    salt2 = secrets.token_hex(8)
    c.execute("UPDATE team_members SET pin_hash=?, pin_set_at=?, must_change_pin=0 "
              "WHERE member_id=?",
              (f"{salt2}${_hash(new_pin, salt2)}", now(), s["member_id"]))
    c.commit()
    c.close()
    # 会话缓存里也存着登录那一刻的 must_change_pin 快照，不清会导致
    # 前端闸门 reload 后依旧读到 1 → 改完密还被拦，无限循环（v2.0 实测缺陷）
    for info in _SESS.values():
        if info.get("member_id") == s["member_id"]:
            info["must_change_pin"] = 0
    audit(s["name"], "修改口令", "本人账号", f"{s['sn']} 已自行修改口令",
          member_id=s["member_id"], token=token, authed=1)
    return True


class AuthError(Exception):
    def __init__(self, msg, code=400):
        super().__init__(msg)
        self.code = code


def check():
    """只查不改：给王丹在主机上先探一遍，确认表结构与预期一致再动手。"""
    import sqlite3 as _s
    print("=" * 62)
    print("SN 鉴权部署前自检（只读，不改任何东西）")
    print("=" * 62)
    print(f"数据库      {store.DB_PATH}")
    print(f"存在        {os.path.exists(store.DB_PATH)}")
    if not os.path.exists(store.DB_PATH):
        print("❌ 库文件不存在，先启动一次服务或跑 build_seed")
        return 1
    c = _s.connect(store.DB_PATH)
    tabs = {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    print(f"表数量      {len(tabs)}")
    ok = True
    if "team_members" in tabs:
        cols = [r[1] for r in c.execute("PRAGMA table_info(team_members)")]
        n = c.execute("SELECT COUNT(*) FROM team_members").fetchone()[0]
        print(f"team_members 已存在，{n} 行")
        print(f"  字段      {', '.join(cols)}")
        miss = [x for x in ("member_id", "name", "role", "group_key") if x not in cols]
        if miss:
            print(f"  ❌ 缺关键字段：{miss} —— 表结构对不上，先别跑 init")
            ok = False
        else:
            print("  ✅ 关键字段齐（member_id/name/role/group_key）")
        has = [x for x in ("login_sn", "pin_hash", "pin_set_at") if x in cols]
        print(f"  已加的鉴权列：{has or '（还没有，init 会补）'}")
    else:
        print("team_members 不存在 —— init 会新建，六人 SN 一并写入")
    for t in ("audit_log", "auth_lock"):
        print(f"{t:13s} {'已存在' if t in tabs else '不存在（init 会建）'}")
    # 已知业务表是否会被误伤
    for t in ("logs", "tasks", "materials", "knowledge"):
        n = c.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] if t in tabs else "表不存在"
        print(f"业务表 {t:11s} {n} 行")
    c.close()
    print("-" * 62)
    print("✅ 可以部署" if ok else "❌ 有阻塞项，先解决再部署")
    print("下一步：python app/auth.py --init    （真正建表 + 回填六人 SN）")
    return 0 if ok else 1


if __name__ == "__main__":
    arg = sys.argv[1] if len(sys.argv) > 1 else "--init"
    if arg == "--check":
        sys.exit(check())
    init(verbose=True)
    for m in members():
        print(f"  {m['login_sn']}  {m['name']:4s}  {m['member_id']}  {m['role']}")
