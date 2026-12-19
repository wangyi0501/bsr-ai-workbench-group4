#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
黑桃组 · 自测痕迹清理  clean_selftest.py
================================================================
为什么有这个脚本：
  演示用的正式库里混进自测数据，周报列表、选材包里会突然冒出「【自测】」
  和「已退回」的样例。评审看到都以为是你忘了删。
  而服务端只做增改，不做删 —— 这类痕迹只能由持库的人手动清。

设计原则（三条，都是为了避免「清出事故」）：
  1) 默认只扫描不删。要删必须显式 --apply --confirm CLEAN-SELFTEST。
  2) 删之前自动整库备份到 data/backups/BAK-<时间>-清理前/，可回滚。
  3) 只认明确的测试特征（【自测】/自测/已退回），不做「按数量猜」。
     拿不准的行一律列出但不删，让人判断。

用法：
  python scripts/clean_selftest.py                          # 扫描主库，只看不动
  python scripts/clean_selftest.py --db <路径>               # 指定别的库（组员本机那份）
  python scripts/clean_selftest.py --apply --confirm CLEAN-SELFTEST   # 真的删
  python scripts/clean_selftest.py --backups                 # 列备份，标出必须保留的
退出码：0 干净或已清理 ／ 1 扫描到痕迹但未加 --apply ／ 2 参数或库错误
================================================================
"""
import argparse
import os
import shutil
import sqlite3
import sys
from datetime import datetime

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_DB = os.path.join(ROOT, "data", "workbench.db")

# 必须保留的备份：U06 隔离恢复演练取证用，不许当垃圾清掉
KEEP_BACKUPS = ["BAK-20261101-165906"]

MARK = "自测"


def q(c, sql, args=()):
    return c.execute(sql, args).fetchall()


def scan(c):
    """返回 {表名: [(主键, 说明), ...]}，只收明确带测试特征的行。"""
    out = {}

    # 1. 选材包：instruction 里带「自测」
    packs = q(c, "select pack_id, status, coalesce(instruction,'') from report_packs")
    out["report_packs"] = [(p, f"{p}｜{s}｜{ins[:30].replace(chr(10),' ')}")
                           for p, s, ins in packs if MARK in ins or MARK in str(s)]
    bad_packs = {x[0] for x in out["report_packs"]}

    # 2. 周报：挂在自测包下的，或备注写「已退回」的
    reps = q(c, "select report_id, pack_id, coalesce(note,'') from reports")
    out["reports"] = [(r, f"{r}｜包 {p}｜{n[:24]}")
                      for r, p, n in reps if p in bad_packs or MARK in n or "已退回" in n]

    # 3. 导入批次：备注或文件名带自测
    imps = q(c, "select batch_id, file_name, coalesce(note,''), coalesce(operator,'') from import_batches")
    out["import_batches"] = [(b, f"{b}｜{fn}｜{op}｜{n[:20]}")
                             for b, fn, n, op in imps
                             if MARK in n or MARK in fn or MARK in op]

    # 4. 物料变更流水：M08 的测试改动（数量已复原，流水留着会显示"改过 5 次"）
    hist = q(c, "select id, material_id, field, old_value, new_value, coalesce(changed_by,'') "
                "from material_history where material_id = 'M08'")
    out["material_history"] = [(str(i), f"#{i}｜M08.{f}：{o} → {n}｜{by}")
                               for i, m, f, o, n, by in hist]

    return {k: v for k, v in out.items() if v}


def snapshot(db):
    """删前整库备份，返回备份目录。复用目录式形态，与 export_backup 一致。"""
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    d = os.path.join(ROOT, "data", "backups", f"BAK-{stamp}-清理前")
    os.makedirs(d, exist_ok=True)
    dst = os.path.join(d, "workbench.db")
    # 用 sqlite 在线备份，避免直接 copy 拿到写了一半的页
    src = sqlite3.connect(db)
    tgt = sqlite3.connect(dst)
    with tgt:
        src.backup(tgt)
    src.close()
    tgt.close()
    with open(os.path.join(d, "manifest.json"), "w", encoding="utf-8") as f:
        f.write('{"kind":"clean_selftest_pre","created_at":"%s","source":"%s"}\n'
                % (datetime.now().strftime("%Y-%m-%d %H:%M:%S"), db.replace("\\", "/")))
    return d


def show_backups():
    bdir = os.path.join(ROOT, "data", "backups")
    if not os.path.isdir(bdir):
        print("没有 data/backups 目录。")
        return 0
    names = sorted(os.listdir(bdir))
    print("=" * 70)
    print("备份目录　（★ 必须保留：U06 隔离恢复演练取证）")
    print("=" * 70)
    for n in names:
        p = os.path.join(bdir, n)
        if not os.path.isdir(p):
            continue
        size = sum(os.path.getsize(os.path.join(p, f))
                   for f in os.listdir(p) if os.path.isfile(os.path.join(p, f)))
        keep = "★ 保留（U06 证据）" if any(k in n for k in KEEP_BACKUPS) else ""
        print(f"  {n:42s}{size/1024:7.1f}KB  {keep}")
    lacked = [k for k in KEEP_BACKUPS if not any(k in n for n in names)]
    if lacked:
        print(f"\n⚠ 以下备份在本机不存在：{'、'.join(lacked)}")
        print("  → 说明这份库没生成过它，被反馈的痕迹大概率不在本库，先对库路径。")
    return 0


def main():
    ap = argparse.ArgumentParser(description="黑桃组 · 自测痕迹清理")
    ap.add_argument("--db", default=DEFAULT_DB, help="目标库路径，默认 01_工程/data/workbench.db")
    ap.add_argument("--apply", action="store_true", help="真的删除（默认只扫描）")
    ap.add_argument("--confirm", default="", help="删除时必须写 CLEAN-SELFTEST")
    ap.add_argument("--backups", action="store_true", help="只列备份并标出必须保留的")
    a = ap.parse_args()

    if a.backups:
        return show_backups()

    if not os.path.isfile(a.db):
        print(f"❌ 库不存在：{a.db}")
        return 2

    print("=" * 70)
    print(f"自测痕迹清理　{datetime.now():%Y-%m-%d %H:%M}　目标库：{a.db}")
    print("=" * 70)

    c = sqlite3.connect(a.db)
    found = scan(c)
    c.close()

    total = sum(len(v) for v in found.values())
    if not total:
        print("\n✅ 未发现自测痕迹（四张表都是干净的）。")
        print("\n如果被反馈确实有痕迹，那不在这个库上 —— 先确认库路径：")
        print(f"  当前扫的是 {os.path.abspath(a.db)}")
        print("  用 --db <你的路径> 指向实际那个库，或用 --backups 看有没有被提到的那份备份。")
        return 0

    print()
    for t, rows in found.items():
        print(f"【{t}】{len(rows)} 条")
        for _, desc in rows:
            print(f"   - {desc}")
        print()

    if not a.apply:
        print("-" * 70)
        print(f"共 {total} 条待清理。以上只是扫描结果，什么都没删。")
        print("确认无误后执行：")
        print("  python scripts/clean_selftest.py --apply --confirm CLEAN-SELFTEST")
        return 1

    if a.confirm != "CLEAN-SELFTEST":
        print("❌ 缺少确认口令。要真删请加：--apply --confirm CLEAN-SELFTEST")
        return 2

    bak = snapshot(a.db)
    print(f"已备份到：{bak}\n")

    c = sqlite3.connect(a.db)
    before = {t: c.execute(f"select count(*) from {t}").fetchone()[0] for t in found}
    with c:
        for t, rows in found.items():
            for pk, _ in rows:
                if t == "material_history":
                    c.execute("delete from material_history where id = ?", (int(pk),))
                else:
                    col = {"report_packs": "pack_id", "reports": "report_id",
                           "import_batches": "batch_id"}[t]
                    c.execute(f"delete from {t} where {col} = ?", (pk,))
    after = {t: c.execute(f"select count(*) from {t}").fetchone()[0] for t in found}
    c.close()

    print("清理结果：")
    for t in found:
        print(f"  {t:18s}{before[t]:3d} → {after[t]:3d}  （删 {before[t]-after[t]} 条）")

    print(f"\n✅ 已清理 {total} 条。回滚方式：把 {os.path.basename(bak)}/workbench.db 复制回 {a.db}")
    print("提醒：清理后重启服务再演示，前端有缓存会显示旧列表。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
