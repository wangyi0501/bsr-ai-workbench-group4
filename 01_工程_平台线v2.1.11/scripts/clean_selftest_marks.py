#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
清理共用库中的「自测痕迹」——交给主机执行

背景：服务端没有删除接口（DELETE /packs、/reports、/import 全 404），
     这些东西只能在主机上动库。本脚本只删明确的测试痕迹，保留真实交付。

用法（在主机工程目录下执行）：
    python scripts/clean_selftest_marks.py                # 只扫描，不删（默认）
    python scripts/clean_selftest_marks.py --apply        # 备份后真删

安全设计：
    1. 默认干跑，只打印将删除什么
    2. --apply 时先在 data/backups/ 下做一份 SQL-dump 级快照，打印还原命令
    3. 只按「白名单 ID」删，不按模糊条件删——避免误删真实交付
    4. 每删一类都回报删除条数，删完自动复扫，残留会再报
    5. 不删任何 tasks/materials/knowledge/logs 记录（那是演示数据，归 W22 管）

保留清单（绝不删）：
    packs   : PKG-20261101-005  【E·王文娇】队务周报材料包 P02
    reports : RPT-FB3FDD4F       真实周报，状态「待复核」

作者：傅钰（A / 统筹与集成）　2026-11-01 17:36
"""
import argparse
import json
import os
import shutil
import sqlite3
import sys
from datetime import datetime

# ---- 精确白名单：只删这些 ----
DROP_PACKS = [
    "PKG-20261101-001",   # 周易自测包
    "PKG-20261101-002",   # 【自测】选材包
    "PKG-20261101-003",   # 【自测】选材包
    "PKG-20261101-004",   # 【自测】选材包
]
DROP_REPORTS = [
    "RPT-8735D16A",       # 测试：包外引用
    "RPT-7400EC8E",       # 【自测】正文
    "RPT-933FE39B",       # 【自测】正文
    "RPT-FCF1FCF4",       # 【自测】正文
    "RPT-F48B31A6",       # 自测正文
]
DROP_IMPORT_FILENAME = "自测_去重与脏数据夹具.csv"

KEEP_NOTE = {
    "packs": ["PKG-20261101-005"],
    "reports": ["RPT-FB3FDD4F"],
}


def find_db() -> str:
    here = os.path.dirname(os.path.abspath(__file__))
    cand = os.path.join(os.path.dirname(here), "data", "workbench.db")
    if os.path.exists(cand):
        return cand
    for root in (".", "..", "../.."):
        p = os.path.join(root, "data", "workbench.db")
        if os.path.exists(p):
            return os.path.abspath(p)
    sys.exit("找不到 data/workbench.db，请在工程根目录下执行")


def table_cols(conn, table: str) -> list:
    return [r[1] for r in conn.execute(f"PRAGMA table_info({table})")]


def pick(cands, have):
    """在 have 里挑第一个存在的候选列名，都没有返回 None。"""
    for c in cands:
        if c in have:
            return c
    return None


def scan(conn) -> dict:
    """返回各类待删条数与明细；不改数据。列名自适应（两份库 schema 不同）。"""
    out = {}

    # ---- packs ----
    pc = table_cols(conn, "report_packs")
    name_col = pick(["title", "pack_title", "name", "instruction", "note"], pc)
    sel = "pack_id" + (f", {name_col}" if name_col else "")
    q = f"select {sel} from report_packs where pack_id in ({','.join('?' * len(DROP_PACKS))})"
    out["packs"] = [
        {"id": r[0], "title": (r[1] if name_col else "(无标题列)")}
        for r in conn.execute(q, DROP_PACKS)
    ]

    # ---- reports ----
    rc = table_cols(conn, "reports")
    status_col = pick(["status", "state"], rc)
    body_col = pick(["body", "content", "text"], rc)
    fields = ["report_id"]
    if status_col:
        fields.append(status_col)
    if body_col:
        fields.append(f"substr(coalesce({body_col},''),1,24)")
    q = f"select {','.join(fields)} from reports where report_id in ({','.join('?' * len(DROP_REPORTS))})"
    out["reports"] = []
    for r in conn.execute(q, DROP_REPORTS):
        d = {"id": r[0]}
        idx = 1
        if status_col:
            d["status"] = r[idx]
            idx += 1
        if body_col:
            d["body"] = r[idx]
        out["reports"].append(d)

    # ---- imports ----
    ic = table_cols(conn, "import_batches")
    id_col = pick(["id", "batch_id"], ic)
    fn_col = pick(["filename", "file_name"], ic)
    at_col = pick(["at", "imported_at", "created_at"], ic)
    out["imports"] = []
    if fn_col and id_col:
        fields = [id_col]
        if at_col:
            fields.append(at_col)
        q = f"select {','.join(fields)} from import_batches where {fn_col} = ?"
        for r in conn.execute(q, (DROP_IMPORT_FILENAME,)):
            d = {"id": r[0]}
            if at_col:
                d["at"] = r[1]
            out["imports"].append(d)

    # ---- 保留项核对（只读）----
    out["_keep_check"] = {}
    v = KEEP_NOTE["packs"]
    out["_keep_check"]["packs"] = [
        r[0]
        for r in conn.execute(
            f"select pack_id from report_packs where pack_id in ({','.join('?' * len(v))})", v
        )
    ]
    v = KEEP_NOTE["reports"]
    out["_keep_check"]["reports"] = [
        r[0]
        for r in conn.execute(
            f"select report_id from reports where report_id in ({','.join('?' * len(v))})", v
        )
    ]
    return out


def snapshot(db: str) -> str:
    """删前整库备份到 data/backups/，返回备份文件路径。"""
    bdir = os.path.join(os.path.dirname(db), "backups")
    os.makedirs(bdir, exist_ok=True)
    tag = datetime.now().strftime("%Y%m%d-%H%M%S")
    dst = os.path.join(bdir, f"PRE-CLEANMARKS-{tag}.db")
    src = sqlite3.connect(db)
    out = sqlite3.connect(dst)
    with out:
        src.backup(out)
    src.close()
    out.close()
    return dst


def main():
    ap = argparse.ArgumentParser(description="清理共用库中的自测痕迹（默认干跑）")
    ap.add_argument("--apply", action="store_true", help="真正执行删除（会先备份）")
    ap.add_argument("--yes", action="store_true", help="跳过交互确认")
    ap.add_argument("--db", help="指定库文件路径（默认自动找 data/workbench.db）")
    a = ap.parse_args()

    db = a.db or find_db()
    print(f"目标库：{db}")
    print(f"大小  ：{os.path.getsize(db):,} B")
    print()

    conn = sqlite3.connect(db)
    conn.row_factory = sqlite3.Row
    plan = scan(conn)

    total = sum(len(plan[k]) for k in ("packs", "reports", "imports"))
    print("=" * 66)
    print(f"待删除：packs {len(plan['packs'])} · reports {len(plan['reports'])} · imports {len(plan['imports'])}　合计 {total} 条")
    print("=" * 66)
    for p in plan["packs"]:
        print(f"  [包]   {p['id']}  {p['title']}")
    for r in plan["reports"]:
        print(f"  [报告] {r['id']}  {r.get('status', '')}  {r.get('body', '')}")
    for i in plan["imports"]:
        print(f"  [批次] id={i['id']}  {i.get('at', '')}")
    print()
    print("保留项核对：", json.dumps(plan["_keep_check"], ensure_ascii=False))
    print()

    if total == 0:
        print("没有待删记录，库已经是干净的。")
        return

    if not a.apply:
        print("—— 干跑模式，未做任何修改 ——")
        print("确认无误后加 --apply 执行：python scripts/clean_selftest_marks.py --apply")
        return

    if not a.yes:
        ans = input(f"将删除 {total} 条，先备份再删。输入 DELETE 确认：").strip()
        if ans != "DELETE":
            print("已取消，未做任何修改。")
            return

    bak = snapshot(db)
    print(f"已备份：{bak}")
    print(f"回滚命令：cp \"{bak}\" \"{db}\"  然后重启服务")
    print()

    removed = {}
    ic = table_cols(conn, "import_batches")
    fn_col = pick(["filename", "file_name"], ic)
    try:
        with conn:
            cur = conn.execute(
                f"delete from report_packs where pack_id in ({','.join('?' * len(DROP_PACKS))})",
                DROP_PACKS,
            )
            removed["packs"] = cur.rowcount
            cur = conn.execute(
                f"delete from reports where report_id in ({','.join('?' * len(DROP_REPORTS))})",
                DROP_REPORTS,
            )
            removed["reports"] = cur.rowcount
            if fn_col:
                cur = conn.execute(
                    f"delete from import_batches where {fn_col} = ?", (DROP_IMPORT_FILENAME,)
                )
                removed["imports"] = cur.rowcount
            else:
                removed["imports"] = 0
    except sqlite3.Error as e:
        print(f"删除失败：{e}")
        print(f"库未被部分修改（事务已回滚）。如仍异常，用备份还原：cp \"{bak}\" \"{db}\"")
        raise SystemExit(1)

    print("已删除：", json.dumps(removed, ensure_ascii=False))
    print()

    after = scan(conn)
    left = sum(len(after[k]) for k in ("packs", "reports", "imports"))
    print(f"复扫残留：{left} 条", "（干净）" if left == 0 else "（仍有残留，请检查）")
    print("保留项仍在：", json.dumps(after["_keep_check"], ensure_ascii=False))
    conn.close()

    print()
    print("下一步：重启服务让缓存刷新，然后到「AI 整理与周报」页确认列表里只剩真实交付。")


if __name__ == "__main__":
    main()
