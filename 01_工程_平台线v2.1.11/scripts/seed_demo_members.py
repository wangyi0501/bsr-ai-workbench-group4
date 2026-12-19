#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
批量生成演示用「队员名册」（members 表），不碰登录账号（team_members）。

用途：后台需要一批队员明细来跑录入/筛选/统计表单时，一次性补齐虚拟信息。
口径：
  · 只写 members（名册），绝不写 team_members（账号/口令）
  · 全部 is_demo=1 + batch_id=DEMO-V100-<日期>，可被「清理演示数据」一键清除
  · 字段值取表单可用选项，保证每个选项都有样本（含"待确认"）
用法：
  python scripts/seed_demo_members.py            # 默认生成 100 条，从 V013 起
  python scripts/seed_demo_members.py 20         # 只生成 20 条
  python scripts/seed_demo_members.py 100 --csv out.csv
"""
import csv
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "app"))
import store  # noqa: E402

BATCH = "DEMO-V100-20261102"

# 表单选项：角色 / 培训意向 / 设备准备。设备准备按真实比例配权，"待确认"保留样本。
ROLES = ["队务", "培训", "后勤", "医疗", "通信", "驾驶", "文秘"]
INTENTS = ["知识检索", "表格分析", "任务整理", "物资管理", "日志记录", "报告生成"]
DEVICES = ["自带电脑", "自带电脑", "自带电脑", "手机可用", "手机可用", "待配发", "待确认"]

# v2.1.9 档案字段取值（与旧平台 .116「账号管理」口径一致，选项覆盖全，便于筛选用例）
GENDERS = ["男", "男", "男", "女", "女"]
EDUCATIONS = ["高中", "中专", "大专", "本科", "本科", "硕士"]
UNITS = ["市应急志愿队", "区红十字救援队", "街道应急分队", "企业应急小组", "高校志愿队"]
POSTS = ["搜救组长", "破拆作业", "绳索技术", "水域救援", "医疗急救", "通信保障", "后勤保障", "驾驶员", "信息员"]
FUNCTIONS = ["现场指挥", "技术操作", "信息支撑", "后勤保障"]
ABILITIES = ["绳索", "破拆", "水域", "无人机", "急救", "驾驶", "AI工具", "无线电"]
CERTS = ["红十字救护员证", "应急救援员五级", "无人机驾驶员证", "无线电操作证", "无", "无"]
STATUSES = ["在队", "在队", "在队", "在队", "在队", "请假", "离队"]
PHONE_HEAD = ["138", "139", "150", "158", "186", "188", "133", "159"]

SURNAME = "赵钱孙李周吴郑王冯陈褚卫蒋沈韩杨朱秦尤许何吕施张孔曹严华金魏陶姜"
GIVEN = ["建国", "秀英", "志强", "丽娟", "海涛", "晓雯", "国强", "文博", "雅琴", "俊杰",
         "春燕", "明辉", "丹丹", "子涵", "磊", "娜", "鹏", "敏", "涛", "静"]


def _profile(idx, distinct_names=1):
    """按序号派生一份稳定且可信的档案（同一 member_id 每次生成结果一致）。"""
    k = idx * 7 + distinct_names * 3
    d = 1 + idx % 28                                  # 入队日 1–28 号
    m = 1 + (idx * 5) % 12                            # 入队月，分散在全年
    return {
        "gender": GENDERS[idx % len(GENDERS)],
        "education": EDUCATIONS[idx % len(EDUCATIONS)],
        "unit": UNITS[idx % len(UNITS)],
        # 演示号段：138/139/150/158/186/188 开头，尾 8 位由序号散列得到（像真号但不连号）
        "phone": PHONE_HEAD[idx % len(PHONE_HEAD)] + f"{(idx * 7919 + 1234567) % 90000000 + 10000000:08d}",
        "post": POSTS[idx % len(POSTS)],
        "function_tag": FUNCTIONS[idx % len(FUNCTIONS)],
        "ability": "、".join(sorted({ABILITIES[idx % len(ABILITIES)],
                                    ABILITIES[(idx + k) % len(ABILITIES)]})),
        "cert": CERTS[idx % len(CERTS)],
        "joined_at": f"2025-{m:02d}-{d:02d}",
        "status": STATUSES[idx % len(STATUSES)],
        "remark": "演示数据，可一键清理" if idx % 9 == 0 else "",
        "updated_at": "2026-11-02T21:00:00+08:00",
    }


def make_rows(n, start=13):
    rows = []
    used = set()
    for i in range(n):
        idx = start + i
        # 姓名：姓与名按不同步长取，100 条内不重名（33 姓 × 20 名，组合足够）
        s = SURNAME[idx % len(SURNAME)]
        g = GIVEN[(idx // len(SURNAME) + idx) % len(GIVEN)]
        name = f"{s}{g}"
        while name in used:                       # 兜底去重
            name = f"{s}{GIVEN[(GIVEN.index(g) + 1) % len(GIVEN)]}"
        used.add(name)
        row = {
            "member_id": f"V{idx:03d}",
            "name_code": name,
            "duty_role": ROLES[idx % len(ROLES)],
            "training_intent": INTENTS[idx % len(INTENTS)],
            "device_ready": DEVICES[idx % len(DEVICES)],
            "is_demo": 1,
            "batch_id": BATCH,
        }
        row.update(_profile(idx))
        rows.append(row)
    return rows


def fill_existing():
    """给已有名册（V001–V012 等）补档案：只补空字段，不覆盖已有值。"""
    filled = 0
    for m in store.query("SELECT * FROM members ORDER BY member_id"):
        patch = {k: v for k, v in _profile(int(m["member_id"][1:]) if m["member_id"][1:].isdigit() else 1).items()
                 if not str(m.get(k) or "").strip()}
        if not patch:
            continue
        patch["member_id"] = m["member_id"]
        store.upsert("members", patch, changed_by="seed_demo_members")
        filled += 1
    return filled


def main():
    n = 100
    csv_path = None
    args = sys.argv[1:]
    if args and args[0].isdigit():
        n = int(args[0])
    if "--csv" in args:
        csv_path = args[args.index("--csv") + 1]

    rows = make_rows(n)
    if csv_path:
        with open(csv_path, "w", encoding="utf-8-sig", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
            w.writeheader()
            w.writerows(rows)
        print(f"CSV 已导出：{csv_path}（{len(rows)} 行）")

    ins = upd = 0
    for r in rows:
        res = store.upsert("members", r, changed_by="seed_demo_members")
        ins += res["action"] == "insert"
        upd += res["action"] == "update"
    filled = fill_existing()
    total = store.query("SELECT COUNT(*) AS n FROM members")[0]["n"]
    demo = store.query("SELECT COUNT(*) AS n FROM members WHERE is_demo=1")[0]["n"]
    blank = store.query("SELECT COUNT(*) AS n FROM members "
                        "WHERE phone IS NULL OR phone=''")[0]["n"]
    print(f"名册写入完成：新增 {ins} 条，更新 {upd} 条；存量补档案 {filled} 条")
    print(f"名册合计 {total} 条（演示 {demo} 条）；仍无联系电话 {blank} 条")
    print(f"清理方式：设置页「清理演示数据」，或 DELETE FROM members WHERE batch_id='{BATCH}'")
    return 0


if __name__ == "__main__":
    sys.exit(main())
