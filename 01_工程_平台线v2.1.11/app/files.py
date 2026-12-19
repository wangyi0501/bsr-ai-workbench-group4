#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
文件区（FR-402/404）· v2.0 新增
职责：项目文件的上传 / 下载 / 回收站（软删除→恢复→彻底删除）与配额白名单。
设计口径：
    1. 元数据进库（files 表，走 store.upsert 通道 → 审计留痕），字节落盘 data/files/
    2. 删除是「软删除」：deleted_at 置时间即进回收站，数据与文件都不动（不删数据铁律）
    3. 彻底删除（purge）才删盘上文件 + 删行，且要求先在回收站里
    4. 白名单扩展名 + 单文件 20MB + 全库 200MB，超限直接拒
    5. 归档项目的文件只读：files 已加入 store.ARCHIVE_GUARDED
"""
import base64
import binascii
import os
import re
import sqlite3
from datetime import datetime

import store

TZ = "+08:00"


def now():
    """与 auth.now() 同款格式；不直接 import auth，避免引入登录态依赖。"""
    return datetime.now().strftime("%Y-%m-%dT%H:%M:%S") + TZ

FILE_DIR = os.path.join(store.DATA_DIR, "files")

# 白名单：办公 + 图片 + 压缩 + 文本。可按需增删，但必须显式登记
ALLOWED_EXTS = {
    "doc", "docx", "xls", "xlsx", "ppt", "pptx", "pdf",
    "png", "jpg", "jpeg", "gif", "webp",
    "zip", "rar", "7z", "gz", "tar",
    "txt", "csv", "md", "json",
}
MAX_FILE = 20 * 1024 * 1024        # 单文件 20MB
MAX_TOTAL = 200 * 1024 * 1024      # 全库 200MB

_MIME = {
    "pdf": "application/pdf", "png": "image/png", "jpg": "image/jpeg",
    "jpeg": "image/jpeg", "gif": "image/gif", "webp": "image/webp",
    "txt": "text/plain", "csv": "text/csv", "md": "text/markdown",
    "json": "application/json", "zip": "application/zip",
}


class FileError(Exception):
    """文件区业务异常，server 层转 400。"""


def _conn():
    con = sqlite3.connect(store.DB_PATH, timeout=10)
    con.row_factory = sqlite3.Row
    return con


def ensure_dir():
    os.makedirs(FILE_DIR, exist_ok=True)


def stats(con=None):
    own = con is None
    con = con or _conn()
    try:
        row = con.execute(
            "SELECT COUNT(*) n, COALESCE(SUM(size),0) b FROM files WHERE COALESCE(deleted_at,'')=''"
        ).fetchone()
        return {"file_count": row["n"], "used_bytes": row["b"],
                "max_file": MAX_FILE, "max_total": MAX_TOTAL,
                "allowed_exts": sorted(ALLOWED_EXTS)}
    finally:
        if own:
            con.close()


def _check_quota(con, name, raw):
    ext = os.path.splitext(name)[1].lstrip(".").lower()
    if not ext:
        raise FileError(f"文件「{name}」没有扩展名，白名单无法判定；请改成带扩展名的文件名")
    if ext not in ALLOWED_EXTS:
        raise FileError(f"扩展名 .{ext} 不在白名单内（允许：{'、'.join(sorted(ALLOWED_EXTS))}）")
    if len(raw) > MAX_FILE:
        raise FileError(f"文件 {len(raw) / 1048576:.1f}MB 超过单文件上限 20MB")
    used = con.execute(
        "SELECT COALESCE(SUM(size),0) FROM files WHERE COALESCE(deleted_at,'')=''"
    ).fetchone()[0]
    if used + len(raw) > MAX_TOTAL:
        raise FileError(f"全库配额不足：已用 {used / 1048576:.1f}MB / 上限 200MB，"
                        f"本文件还需 {len(raw) / 1048576:.1f}MB；请清理回收站或联系管理员")
    return ext


def _next_id(con):
    # DEF-016：改用 MAX+1 取号。原 COUNT(*)+1 在 purge 后会回落（删 F002 再传仍得 F003），
    # 覆盖已有行造成记录丢失；MAX 取历史最大号，删除不影响递增。
    n = con.execute(
        "SELECT COALESCE(MAX(CAST(SUBSTR(file_id, 2) AS INTEGER)), 0) FROM files"
    ).fetchone()[0]
    return f"F{n + 1:03d}"


def _admin_sns():
    """管理员白名单（DEF-019/020 共用）：环境变量 WB_ADMIN_SN，逗号分隔，如 HT-A-01,M4。"""
    return {s.strip() for s in os.environ.get("WB_ADMIN_SN", "").split(",") if s.strip()}


def _require_owner(row, by, action):
    """DEF-019：文件操作归属校验——只能操作本人上传的文件，管理员白名单豁免。
    row 需含 uploaded_by 列。"""
    if by == row["uploaded_by"] or by in _admin_sns():
        return
    raise FileError(f"文件由 {row['uploaded_by']} 上传，{action} 仅限本人或管理员")


def upload(name, data_b64, project_id="", uploaded_by="system", note=""):
    """上传：base64 → 落盘 + 入库（走 store.upsert，审计留痕）。返回新行。"""
    name = (name or "").strip()
    if not name:
        raise FileError("文件名不能为空")
    if "/" in name or "\\" in name or ".." in name:
        raise FileError("文件名不能包含路径分隔符")
    try:
        raw = base64.b64decode(data_b64 or "", validate=True)
    except (binascii.Error, ValueError):
        raise FileError("文件内容不是合法的 base64")
    if not raw:
        raise FileError("文件内容为空")

    con = _conn()
    try:
        if project_id:
            p = con.execute("SELECT project_id FROM projects WHERE project_id=?",
                            (project_id,)).fetchone()
            if not p:
                raise FileError(f"项目 {project_id} 不存在")
            archived = con.execute(
                "SELECT 1 FROM projects WHERE project_id=? AND COALESCE(archived_at,'')<>''",
                (project_id,)).fetchone()
            if archived:
                raise FileError(f"项目 {project_id} 已归档，其下文件只读")
        ext = _check_quota(con, name, raw)
    finally:
        con.close()

    # DEF-016：取号与落库分离是原缺陷第二层根因（con.close() 后才 upsert，并发同读一个 COUNT）。
    # MAX+1 已消除串行撞号；并发残余竞态用「落库撞唯一键→重新取号」兜底，最多重试 5 次。
    r = None
    for _attempt in range(5):
        con = _conn()
        try:
            fid = _next_id(con)
        finally:
            con.close()
        row = {"file_id": fid, "name": name, "ext": ext, "size": len(raw),
               "mime": _MIME.get(ext, "application/octet-stream"),
               "project_id": project_id or "", "uploaded_by": uploaded_by,
               "uploaded_at": now(), "deleted_at": "", "deleted_by": "",
               "note": note or ""}
        try:
            r = store.upsert("files", row, changed_by=uploaded_by)
            break
        except sqlite3.IntegrityError:
            continue
    if r is None:
        raise FileError("文件编号分配冲突（并发上传过高），请稍后重试")

    ensure_dir()
    path = os.path.join(FILE_DIR, f"{fid}_{name}")
    with open(path, "wb") as f:
        f.write(raw)
    return dict(row, action=r.get("action"))


def disk_path(file_id):
    """按 file_id 找盘上文件（回收站里的也能下，便于找回）。"""
    con = _conn()
    try:
        row = con.execute("SELECT * FROM files WHERE file_id=?", (file_id,)).fetchone()
    finally:
        con.close()
    if not row:
        raise FileError(f"文件 {file_id} 不存在")
    path = os.path.join(FILE_DIR, f"{file_id}_{row['name']}")
    if not os.path.isfile(path):
        raise FileError(f"文件 {file_id} 的字节已不在盘上（可能被彻底删除），元数据仍在库")
    return path, dict(row)


def soft_delete(file_id, by="system"):
    """进回收站：只盖时间戳，数据与文件都不动。"""
    con = _conn()
    try:
        row = con.execute("SELECT deleted_at,uploaded_by FROM files WHERE file_id=?", (file_id,)).fetchone()
        if not row:
            raise FileError(f"文件 {file_id} 不存在")
        if row["deleted_at"]:
            raise FileError(f"文件 {file_id} 已在回收站，无需重复删除")
        _require_owner(row, by, "删除")
    finally:
        con.close()
    return store.upsert("files", {"file_id": file_id, "deleted_at": now(),
                                  "deleted_by": by}, changed_by=by)


def restore(file_id, by="system"):
    con = _conn()
    try:
        row = con.execute("SELECT deleted_at,uploaded_by FROM files WHERE file_id=?", (file_id,)).fetchone()
        if not row:
            raise FileError(f"文件 {file_id} 不存在")
        if not row["deleted_at"]:
            raise FileError(f"文件 {file_id} 不在回收站，无需恢复")
        _require_owner(row, by, "恢复")
    finally:
        con.close()
    return store.upsert("files", {"file_id": file_id, "deleted_at": "",
                                  "deleted_by": ""}, changed_by=by)


def purge(file_id, by="system"):
    """彻底删除：必须先在回收站。删盘上文件 + 删库行（store.remove 走审计）。"""
    con = _conn()
    try:
        row = con.execute("SELECT name,deleted_at,uploaded_by FROM files WHERE file_id=?", (file_id,)).fetchone()
        if not row:
            raise FileError(f"文件 {file_id} 不存在")
        if not row["deleted_at"]:
            raise FileError(f"文件 {file_id} 还没进回收站，不能直接彻底删除；先删除再彻底删除")
        _require_owner(row, by, "彻底删除")
        name = row["name"]
    finally:
        con.close()
    path = os.path.join(FILE_DIR, f"{file_id}_{name}")
    if os.path.isfile(path):
        os.remove(path)
    return store.remove("files", {"file_id": file_id}, changed_by=by)


def lists():
    """active + trash 两张列表一次取回（前端文件区一次渲染）。"""
    con = _conn()
    try:
        rows = [dict(r) for r in con.execute(
            "SELECT * FROM files ORDER BY file_id").fetchall()]
    finally:
        con.close()
    active = [r for r in rows if not r["deleted_at"]]
    trash = [r for r in rows if r["deleted_at"]]
    return active, trash
