#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
黑桃组 · 把本组真实工作灌入工作台  build_team_records.py
================================================================
为什么有这个脚本：
  库里 21 条记录全是 is_demo=1 的虚构样例（培训/盘点业务）。
  但我们组自己这十几个小时干的活是真的 —— 契约、接口、备份演练、验收取证。
  把真实工作灌进去，工作台就不只是"演示样例"，而是"真的在管我们自己的交付"。
  演示时能说一句话：这个工具管的就是它自己的建设过程。

幂等设计：
  只动 P03 项目及其下属记录，先删后插。重复跑结果一致，不会越跑越多。
  全部 is_demo=0 —— 清理样例（CLEAN-DEMO）不会碰到它们，U11 正好验证这一点。

用法：
  python scripts/build_team_records.py            # 灌入并自检
  python scripts/build_team_records.py --dry      # 只看会写什么，不落库
================================================================
"""
import argparse
import os
import sqlite3
import sys

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB = os.path.join(ROOT, "data", "workbench.db")

PID = "P03"
PNAME = "救援机构AI工作台 · 黑桃组交付筹备"
GOAL = "22 条验收用例全部有结论，交付可运行的工作台与完整证据链"

# 状态映射：状态表口径 → tasks.status 允许值（待开始/进行中/已完成/待确认）
# 任务编号用 A 前缀，与业务任务 K 前缀区分，避免和周报选材混淆
TASKS = [
    ("A01", "字段契约：9 张表 schema + 字段说明 + 模块归属",         "已完成", "高", "2026-11-01"),
    ("A02", "九区导航壳 + 数据层 + 服务层 12 个接口",                  "已完成", "高", "2026-11-01"),
    ("A03", "目录式备份 data/backups/BAK-日期-时间/（库+资料+manifest）", "已完成", "高", "2026-11-01"),
    ("A04", "隔离恢复演练 data/restore_drill/<备份ID>/，主库不覆盖",     "已完成", "高", "2026-11-01"),
    ("A05", "清理样例只删 is_demo=1，被引用的样例项目自动保护",          "已完成", "中", "2026-11-01"),
    ("A06", "前端模块化：core.js + router.js + views/9 个，消除六人共改", "已完成", "高", "2026-11-01"),
    ("A07", "交付包 v0.9 组装 + zip 快照",                              "已完成", "中", "2026-11-01"),
    ("A08", "资料库同步 + 冲突台账 + 逐人整改通知",                      "进行中", "中", "2026-11-02"),
    ("A09", "工作状态表 + 操作记录回填（逐人逐项核对）",                 "进行中", "中", "2026-11-02"),
    ("A10", "演示讲解词：四个必演动作",                                 "已完成", "中", "2026-11-01"),
    ("A11", "明早第一轮合并 + 彩排主讲",                                "待开始", "高", "2026-11-02"),
    ("A12", "跨人衔接机制：节点矩阵 + 交件预检 + 三个合并窗口",          "已完成", "高", "2026-11-01"),
    ("A13", "接口契约 v1.0 冻结：14 接口 + 12 表白名单 + 四条禁令",       "已完成", "高", "2026-11-01"),
    ("A14", "冲突分人通报：8 处冲突拆成六段独立文本",                    "已完成", "中", "2026-11-01"),
    ("A15", "交件看板上线：check_conflict.py --inbox",                  "已完成", "低", "2026-11-01"),
    ("A16", "U05 持久化验证：完全停服务重开，6 项数字一致",              "已完成", "高", "2026-11-01"),
    ("A17", "U06 隔离恢复演练：12 表逐项一致，主库未被覆盖",             "已完成", "高", "2026-11-01"),
    ("A18", "自测痕迹清理脚本 clean_selftest.py（副本实测 19 条全清）",   "已完成", "中", "2026-11-01"),
]

# 日志：只写有实据的，没有产出的人不编
LOGS = [
    ("LOG07", "2026-11-01", PID, "A13",
     "冻结接口契约 v1.0：对着 server.py 逐条核出 14 个真实接口、12 张表白名单、"
     "视图函数签名与四条禁令。六人按同一份契约各写各的，合并窗口里不再争接口。", "RES06"),
    ("LOG08", "2026-11-01", PID, "A12",
     "把「时间点衔接」做成可执行机制：九个节点的谁交/谁等/断供兜底矩阵，"
     "配交件预检脚本 9 类检查。造 5 个故意做错的样本实测，5/5 全被拦住。", "RES08"),
    ("LOG09", "2026-11-01", PID, "A16",
     "U05 取证：先记 6 项数字（项目2/任务8/日志6/资源4/物资10/队员12），"
     "结束服务进程确认端口释放，再重开比对，6 项全部一致。", "RES09"),
    ("LOG10", "2026-11-01", PID, "A17",
     "U06 取证：导出 BAK-20261101-1713，在 restore_drill 下隔离恢复，"
     "独立连库逐表比对 12 张表行数与内容全一致，主库 mtime 未变（16:44:05）。", "RES09"),
]

RESOURCES = [
    ("RES05", PID, "字段契约 v1.0（9 张表）",
     "schema_v1.0.sql + fields_v1.0.md：9 张表的字段、类型、约束、模块归属。"
     "所有模块按此建表，改字段必须走契约变更。", "01_工程/contract/"),
    ("RES06", PID, "接口契约 v1.0（14 接口 + 12 表白名单）",
     "对 server.py 逐条核出：ping/settings/counts/list/get/upsert/delete/query/"
     "backup/backups/drill/clean_demo/verify + 静态。视图签名 export async function renderXxx(container)。",
     "01_工程/contract/interface_v1.0.md"),
    ("RES07", PID, "冲突提醒 v3（8 处冲突逐条到人）",
     "3 条必须今天闭、3 条需本人确认、2 条已由统筹处置；附 9 条唯一口径表。",
     "04_过程/资料库同步/"),
    ("RES08", PID, "衔接与冲突规避 v1（节点矩阵）",
     "九个时点 × 谁交/谁在等/断供兜底；三个合并窗口 19:00–19:20、21:40–22:00、22:40 冻结。",
     "04_过程/A_统筹与集成_傅钰/"),
    ("RES09", PID, "验收取证记录（U05 / U06 / U11）",
     "U05 持久化 6 项数字一致；U06 隔离演练 12 表一致且主库未覆盖；"
     "U11 清理样例后自建记录保留。原始输出与独立比对结果一并存档。",
     "evidence/YS03_功能与质量验收记录/"),
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry", action="store_true", help="只看会写什么，不落库")
    a = ap.parse_args()

    if not os.path.isfile(DB):
        print(f"❌ 库不存在：{DB}")
        return 2

    print("=" * 70)
    print(f"本组真实工作灌入　目标库：{DB}")
    print("=" * 70)
    print(f"  项目 {PID}：{PNAME}")
    print(f"  任务 {len(TASKS)} 条（A01–A{len(TASKS):02d}）")
    print(f"  日志 {len(LOGS)} 条（{LOGS[0][0]}–{LOGS[-1][0]}）")
    print(f"  资料 {len(RESOURCES)} 条（{RESOURCES[0][0]}–{RESOURCES[-1][0]}）")
    print(f"  全部 is_demo=0 —— 清理样例不会删它们")

    if a.dry:
        print("\n（--dry，未写入）")
        return 0

    c = sqlite3.connect(DB)
    with c:
        # 幂等：先清掉本项目旧数据（含其下任务/日志/资料）
        c.execute("delete from logs where project_id = ?", (PID,))
        c.execute("delete from resources where project_id = ?", (PID,))
        c.execute("delete from tasks where project_id = ?", (PID,))
        c.execute("delete from projects where project_id = ?", (PID,))

        c.execute(
            "insert into projects(project_id,name,goal,start_date,due_date,status,is_demo) "
            "values(?,?,?,?,?,?,0)",
            (PID, PNAME, GOAL, "2026-11-01", "2026-11-02", "进行中"))

        for tid, title, status, pri, due in TASKS:
            c.execute(
                "insert into tasks(task_id,project_id,title,owner,due_date,priority,status,"
                "updated_at,is_demo) values(?,?,?,?,?,?,?,?,0)",
                (tid, PID, title, "傅钰", due, pri, status, f"{due}T17:15"))

        for lid, ld, pid, tid, content, ev in LOGS:
            c.execute(
                "insert into logs(log_id,log_date,project_id,task_id,content,evidence_id,"
                "status,is_demo,in_weekly) values(?,?,?,?,?,?,?,0,0)",
                (lid, ld, pid, tid, content, ev, "已完成"))

        for rid, pid, title, body, src in RESOURCES:
            c.execute(
                "insert into resources(resource_id,project_id,title,body,source,is_demo) "
                "values(?,?,?,?,?,0)",
                (rid, pid, title, body, src))
    c.commit()

    # ---------- 自检 ----------
    print()
    c.row_factory = sqlite3.Row
    print("自检：")
    ok = True
    checks = [
        ("项目 P03 存在", lambda: c.execute("select count(*) from projects where project_id=?", (PID,)).fetchone()[0] == 1),
        ("任务 = A 条数", lambda: c.execute("select count(*) from tasks where project_id=?", (PID,)).fetchone()[0] == len(TASKS)),
        ("日志 = 4 条", lambda: c.execute("select count(*) from logs where project_id=?", (PID,)).fetchone()[0] == len(LOGS)),
        ("资料 = 5 条", lambda: c.execute("select count(*) from resources where project_id=?", (PID,)).fetchone()[0] == len(RESOURCES)),
        ("全部 is_demo=0", lambda: all(
            c.execute(f"select count(*) from {t} where project_id=? and is_demo=0", (PID,)).fetchone()[0]
            == c.execute(f"select count(*) from {t} where project_id=?", (PID,)).fetchone()[0]
            for t in ("tasks", "logs", "resources"))),
        ("状态值合法", lambda: all(r[0] in ("待开始", "进行中", "已完成", "待确认")
                              for r in c.execute("select status from tasks where project_id=?", (PID,)))),
        ("日志挂的任务都在", lambda: c.execute(
            "select count(*) from logs l left join tasks t on l.task_id=t.task_id "
            "where l.project_id=? and t.task_id is null", (PID,)).fetchone()[0] == 0),
        ("日志挂的资料都在", lambda: c.execute(
            "select count(*) from logs l left join resources r on l.evidence_id=r.resource_id "
            "where l.project_id=? and r.resource_id is null", (PID,)).fetchone()[0] == 0),
    ]
    for name, fn in checks:
        try:
            r = fn()
        except Exception as e:
            r = False
            name += f"（异常 {e}）"
        ok = ok and r
        print(f"  {'✓' if r else '✗'} {name}")

    from collections import Counter
    st = Counter(r[0] for r in c.execute("select status from tasks where project_id=?", (PID,)))
    print(f"\n  P03 任务状态：{dict(st)}")
    print(f"  全库自建记录：{c.execute('select count(*) from tasks where is_demo=0').fetchone()[0]} 任务 / "
          f"{c.execute('select count(*) from logs where is_demo=0').fetchone()[0]} 日志 / "
          f"{c.execute('select count(*) from resources where is_demo=0').fetchone()[0]} 资料")
    c.close()

    print(f"\n{'✅ 灌入完成，8 项自检全部通过' if ok else '⚠ 有自检未通过，见上'}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
