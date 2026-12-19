#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
v2.0 数据回填（幂等）
用途：按已确认的归属建议单回填 knowledge.project_id / attribution / cite_ref
用法：
    python scripts/fill_v2.0.py --check     # 只看差异，不写
    python scripts/fill_v2.0.py             # 回填（先备份）
口径（2026-11-02 傅钰确认）：
    1. 四条专业资料（CHS / SPHERE ×2 / SPHERE-JSON）挂 P01（培训教材依据）
    2. KB02 v1 与 v2 同挂 P02，保持版本链在同一项目下可追溯
    3. 署名只写可核实内容：著作权人 + 题名 + 页数。
       中文版译者须以原件版权页为准，本机无原件，故显式标注「待核对」，不编造人名。
铁律：只 UPDATE 差异字段；重复执行零改动；每处改动落审计（old→new）。
"""
import json
import os
import sqlite3
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "app"))
DB = os.path.join(ROOT, "data", "workbench.db")
BAK_DIR = os.path.join(ROOT, "data", "backups")
ACTOR = "傅钰"

# (knowledge_id, version) -> project_id
KB_PROJECT = {
    ("CHS", "v2024"): "P01",
    ("SPHERE", "v2018"): "P01",
    ("SPHERE", "v2018-zh"): "P01",
    ("SPHERE-JSON", "v2"): "P01",
    ("KB01", "v1"): "P01",
    ("KB02", "v1"): "P02",
    ("KB02", "v2"): "P02",
    ("KB03", "v1"): "P01",
    ("KB04", "v1"): "P03",
    ("KB05", "v1"): "P03",
    ("KB06", "v1"): "P03",
}

# 专业资料署名与引用定位（FR-403）。只写可核实信息。
KB_CITE = {
    ("CHS", "v2024"): {
        "attribution": "CHS Alliance（著作权人）",
        "cite_ref": "Core Humanitarian Standard 2024（英文版）· 全文 20 页 · 引用须标章节号",
    },
    ("SPHERE", "v2018"): {
        "attribution": "Sphere Association（著作权人）",
        "cite_ref": "Sphere Handbook 2018（英文版）· 全文 458 页 · 引用须标章节与页码",
    },
    ("SPHERE", "v2018-zh"): {
        "attribution": "Sphere Association（著作权人）；中文版译者以原件版权页为准，待核对",
        "cite_ref": "环球计划 2018（中文版）· 全文 453 页 · 引用须标章节与页码",
    },
    ("SPHERE-JSON", "v2"): {
        "attribution": "Sphere Association（著作权人）",
        "cite_ref": "Sphere 双语结构化数据 v2 · 由 PDF 版转换，页次以 PDF 版为准",
    },
}


def backup():
    os.makedirs(BAK_DIR, exist_ok=True)
    dst = os.path.join(BAK_DIR, f"pre_fill_v2.0_{time.strftime('%Y%m%d_%H%M%S')}.db")
    src = sqlite3.connect(DB)
    out = sqlite3.connect(dst)
    with out:
        src.backup(out)
    src.close()
    out.close()
    return dst


def plan():
    """算出每行的目标值与差异，不写库。"""
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    rows = []
    for r in con.execute(
            "SELECT knowledge_id,version,title,project_id,attribution,cite_ref "
            "FROM knowledge ORDER BY knowledge_id,version"):
        key = (r["knowledge_id"], r["version"])
        want = {}
        if key in KB_PROJECT:
            want["project_id"] = KB_PROJECT[key]
        if key in KB_CITE:
            want.update(KB_CITE[key])
        diff = {k: [r[k], v] for k, v in want.items() if str(r[k] or "") != str(v)}
        rows.append({"key": key, "title": r["title"], "diff": diff,
                     "unmapped": key not in KB_PROJECT})
    con.close()
    return rows


def apply():
    import store
    import auth

    rows = plan()
    todo = [x for x in rows if x["diff"]]
    print(f"待回填 {len(todo)} 行 / 共 {len(rows)} 行")
    for x in rows:
        if x["unmapped"]:
            print(f"  ⚠ 未在建议单内：{x['key'][0]} {x['key'][1]}「{x['title']}」→ 保持不挂项目")
    if not todo:
        print("已是最新，无需改动")
        return 0

    for x in todo:
        kid, ver = x["key"]
        payload = {"knowledge_id": kid, "version": ver}
        payload.update({k: v[1] for k, v in x["diff"].items()})
        r = store.upsert("knowledge", payload, changed_by="fill_v2.0")
        chg = r["changed"]
        auth.audit(ACTOR, "回填归属", "knowledge",
                   f"{kid} {ver}｜{'update' if r['action'] == 'update' else 'insert'}",
                   member_id="M1", ip="local", authed=1,
                   actor_sn="HT-A-01",
                   obj_table="knowledge", obj_pk=json.dumps(
                       {"knowledge_id": kid, "version": ver}, ensure_ascii=False),
                   old={k: v[0] for k, v in chg.items()},
                   new={k: v[1] for k, v in chg.items()})
        print(f"  ✓ {kid} {ver}：" + "；".join(
            f"{k} {v[0]!r}→{v[1]!r}" for k, v in x["diff"].items()))
    return len(todo)


if __name__ == "__main__":
    if not os.path.exists(DB):
        print(f"找不到库：{DB}")
        sys.exit(1)
    if "--check" in sys.argv:
        rows = plan()
        todo = [x for x in rows if x["diff"]]
        print(f"差异 {len(todo)} 行 / 共 {len(rows)} 行")
        for x in todo:
            print(f"  {x['key'][0]} {x['key'][1]}「{x['title']}」")
            for k, v in x["diff"].items():
                print(f"     {k}: {v[0]!r} → {v[1]!r}")
        sys.exit(0)
    print(f"已备份：{backup()}")
    n = apply()
    print(f"完成，改动 {n} 行")
