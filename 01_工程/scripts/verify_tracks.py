#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
黑桃组 · 工作轨迹校验 verify_tracks.py
维护：傅钰（A）｜2026-11-01

用途：任何人拿到 04_过程/07_鉴权与工作轨迹/ 这个文件夹，都能自己验一遍：
      ① 时间线有没有被改动过（哈希链）
      ② 交付物有没有被替换过（文件 SHA-256）
      不需要相信我，不需要连平台，纯本地算。

跑法
  python scripts/verify_tracks.py                    验全部
  python scripts/verify_tracks.py --sn HT-D-04       只验王丹这一段
  python scripts/verify_tracks.py --no-evidence      只验链，不查文件（换电脑后文件不在时用）
  python scripts/verify_tracks.py --dir <目录>        指定轨迹目录

判定
  链连续 + 链指纹一致           → 时间线未被改动
  某条 hash 对不上              → 该条之后全部作废，会指出第一处断点
  证据文件 SHA 对不上           → 文件被改过/被换过，会列出是哪几个
"""
import argparse, hashlib, json, os, sys

PROJ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(PROJ)
DEFAULT_DIR = os.path.join(ROOT, "04_过程", "07_鉴权与工作轨迹")
GENESIS = "GENESIS-HEITAO-20261101"


def h(prev, r):
    payload = json.dumps({"seq": r["seq"], "sn": r["sn"], "at": r["at"],
                          "action": r["action"], "target": r["target"],
                          "detail": r["detail"]}, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256((prev + payload).encode("utf-8")).hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default=DEFAULT_DIR)
    ap.add_argument("--sn", default="")
    ap.add_argument("--no-evidence", action="store_true")
    a = ap.parse_args()

    p = os.path.join(a.dir, "tracks.json")
    if not os.path.exists(p):
        print(f"找不到 {p}\n先跑：python 01_工程/scripts/build_tracks.py")
        return 2
    doc = json.load(open(p, encoding="utf-8"))
    items = doc["items"]
    print("=" * 68)
    print("黑桃组 · 工作轨迹校验")
    print("-" * 68)
    print(f"轨迹文件   {p}")
    print(f"生成时间   {doc.get('generated_at')}")
    print(f"数据来源   {doc.get('source')}")
    print(f"记录条数   {len(items)}")
    print(f"声称指纹   {doc.get('chain_fingerprint')}")
    print("=" * 68)

    # ---- 1. 重算哈希链 ----
    prev = GENESIS
    bad = None
    for i, r in enumerate(items, 1):
        if r["seq"] != i:
            bad = (i, "序号断档：期望 %d，实际 %s" % (i, r["seq"]))
            break
        if r["prev_hash"] != prev:
            bad = (i, f"第 {i} 条的『前一条哈希』对不上（期望 {prev[:12]}…，实为 {(r['prev_hash'] or '')[:12]}…）")
            break
        calc = h(prev, r)
        if calc != r["hash"]:
            bad = (i, f"第 {i} 条内容被人改过：重算 {calc[:12]}…，原记 {(r['hash'] or '')[:12]}…")
            break
        prev = calc

    if bad:
        i, msg = bad
        print(f"\n❌ 校验不通过 —— {msg}")
        print(f"   位置：seq={i}｜{items[i-1].get('at')}｜{items[i-1].get('name')}｜"
              f"{items[i-1].get('action')}｜{items[i-1].get('target')}")
        print("   含义：从这一条起，后面所有记录都不再可信（哈希链断在这里）。")
        print("   处理：找傅钰要一份新的 tracks.json，并核对是谁在什么时候动过文件。")
        return 1

    fp = hashlib.sha256("".join(r["hash"] for r in items).encode("utf-8")).hexdigest()
    if fp != doc.get("chain_fingerprint"):
        print(f"\n❌ 链指纹不一致：重算 {fp}\n   原记 {doc.get('chain_fingerprint')}")
        return 1
    print(f"\n✅ 时间线未被改动 —— {len(items)} 条全部连续，链指纹一致")
    print(f"   重算指纹 {fp}")

    # ---- 2. 分人统计 ----
    per = {}
    for r in items:
        k = r["sn"] or "（未归属）"
        per.setdefault(k, {"n": 0, "first": r["at"], "last": r["at"], "name": r["name"]})
        per[k]["n"] += 1
        per[k]["first"] = min(per[k]["first"], r["at"])
        per[k]["last"] = max(per[k]["last"], r["at"])

    if a.sn:
        want = a.sn.upper()
        seg = [r for r in items if (r["sn"] or "").upper() == want]
        print("\n" + "-" * 68)
        print(f"只验 {want}：{len(seg)} 条")
        if not seg:
            print("  该 SN 名下没有记录。")
            return 0
        # 该段内部自洽检查（相邻两条 prev/hash 对得上）
        broken = 0
        by_seq = {r["seq"]: r for r in items}
        for r in seg:
            nxt = by_seq.get(r["seq"] + 1)
            if nxt and nxt["prev_hash"] != r["hash"]:
                broken += 1
        print(f"  段内衔接：{'✅ 全部对得上' if broken == 0 else f'❌ {broken} 处断开'}")
        for r in seg[:5]:
            print(f"    {r['at'][11:19]} {r['action']:6s} {r['target'][:24]}")
        if len(seg) > 5:
            print(f"    …（共 {len(seg)} 条，完整见 黑桃_轨迹_{want}_*.md）")
        return 0 if broken == 0 else 1

    print("\n" + "-" * 68)
    print(f"{'SN':11s}{'姓名':7s}{'条数':>5s}   时间范围")
    print("-" * 68)
    for sn, v in sorted(per.items()):
        print(f"{sn:11s}{v['name']:7s}{v['n']:>5d}   {v['first'][11:19]} → {v['last'][11:19]}")

    # ---- 3. 证据文件指纹 ----
    if a.no_evidence:
        print("\n（--no-evidence：跳过文件校验）")
        return 0
    ev = doc.get("evidence") or []
    print("\n" + "-" * 68)
    print(f"交付物指纹：{len(ev)} 个")
    miss, diff, ok = [], [], 0
    for e in ev:
        fpth = os.path.join(ROOT, e["path"])
        if not os.path.exists(fpth):
            miss.append(e["path"])
            continue
        hh = hashlib.sha256()
        with open(fpth, "rb") as f:
            for b in iter(lambda: f.read(1 << 20), b""):
                hh.update(b)
        if hh.hexdigest() == e["sha256"]:
            ok += 1
        else:
            diff.append(e["path"])

    print(f"  一致 {ok} 个｜被改动 {len(diff)} 个｜文件不在本机 {len(miss)} 个")
    if diff:
        print("\n  ❌ 以下文件内容与固化指纹不符（被改过或被替换）：")
        for x in diff:
            print(f"     - {x}")
    if miss:
        print("\n  ⚠ 以下文件在本机找不到（换个环境跑就会这样，不算篡改）：")
        for x in miss[:8]:
            print(f"     - {x}")
        if len(miss) > 8:
            print(f"     …共 {len(miss)} 个")

    print("\n" + "=" * 68)
    verdict = "✅ 通过：时间线完整、指纹一致" if not diff else "❌ 不通过：有文件被改动"
    print("结论：" + verdict)
    print("=" * 68)
    return 0 if not diff else 1


if __name__ == "__main__":
    sys.exit(main())
