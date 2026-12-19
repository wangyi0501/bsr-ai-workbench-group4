#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
W22 收尾引擎：purge 之后一条命令完成「重导证据 + 前后比对 + 写记录」。

用法（在项目根执行）：
    python 黑桃_救援机构AI工作台_最终版/01_工程/scripts/post_purge_reexport.py

做四件事：
  1) 若 _pre_purge 为空，先把当前 YS06 归档（幂等，已有则不覆盖）
  2) 记录 purge 前各表条数（从 _pre_purge 的 CSV 读）
  3) 调 _tools/export_host.py 重新导出（覆盖 YS06 上层文件）
  4) 生成「重导记录」，逐表列出 前/后/差，供 22:40 冻结前提交
"""
import csv, json, os, subprocess, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
YS06 = os.path.join(ROOT, "黑桃_救援机构AI工作台_最终版", "evidence", "YS06_平台运行记录")
PRE = os.path.join(YS06, "_pre_purge")
EXPORTER = os.path.join(ROOT, "_tools", "export_host.py")

WATCH = ["03_平台操作审计", "10_选材包", "11_周报", "12_导入批次",
         "02_24个工作点状态", "01_成员与工作点完成度", "05_工作日志", "09_知识库含历史版本"]


def rows_of(path):
    if not os.path.exists(path):
        return None
    with open(path, encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def counts(base):
    out = {}
    for name in WATCH:
        r = rows_of(os.path.join(base, name + ".csv"))
        out[name] = None if r is None else len(r)
    return out


def main():
    os.makedirs(YS06, exist_ok=True)
    os.makedirs(PRE, exist_ok=True)

    # 1) 幂等归档
    existing = [f for f in os.listdir(PRE) if f.endswith(".csv")]
    if not existing:
        import shutil
        for f in os.listdir(YS06):
            p = os.path.join(YS06, f)
            if os.path.isfile(p) and f.endswith((".csv", ".md")):
                shutil.copy2(p, os.path.join(PRE, f))
        print(f"[1/4] 已归档 purge 前证据 → {PRE}")
    else:
        print(f"[1/4] _pre_purge 已有 {len(existing)} 个 CSV，保留不覆盖")

    before = counts(PRE)
    print("[2/4] purge 前条数：", {k: v for k, v in before.items() if v is not None})

    # 3) 重导
    if not os.path.exists(EXPORTER):
        print(f"✗ 找不到导出脚本 {EXPORTER}")
        return 2
    print("[3/4] 重新导出中…")
    r = subprocess.run([sys.executable, EXPORTER], cwd=ROOT,
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    print((r.stdout or "").strip()[-800:])
    if r.returncode != 0:
        print("✗ 导出失败：", (r.stderr or "")[-500:])
        return 2

    after = counts(YS06)
    print("[4/4] purge 后条数：", {k: v for k, v in after.items() if v is not None})

    lines = [f"# YS06 重导记录（purge 后）", "",
             f"- 执行人：傅钰（M1）｜时间：{time.strftime('%Y-%m-%d %H:%M:%S')}",
             f"- 触发：王丹 20:45 执行四步清理（原计划 22:25，20:25 提前窗口）后按双轨方案重导",
             f"- 归档：purge 前版本保留在 `_pre_purge/`，**不删不改**", "",
             "| 文件 | purge 前 | purge 后 | 变化 |", "|---|---|---|---|"]
    for name in WATCH:
        b, a = before.get(name), after.get(name)
        if b is None and a is None:
            continue
        if b is None:
            delta = "（前版无此表）"
        elif a is None:
            delta = "（本版缺失）"
        else:
            d = a - b
            delta = "无变化" if d == 0 else (f"−{abs(d)}" if d < 0 else f"+{d}")
        lines.append(f"| {name}.csv | {b if b is not None else '—'} | {a if a is not None else '—'} | {delta} |")
    lines += ["", "## 怎么读这张表", "",
              "- 选材包/周报/导入批次**条数下降** = 自测痕迹已被清（预期：4 包 / 6 批 / 6 报）",
              "- 工作点、成员、日志**不应变化** = 业务演示数据未被误伤（若变 0，说明走了 `/api/purge-demo` 按钮而不是脚本，属事故，立即上报）",
              "- 审计条数**只增不减**（审计不做删除），若减少说明库被整体替换，需核查",
              "",
              "> 附注（口径与事故、附一/二/三）见同目录 `00_口径与附注.md` —— 手写内容独立成档，本脚本每次重写本文件都不会覆盖它。"]
    drill = os.environ.get("WB_DRILL") == "1"
    fname = "00_重导记录_管线自测.md" if drill else "00_重导记录_purge后.md"
    if drill:
        lines.insert(1, "\n> ⚠️ 本次为**管线自测**（purge 尚未执行），仅验证脚本可用，不代表清理结果。\n")
    p = os.path.join(YS06, fname)
    open(p, "w", encoding="utf-8").write("\n".join(lines))
    print(f"\n✓ 已写 {p}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
