#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
黑桃组 · 救援机构 AI 工作台 · 数据层 store.py
契约版本：v1.0（2026-11-01 17:30 冻结）
维护：傅钰（A）｜复核：周易

本文件是全组【唯一】的数据入口。所有人只调用这 5 个函数：
    store.list(table, filters, sort, limit)
    store.get(table, pk)
    store.upsert(table, row, changed_by)
    store.remove(table, pk, changed_by)
    store.query(sql, params)          # 只读

改动规则：只加不改。表结构见 contract/schema_v1.0.sql
"""
import os, sqlite3, json
from datetime import datetime

BASE     = os.path.dirname(os.path.abspath(__file__))           # 01_工程/app
PROJ     = os.path.dirname(BASE)                                 # 01_工程
ROOT     = os.path.dirname(PROJ)                                 # 交付包根

# ---- 运行时数据目录：与王丹《使用说明》一致，全部落在 01_工程/data/ ----
# 换电脑时拷整个 01_工程 文件夹即可，数据库、资料、备份都在里面。
DATA_DIR   = os.path.join(PROJ, "data")
DB_PATH    = os.environ.get("WB_DB") or os.path.join(DATA_DIR, "workbench.db")
#  ↑ v1.1：允许 WB_DB 指向副本库（自测/演练用，避免碰主库）；不设则仍是 data/workbench.db
BACKUP_DIR = os.path.join(DATA_DIR, "backups")          # data/backups/BAK-日期-时间/
DRILL_DIR  = os.path.join(DATA_DIR, "restore_drill")    # data/restore_drill/<备份ID>/
DOC_DIR    = os.path.join(DATA_DIR, "资料")              # 资料附件

SCHEMA   = os.path.join(PROJ, "contract", "schema_v1.0.sql")

# ⚠️ 本模块导出的 list() 会遮蔽 Python 内置 list，内部一律用 _py_list
_py_list = list

# ----------------------------------------------------------------
# 表元信息：主键 + 可写字段白名单（不在白名单里的字段一律拒绝）
# 白名单同时起到 SQL 注入防护作用：表名、字段名都必须是这里登记过的
# ----------------------------------------------------------------
# v1.1 修复 DEF-P02：
#   list 返回的是 SELECT *（含 created_at），但 created_at 不在契约白名单里。
#   前端「读一行 → 改一个字段 → 整行写回」是标准操作，原实现先校验后剔除，
#   导致任何回写都被判「字段不在白名单」→ 400。主流程 U02 在 01_工程 上跑不通。
#   修法：只读列在校验之前就剥掉，白名单对真正未知的字段仍然起拦截作用。
READONLY_FIELDS = {"created_at"}

TABLES = {
    "projects": {
        "pk": ["project_id"],
        "fields": ["project_id","name","goal","start_date","due_date","status","is_demo"],
    },
    "tasks": {
        "pk": ["task_id"],
        "fields": ["task_id","project_id","title","owner","due_date","priority",
                   "status","updated_at","is_demo","batch_id"],
    },
    "logs": {
        "pk": ["log_id"],
        "fields": ["log_id","log_date","project_id","task_id","content",
                   "evidence_id","status","is_demo","in_weekly","batch_id"],
    },
    "resources": {
        "pk": ["resource_id"],
        "fields": ["resource_id","project_id","title","body","source","is_demo","batch_id"],
    },
    "materials": {
        "pk": ["material_id"],
        "fields": ["material_id","name","category","qty","unit","status","location",
                   "owner","check_date","updated_at","is_demo","batch_id"],
    },
    "material_history": {
        "pk": ["id"],
        "fields": ["material_id","field","old_value","new_value","batch_id","changed_by"],
    },
    "members": {
        "pk": ["member_id"],
        "fields": ["member_id","name_code","duty_role","training_intent","device_ready",
                   "is_demo","batch_id"],
    },
    "knowledge": {
        "pk": ["knowledge_id","version"],
        "fields": ["knowledge_id","version","title","category","version_status","update_date",
                   "file_name","source","doc_type","lang","pages","file_path","body",
                   "is_demo","batch_id"],
    },
    "import_batches": {
        "pk": ["batch_id"],
        "fields": ["batch_id","file_name","target_table","rows_total","rows_inserted",
                   "rows_updated","rows_skipped","rows_conflict","operator","note"],
    },
    "report_packs": {
        "pk": ["pack_id"],
        "fields": ["pack_id","date_from","date_to","source_items","instruction","model",
                   "status","created_by"],
    },
    "reports": {
        "pk": ["report_id"],
        "fields": ["report_id","pack_id","content","raw_output","imported_at","adopted",
                   "verified_by","note"],
    },
    "app_meta": {
        "pk": ["key"],
        "fields": ["key","value"],
    },
}

# 变更留痕需要监控的物资字段
TRACKED_MATERIAL_FIELDS = ["qty", "unit", "status", "location", "owner", "name", "category"]

# 恢复核对基准（契约文档第二节）
# 口径：只数「种子」行（is_demo=1）。工作成员自建的真实任务/日志/资料（is_demo=0）不计入基准，
# 否则种子随工作推进而增长，基准就成了会自己变的靶子（DEF-P05）。
BASE_COUNTS = {
    "种·项目":   ("projects",   "COUNT(*) WHERE is_demo=1", 2),
    "种·任务":   ("tasks",      "COUNT(*) WHERE is_demo=1", 8),
    "种·日志":   ("logs",       "COUNT(*) WHERE is_demo=1", 6),
    "种·资料":   ("resources",  "COUNT(*) WHERE is_demo=1", 4),
    "种·知识版本": ("knowledge", "COUNT(*) WHERE doc_type='队务知识'", 7),
    "种·物资":   ("materials",  "COUNT(*) WHERE is_demo=1", 10),
}


class StoreError(Exception):
    """数据层统一异常，server.py 会转成 HTTP 400"""


def _conn():
    if not os.path.exists(DB_PATH):
        raise StoreError(f"数据库不存在：{DB_PATH}，请先运行 scripts/build_seed.py")
    con = sqlite3.connect(DB_PATH, timeout=10)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    return con


def _check_table(table):
    if table not in TABLES:
        raise StoreError(f"未登记的表名：{table}")
    return TABLES[table]


def _check_fields(table, fields):
    meta = _check_table(table)
    for f in fields:
        if f not in meta["fields"]:
            raise StoreError(f"表 {table} 没有字段 {f}（契约 v1.0 白名单之外）")


# ================================================================
# 1. list 条件查询
# ================================================================
def list(table, filters=None, sort=None, limit=None):
    meta = _check_table(table)
    filters = filters or {}
    where, params = [], []
    for k, v in filters.items():
        _check_fields(table, [k])
        if v is None:
            where.append(f"{k} IS NULL")
        else:
            where.append(f"{k} = ?")
            params.append(v)
    sql = f"SELECT * FROM {table}"
    if where:
        sql += " WHERE " + " AND ".join(where)
    if sort:
        _check_fields(table, [sort])
        sql += f" ORDER BY {sort}"
    else:
        # 默认排序：表有 updated_at 按它倒序，否则按第一个主键
        if "updated_at" in meta["fields"]:
            sql += " ORDER BY updated_at DESC"
        else:
            sql += f" ORDER BY {meta['pk'][0]}"
    if limit:
        sql += f" LIMIT {int(limit)}"
    con = _conn()
    try:
        return [dict(r) for r in con.execute(sql, params).fetchall()]
    finally:
        con.close()


# ================================================================
# 2. get 按主键取单条
# ================================================================
def get(table, pk):
    _check_table(table)
    _check_fields(table, _py_list(pk.keys()))
    where = " AND ".join(f"{k} = ?" for k in pk)
    con = _conn()
    try:
        row = con.execute(f"SELECT * FROM {table} WHERE {where}", _py_list(pk.values())).fetchone()
        return dict(row) if row else None
    finally:
        con.close()


# ================================================================
# 3. upsert 写入（有则更新、无则插入）
#    自动为 materials 写 material_history
# ================================================================
def upsert(table, row, changed_by="system"):
    meta = _check_table(table)
    if not isinstance(row, dict) or not row:
        raise StoreError("upsert 需要一个非空字典")
    row = {k: v for k, v in row.items() if k not in READONLY_FIELDS}   # DEF-P02
    _check_fields(table, _py_list(row.keys()))

    pk = meta["pk"]
    if any(k not in row for k in pk):
        raise StoreError(f"upsert 缺少主键字段 {pk}")

    con = _conn()
    try:
        pk_where = " AND ".join(f"{k} = ?" for k in pk)
        pk_vals  = [row[k] for k in pk]
        old = con.execute(f"SELECT * FROM {table} WHERE {pk_where}", pk_vals).fetchone()

        # ---- 物资变更留痕 ----
        if table == "materials" and old:
            for f in TRACKED_MATERIAL_FIELDS:
                if f in row:
                    ov, nv = old[f], row[f]
                    if str(ov) != str(nv):
                        con.execute(
                            "INSERT INTO material_history(material_id,field,old_value,new_value,changed_by) "
                            "VALUES (?,?,?,?,?)",
                            (row["material_id"], f, None if ov is None else str(ov),
                             None if nv is None else str(nv), changed_by))

        cols = [k for k in row.keys() if k not in ("created_at",)]
        if old:
            sets = ", ".join(f"{c} = ?" for c in cols if c not in pk)
            if sets:
                con.execute(f"UPDATE {table} SET {sets} WHERE {pk_where}",
                            [row[c] for c in cols if c not in pk] + pk_vals)
            action = "update"
        else:
            con.execute(
                f"INSERT INTO {table} ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})",
                [row[c] for c in cols])
            action = "insert"
        con.commit()
        return {"action": action, "id": {k: row[k] for k in pk}}
    except sqlite3.IntegrityError as e:
        con.rollback()
        raise StoreError(f"约束校验失败：{e}")
    finally:
        con.close()


# ================================================================
# 4. remove 按主键删除
# ================================================================
def remove(table, pk, changed_by="system"):
    _check_table(table)
    _check_fields(table, _py_list(pk.keys()))
    where = " AND ".join(f"{k} = ?" for k in pk)
    con = _conn()
    try:
        cur = con.execute(f"DELETE FROM {table} WHERE {where}", _py_list(pk.values()))
        con.commit()
        return cur.rowcount > 0
    except sqlite3.IntegrityError as e:
        con.rollback()
        raise StoreError(f"存在关联引用，无法删除：{e}")
    finally:
        con.close()


# ================================================================
# 5. query 只读复杂查询
# ================================================================
def query(sql, params=()):
    s = sql.strip().lstrip("(").lower()
    if not s.startswith("select") and not s.startswith("with"):
        raise StoreError("query 只允许 SELECT / WITH 只读查询")
    for bad in ("insert ", "update ", "delete ", "drop ", "alter ", "attach ", "pragma "):
        if bad in s:
            raise StoreError(f"query 检测到写操作关键字：{bad.strip()}")
    con = _conn()
    try:
        return [dict(r) for r in con.execute(sql, params).fetchall()]
    finally:
        con.close()


# ================================================================
# 辅助：总览统计 / 恢复核对 / 元数据
# ================================================================
def overview():
    """工作总览用：一次拿到九区需要的全部统计数字"""
    con = _conn()
    try:
        q = lambda s: con.execute(s).fetchone()[0]
        return {
            "projects": q("SELECT COUNT(*) FROM projects"),
            "tasks": q("SELECT COUNT(*) FROM tasks"),
            "tasks_by_status": {r["status"]: r["c"] for r in con.execute(
                "SELECT status, COUNT(*) c FROM tasks GROUP BY status")},
            "tasks_by_priority": {r["priority"]: r["c"] for r in con.execute(
                "SELECT priority, COUNT(*) c FROM tasks WHERE priority IS NOT NULL GROUP BY priority")},
            "logs": q("SELECT COUNT(*) FROM logs"),
            "resources": q("SELECT COUNT(*) FROM resources"),
            "kb_versions": q("SELECT COUNT(*) FROM knowledge WHERE doc_type='队务知识'"),
            "kb_ids": q("SELECT COUNT(DISTINCT knowledge_id) FROM knowledge WHERE doc_type='队务知识'"),
            "materials": q("SELECT COUNT(*) FROM materials"),
            "materials_pending": q("SELECT COUNT(*) FROM materials WHERE status='待检'"),
            "members": q("SELECT COUNT(*) FROM members"),
        }
    finally:
        con.close()


# ================================================================
# 知识检索（KB-T01~T06 验收用）
#   · 命中范围：标题 + 正文；返回片段与命中位置，不返回整篇
#   · history=0：只回「当前有效」，这是默认口径（10 条视图）
#   · history=1：命中后把同 knowledge_id 的全部版本一起展开（含历史），
#                这是「含历史 11 条」口径，也是 KB-T06 期望「命中 2 条」的由来
#   · 搜不到就返空列表，绝不返回无关行
# ================================================================
def search_knowledge(q, history=0, category=None, doc_type=None, limit=50):
    q = (q or "").strip()
    if not q:
        return []
    con = _conn()
    try:
        sql = "SELECT * FROM knowledge"
        params, where = [], []
        if category:
            where.append("category = ?")
            params.append(category)
        if doc_type:
            where.append("doc_type = ?")
            params.append(doc_type)
        if where:
            sql += " WHERE " + " AND ".join(where)
        rows = [dict(r) for r in con.execute(sql, params).fetchall()]
    finally:
        con.close()

    ql = q.lower()

    def locate(row):
        """返回 (命中位置, 片段)；不命中返回 (None, '')"""
        for field, label in (("title", "标题"), ("body", "正文")):
            txt = row.get(field) or ""
            if not txt:
                continue
            low = txt.lower()
            i = low.find(ql)
            if i >= 0:
                a = max(0, i - 36)
                b = min(len(txt), i + len(q) + 64)
                frag = txt[a:b].replace("\n", " ").strip()
                return label, ("…" if a else "") + frag + ("…" if b < len(txt) else "")
        return None, ""

    hits = {}
    for r in rows:
        if not history and (r.get("version_status") or "") != "当前有效":
            continue
        label, frag = locate(r)
        if label:
            hits.setdefault(r["knowledge_id"], []).append((r, label, frag))

    out = []
    for kid, matched in hits.items():
        shown = {id(m[0]) for m in matched}
        for r, label, frag in matched:
            item = dict(r)
            item.pop("body", None)          # 不把整篇正文吐给前端
            item["snippet"] = frag
            item["hit_in"] = label
            item["matched"] = True
            item["matched_version"] = r["version"]
            out.append(item)
        if history:
            # 展开同 ID 其他版本，保证版本链可见（KB-T06）
            for r in rows:
                if r["knowledge_id"] != kid or id(r) in shown:
                    continue
                item = dict(r)
                item.pop("body", None)
                body = (r.get("body") or "").replace("\n", " ").strip()
                item["snippet"] = (body[:100] + "…") if len(body) > 100 else body
                item["hit_in"] = "同ID其他版本"
                item["matched"] = False
                item["matched_version"] = matched[0][0]["version"]
                out.append(item)

    order = {"正文": 0, "标题": 1, "同ID其他版本": 2}
    out.sort(key=lambda x: (0 if x["matched"] else 1, order.get(x["hit_in"], 9),
                            x["knowledge_id"], x["version"]))
    return out[:limit]


def verify_restore(db_path=None):
    """U06 隔离恢复后的核对：6 项行数基准 + 2 项抽查值。可传入副本库路径。"""
    con = sqlite3.connect(db_path or DB_PATH, timeout=10)
    con.row_factory = sqlite3.Row
    try:
        out = []
        for label, (table, expr, expect) in BASE_COUNTS.items():
            sql = f"SELECT {expr} FROM {table}" if " WHERE " not in expr \
                  else f"SELECT COUNT(*) FROM {table} {expr.split('COUNT(*)')[1]}"
            got = con.execute(sql).fetchone()[0]
            out.append({"项": label, "实际": got, "基准": expect, "通过": got == expect})
        m03 = con.execute("SELECT qty,unit FROM materials WHERE material_id='M03'").fetchone()
        k02 = con.execute("SELECT status,due_date FROM tasks WHERE task_id='K02'").fetchone()
        out.append({"项": "抽查 M03", "实际": f"{m03['qty']} {m03['unit']}" if m03 else "缺失",
                    "基准": "6 台", "通过": bool(m03 and m03["qty"] == 6)})
        out.append({"项": "抽查 K02", "实际": f"{k02['status']}/{k02['due_date']}" if k02 else "缺失",
                    "基准": "进行中/2026-10-30",
                    "通过": bool(k02 and k02["status"] == "进行中" and k02["due_date"] == "2026-10-30")})
        return out
    finally:
        con.close()


def meta_get(key, default=None):
    r = get("app_meta", {"key": key})
    return r["value"] if r else default


def meta_set(key, value):
    return upsert("app_meta", {"key": key, "value": str(value)}, "system")


# ================================================================
# 备份 / 恢复演练 / 清理样例（对应 U06、U11、W23）
# 目录格式与王丹《使用说明》第六条一致：
#   data/backups/BAK-YYYYMMDD-HHMM/  ├─ workbench.db
#                                    ├─ 资料/
#                                    └─ manifest.json
# 规则：备份是"数据库 + 资料文件"两份一起走；恢复演练只复制到
#      data/restore_drill/<备份ID>/，绝不覆盖正在使用的库。
# ================================================================
import shutil


def _now_tag():
    return datetime.now().strftime("%Y%m%d-%H%M")


def table_counts(db_path=None):
    """逐表行数。前端「备份」「核对」两处都用它，口径必须同一份。"""
    con = sqlite3.connect(db_path or DB_PATH, timeout=10)
    try:
        return {t: con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in TABLES}
    finally:
        con.close()


def _doc_files():
    if not os.path.isdir(DOC_DIR):
        return []
    return sorted(f for f in os.listdir(DOC_DIR)
                  if os.path.isfile(os.path.join(DOC_DIR, f)))


def backup_now(operator="system", note="", version="v0.9", group="黑桃"):
    """生成一份目录式备份，返回 manifest。备份是真实文件，能拷、能进 zip、能被评委打开。"""
    if not os.path.exists(DB_PATH):
        raise StoreError("数据库不存在，无法备份")
    os.makedirs(BACKUP_DIR, exist_ok=True)

    bid = f"BAK-{_now_tag()}"
    n = 2
    while os.path.exists(os.path.join(BACKUP_DIR, bid)):
        bid = f"BAK-{_now_tag()}-{n}"
        n += 1
    target = os.path.join(BACKUP_DIR, bid)
    os.makedirs(target)

    # 1) 用 sqlite 在线备份 API：不会漏掉还留在 WAL 里的事务（直接拷 .db 会漏）
    src = sqlite3.connect(DB_PATH, timeout=10)
    dst = sqlite3.connect(os.path.join(target, "workbench.db"))
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()

    # 2) 资料附件一起备份（任务书要求"数据库与资料备份"，只备库不算）
    docs = _doc_files()
    doc_target = os.path.join(target, "资料")
    os.makedirs(doc_target, exist_ok=True)
    for f in docs:
        shutil.copy2(os.path.join(DOC_DIR, f), os.path.join(doc_target, f))

    # 3) manifest：行数、文件清单、版本，恢复时拿它对账
    manifest = {
        "backup_id": bid,
        "group": group,
        "version": version,
        "schema_version": meta_get("schema_version", "1.0"),
        "created_at": datetime.now().strftime("%Y-%m-%dT%H:%M:%S+08:00"),
        "operator": operator,
        "note": note,
        "db_file": "workbench.db",
        "db_bytes": os.path.getsize(os.path.join(target, "workbench.db")),
        "row_counts": table_counts(),
        "doc_dir": "资料",
        "doc_files": docs,
        "doc_count": len(docs),
    }
    with open(os.path.join(target, "manifest.json"), "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)
    return manifest


def list_backups():
    """列出全部备份（读 manifest，不猜目录名）"""
    if not os.path.isdir(BACKUP_DIR):
        return []
    out = []
    for name in sorted(os.listdir(BACKUP_DIR), reverse=True):
        d = os.path.join(BACKUP_DIR, name)
        mf = os.path.join(d, "manifest.json")
        if not os.path.isdir(d):
            continue
        if os.path.exists(mf):
            try:
                with open(mf, encoding="utf-8") as f:
                    out.append(json.load(f))
                continue
            except Exception:
                pass
        out.append({"backup_id": name, "created_at": None,
                    "note": "manifest 缺失或损坏", "row_counts": {}, "doc_count": 0})
    return out


def restore_drill(backup_id, operator="system"):
    """
    隔离恢复演练：把备份复制到 data/restore_drill/<备份ID>/，在副本上核对行数。
    主库不动 —— 这是"隔离"二字的物理含义，也是 U06 唯一不能作假的证据。
    """
    src_dir = os.path.join(BACKUP_DIR, backup_id)
    if not os.path.isdir(src_dir):
        raise StoreError(f"备份不存在：{backup_id}")
    mf = os.path.join(src_dir, "manifest.json")
    manifest = {}
    if os.path.exists(mf):
        with open(mf, encoding="utf-8") as f:
            manifest = json.load(f)

    os.makedirs(DRILL_DIR, exist_ok=True)
    dst_dir = os.path.join(DRILL_DIR, backup_id)
    if os.path.exists(dst_dir):
        shutil.rmtree(dst_dir)
    shutil.copytree(src_dir, dst_dir)

    dst_db = os.path.join(dst_dir, "workbench.db")
    if not os.path.exists(dst_db):
        raise StoreError(f"备份里没有 workbench.db：{backup_id}")

    got = table_counts(dst_db)
    want = manifest.get("row_counts") or {}
    rows = []
    for t in TABLES:
        g, w = got.get(t), want.get(t)
        rows.append({"表": t, "副本行数": g, "备份记录": w if w is not None else "—",
                     "通过": (w is None or g == w)})

    drill_doc = os.path.join(dst_dir, "资料")
    doc_got = len([f for f in os.listdir(drill_doc)
                   if os.path.isfile(os.path.join(drill_doc, f))]) if os.path.isdir(drill_doc) else 0

    return {
        "backup_id": backup_id,
        "drill_dir": dst_dir,
        "main_db_untouched": DB_PATH,
        "row_checks": rows,
        "doc_count": doc_got,
        "doc_expect": manifest.get("doc_count"),
        "verify": verify_restore(dst_db),
        "operator": operator,
        "drilled_at": datetime.now().strftime("%Y-%m-%dT%H:%M:%S+08:00"),
    }


# 带 is_demo 标记、可被"清理样例"处理的数据表。
# 顺序有讲究：先删子表（logs 引用 tasks 和 projects），最后删父表 projects。
DEMO_TABLES = ["logs", "tasks", "resources", "knowledge", "members", "materials"]


def clean_demo(confirm="", operator="system"):
    """
    U11 / W23：只删 is_demo=1 的记录，保留用户后建的验收记录。
    - 必须 confirm == 'CLEAN-DEMO' 才执行，防止误点
    - 父表 projects 只删「没有被任何非样例记录引用」的那几条；被引用的保留并如实上报
    - 执行后写 sample_cleared=1，重启不再灌样例
    """
    if confirm != "CLEAN-DEMO":
        raise StoreError("清理样例需二次确认：confirm 必须为 CLEAN-DEMO")

    con = _conn()
    try:
        con.execute("PRAGMA foreign_keys = OFF")     # 同一批里父子一起删，先关约束
        deleted, kept = {}, {}
        for t in DEMO_TABLES:
            before = con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
            cur = con.execute(f"DELETE FROM {t} WHERE is_demo=1")
            deleted[t] = cur.rowcount
            kept[t] = before - cur.rowcount

        # projects：被用户新建记录引用的样例项目必须留下，否则会造出孤儿数据
        before = con.execute("SELECT COUNT(*) FROM projects").fetchone()[0]
        keep_ids = [r[0] for r in con.execute("""
            SELECT DISTINCT project_id FROM tasks     WHERE project_id IS NOT NULL AND is_demo=0
            UNION SELECT DISTINCT project_id FROM logs      WHERE project_id IS NOT NULL AND is_demo=0
            UNION SELECT DISTINCT project_id FROM resources WHERE project_id IS NOT NULL AND is_demo=0
        """).fetchall()]
        if keep_ids:
            ph = ",".join("?" * len(keep_ids))
            cur = con.execute(
                f"DELETE FROM projects WHERE is_demo=1 AND project_id NOT IN ({ph})", keep_ids)
        else:
            cur = con.execute("DELETE FROM projects WHERE is_demo=1")
        deleted["projects"] = cur.rowcount
        kept["projects"] = before - cur.rowcount

        con.execute("PRAGMA foreign_keys = ON")
        con.execute("INSERT OR REPLACE INTO app_meta(key,value) VALUES('sample_cleared','1')")
        con.execute("INSERT OR REPLACE INTO app_meta(key,value) VALUES('sample_cleared_at',?)",
                    (datetime.now().strftime("%Y-%m-%dT%H:%M:%S+08:00"),))
        con.execute("INSERT OR REPLACE INTO app_meta(key,value) VALUES('sample_cleared_by',?)",
                    (operator,))
        con.commit()
        return {"deleted": deleted, "kept": kept, "operator": operator,
                "protected_projects": keep_ids}
    except Exception as e:
        con.rollback()
        raise StoreError(f"清理失败已回滚：{e}")
    finally:
        con.close()



if __name__ == "__main__":
    print("store.py 自检")
    print("数据库：", DB_PATH, "存在" if os.path.exists(DB_PATH) else "缺失")
    if os.path.exists(DB_PATH):
        import pprint
        pprint.pprint(overview())
        print("\n恢复核对：")
        for r in verify_restore():
            print(f"  {'OK ' if r['通过'] else 'FAIL'}  {r['项']:<10} {r['实际']}  (基准 {r['基准']})")
