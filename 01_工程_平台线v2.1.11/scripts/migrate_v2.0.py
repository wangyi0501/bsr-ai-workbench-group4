#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
v2.0 迁移脚本（幂等，只加列不改列）
用途：把 v1.21 的 workbench.db 升级到 v2.0 结构
用法：
    python scripts/migrate_v2.0.py              # 迁移
    python scripts/migrate_v2.0.py --check      # 只检查，不写
    python scripts/migrate_v2.0.py --rollback   # 用备份回滚
铁律：
    1. 只 ALTER ADD COLUMN，不改列、不删列、不改 ID 含义
    2. 重复执行安全（先查 PRAGMA table_info）
    3. 迁移前自动备份到 data/backups/pre_v2.0_<时间戳>.db
"""
import os
import sqlite3
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB = os.path.join(ROOT, "data", "workbench.db")
BAK_DIR = os.path.join(ROOT, "data", "backups")

# (表, 列, 定义)
COLS = [
    ("team_members", "role_code", "TEXT DEFAULT 'member'"),
    ("team_members", "scope_projects", "TEXT DEFAULT ''"),
    ("team_members", "status", "TEXT DEFAULT 'active'"),
    ("team_members", "must_change_pin", "INTEGER DEFAULT 0"),
    ("team_members", "wechat_openid", "TEXT DEFAULT ''"),
    ("audit_log", "obj_table", "TEXT DEFAULT ''"),
    ("audit_log", "obj_pk", "TEXT DEFAULT ''"),
    ("audit_log", "old_json", "TEXT DEFAULT ''"),
    ("audit_log", "new_json", "TEXT DEFAULT ''"),
    ("audit_log", "legacy", "INTEGER DEFAULT 0"),
    ("knowledge", "project_id", "TEXT DEFAULT ''"),
    ("knowledge", "attribution", "TEXT DEFAULT ''"),
    ("knowledge", "cite_ref", "TEXT DEFAULT ''"),
    ("projects", "archived_at", "TEXT DEFAULT ''"),
    ("projects", "folder", "TEXT DEFAULT ''"),
    # v2.1.9 队员档案（对齐旧平台 .116「账号管理」字段口径，便于两边互导）
    ("members", "gender", "TEXT DEFAULT ''"),        # 性别
    ("members", "education", "TEXT DEFAULT ''"),     # 学历
    ("members", "unit", "TEXT DEFAULT ''"),          # 所属单位
    ("members", "phone", "TEXT DEFAULT ''"),         # 联系电话
    ("members", "post", "TEXT DEFAULT ''"),          # 搜救岗位
    ("members", "function_tag", "TEXT DEFAULT ''"),  # 职能
    ("members", "ability", "TEXT DEFAULT ''"),       # 能力（专业标签）
    ("members", "cert", "TEXT DEFAULT ''"),          # 证件 / 资质
    ("members", "joined_at", "TEXT DEFAULT ''"),     # 入队日期
    ("members", "status", "TEXT DEFAULT '在队'"),     # 在队 / 请假 / 离队
    ("members", "remark", "TEXT DEFAULT ''"),        # 备注
    ("members", "updated_at", "TEXT DEFAULT ''"),    # 档案更新时间
]

INDEXES = [
    "CREATE INDEX IF NOT EXISTS ix_audit_obj ON audit_log(obj_table, obj_pk)",
    "CREATE INDEX IF NOT EXISTS ix_kb_project ON knowledge(project_id)",
    "CREATE INDEX IF NOT EXISTS ix_member_role ON team_members(role_code, status)",
]

# FR-301/302 模块注册表：建表 + 种子（九大功能区）。种子只在表为空时写入，
# 之后 enabled 的启停状态由人改，迁移永不回改（幂等铁律 2 的延伸）。
MODULE_SEED = [
    ("dashboard", "工作总览", 1),
    ("tasks",     "任务中心", 2),
    ("projects",  "项目管理", 3),
    ("kb",        "知识库",   4),
    ("materials", "物资台账", 5),
    ("logs",      "工作日志", 6),
    ("report",    "AI 周报",  7),
    ("importer",  "数据导入", 8),
    ("files",     "文件区",   9),   # DEF-E05：v2.1.0 建 files 表时漏登注册表，导航被藏
    ("settings",  "设置与备份", 10),
    ("members",   "账号管理", 11),  # v2.1.9：队员名册 + 档案维护（对齐 .116 账号管理）
]


def ensure_modules(cur, check_only=False):
    """返回 (动作描述列表)。表不存在则建，为空则种九行。"""
    acts = []
    cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='modules'")
    if not cur.fetchone():
        acts.append("建表 modules")
        if not check_only:
            cur.execute("""CREATE TABLE IF NOT EXISTS modules(
                module_key TEXT PRIMARY KEY,
                name       TEXT NOT NULL,
                nav_no     INTEGER DEFAULT 99,
                enabled    INTEGER DEFAULT 1,
                remark     TEXT DEFAULT ''
            )""")
    n = cur.execute("SELECT COUNT(*) FROM modules").fetchone()[0]
    if n == 0:
        acts.append(f"种模块 {len(MODULE_SEED)} 项")
        if not check_only:
            cur.executemany(
                "INSERT INTO modules(module_key,name,nav_no,enabled) VALUES(?,?,?,1)",
                MODULE_SEED)
    else:
        # 已有库：补齐后加的模块（只插缺失键，绝不改已有的 enabled —— 幂等铁律 2 的延伸）
        have = {r[0] for r in cur.execute("SELECT module_key FROM modules").fetchall()}
        missing = [m for m in MODULE_SEED if m[0] not in have]
        if missing:
            acts.append("补登记模块 " + "、".join(m[0] for m in missing))
            if not check_only:
                cur.executemany(
                    "INSERT INTO modules(module_key,name,nav_no,enabled) VALUES(?,?,?,1)",
                    missing)
    if not check_only:
        cur.execute("CREATE INDEX IF NOT EXISTS ix_modules_nav ON modules(nav_no)")
    return acts


def ensure_files(cur, check_only=False):
    """FR-402/404 文件区元数据表。字节落盘 data/files/，这里只建表。"""
    cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='files'")
    if cur.fetchone():
        return []
    if not check_only:
        cur.execute("""CREATE TABLE IF NOT EXISTS files(
            file_id     TEXT PRIMARY KEY,
            name        TEXT NOT NULL,
            ext         TEXT DEFAULT '',
            size        INTEGER DEFAULT 0,
            mime        TEXT DEFAULT '',
            project_id  TEXT DEFAULT '',
            uploaded_by TEXT DEFAULT '',
            uploaded_at TEXT DEFAULT '',
            deleted_at  TEXT DEFAULT '',
            deleted_by  TEXT DEFAULT '',
            note        TEXT DEFAULT ''
        )""")
        cur.execute("CREATE INDEX IF NOT EXISTS ix_files_project ON files(project_id, deleted_at)")
    return ["建表 files"]


def ensure_messages(cur, check_only=False):
    """A19 消息通道：群发/公告（替代旧 .60 网关 /api/team/messages）。
    只建表；发消息走 upsert 通道留审计，读走专用接口。"""
    cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='messages'")
    if cur.fetchone():
        return []
    if not check_only:
        cur.execute("""CREATE TABLE IF NOT EXISTS messages(
            msg_id     TEXT PRIMARY KEY,
            kind       TEXT DEFAULT 'text',
            text       TEXT NOT NULL,
            from_sn    TEXT DEFAULT '',
            from_name  TEXT DEFAULT '',
            created_at TEXT DEFAULT '',
            note       TEXT DEFAULT ''
        )""")
        cur.execute("CREATE INDEX IF NOT EXISTS ix_messages_created ON messages(created_at DESC)")
    return ["建表 messages"]


def have(cur, table, col):
    return col in [r[1] for r in cur.execute(f"PRAGMA table_info({table})")]


def backup():
    os.makedirs(BAK_DIR, exist_ok=True)
    tag = time.strftime("%Y%m%d_%H%M%S")
    dst = os.path.join(BAK_DIR, f"pre_v2.0_{tag}.db")
    src = sqlite3.connect(DB)
    out = sqlite3.connect(dst)
    with out:
        src.backup(out)
    src.close()
    out.close()
    return dst


def migrate(check_only=False):
    con = sqlite3.connect(DB)
    cur = con.cursor()
    added, skipped = [], []
    for table, col, ddl in COLS:
        if have(cur, table, col):
            skipped.append(f"{table}.{col}")
            continue
        added.append(f"{table}.{col}")
        if not check_only:
            cur.execute(f"ALTER TABLE {table} ADD COLUMN {col} {ddl}")
    if not check_only:
        for sql in INDEXES:
            cur.execute(sql)
        # 存量行标记为 legacy（无前后值，不伪造）
        if have(cur, "audit_log", "legacy"):
            cur.execute("UPDATE audit_log SET legacy=1 WHERE legacy=0 AND old_json='' AND new_json=''")
        con.commit()

    mod_acts = ensure_modules(cur, check_only)
    file_acts = ensure_files(cur, check_only)
    msg_acts = ensure_messages(cur, check_only)
    if not check_only and (mod_acts or file_acts or msg_acts):
        con.commit()

    counts = {}
    for t in ("tasks", "projects", "knowledge", "logs", "materials", "audit_log", "team_members"):
        try:
            counts[t] = cur.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
        except sqlite3.Error:
            counts[t] = "N/A"
    con.close()

    print(f"新增列 {len(added)}：{', '.join(added) if added else '无（已是最新）'}")
    print(f"已存在 {len(skipped)}：{', '.join(skipped) if skipped else '无'}")
    if mod_acts:
        print("模块注册表：" + "；".join(mod_acts))
    if file_acts:
        print("文件区：" + "；".join(file_acts))
    if msg_acts:
        print("消息通道：" + "；".join(msg_acts))
    print("行数核对：" + "｜".join(f"{k}={v}" for k, v in counts.items()))
    return added


def rollback():
    baks = sorted(
        [f for f in os.listdir(BAK_DIR) if f.startswith("pre_v2.0_")],
        reverse=True) if os.path.isdir(BAK_DIR) else []
    if not baks:
        print("未找到 pre_v2.0 备份，无法回滚")
        return False
    src = os.path.join(BAK_DIR, baks[0])
    con = sqlite3.connect(src)
    out = sqlite3.connect(DB)
    with out:
        con.backup(out)
    con.close()
    out.close()
    print(f"已回滚：{DB} ← {src}")
    return True


if __name__ == "__main__":
    if not os.path.exists(DB):
        print(f"找不到库：{DB}")
        sys.exit(1)
    if "--rollback" in sys.argv:
        sys.exit(0 if rollback() else 1)
    if "--check" in sys.argv:
        migrate(check_only=True)
        sys.exit(0)
    path = backup()
    print(f"已备份：{path}")
    migrate()
