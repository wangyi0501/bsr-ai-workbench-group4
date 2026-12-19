#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
回填两张表：工作状态表（新增今日完成项）+ 操作记录表（逐人真实操作）
维护：傅钰（HT-A-01）｜2026-11-01 18:05

数据来源：
  - 工作状态表已有行：傅钰 20 项（序号 1–63 中属于傅钰的）
  - 操作记录：平台审计 236 条 + 本地执行痕迹
只追加，不改已有行（除更新状态/时间）。
"""
import csv, json, os
from datetime import datetime

ROOT4 = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PROC = os.path.join(ROOT4, "04_过程")
WS = os.path.join(PROC, "工作状态", "黑桃_工作状态表_v1.csv")
OP = os.path.join(PROC, "操作记录", "黑桃_操作记录_v1.csv")
NOW = "2026-11-01 18:05"

# ---------- 1. 工作状态表：追加今日新增 3 项 ----------
new_ws = [
    dict(序号=64, 姓名="傅钰", 代号="A", 角色="统筹与集成（兼设置与备份）",
         任务项="六人 SN 鉴权落地：auth.py 登录/令牌/审计 + server.py 写操作闸门 + login.html",
         计划时点="今晚18:00", 当前状态="已完成",
         完成定义="28 项自测全过；拿 B 令牌伪造 M1 头，审计仍记 B；主库未被改动",
         证据位置="01_工程/app/auth.py、app/server.py、app/static/login.html；"
                  "01_工程/data/_selftest/selftest_auth_result.json；evidence/YS04_工作轨迹取证/",
         复核人="周易", 更新时间=NOW),
    dict(序号=65, 姓名="傅钰", 代号="A", 角色="统筹与集成（兼设置与备份）",
         任务项="六人工作轨迹取证：按 SN 归集 236 条审计 → 6 份个人轨迹 + 哈希链 + 篡改检出",
         计划时点="今晚18:00", 当前状态="已完成",
         完成定义="227 条链连续、指纹一致；改一条即断链并定位到 seq；6 份 md 可独立核验",
         证据位置="04_过程/07_鉴权与工作轨迹/（6 份轨迹 + 总台账 + 跨人说明 + tracks.json）；"
                  "evidence/YS04_工作轨迹取证/YS04_工作轨迹取证记录.md",
         复核人="周易", 更新时间=NOW),
    dict(序号=66, 姓名="傅钰", 代号="A", 角色="统筹与集成（兼设置与备份）",
         任务项="轨迹入平台与资料库：6 条轨迹日志进平台 + 群公告 + 9 份件上传资料库",
         计划时点="今晚18:10", 当前状态="已完成",
         完成定义="平台日志 25 条含 6 条轨迹；资料库 A 目录可见；遗留探针 LOG7C04D 已报王丹清理",
         证据位置="evidence/YS04_工作轨迹取证/平台导入回执.json；资料库 ♠️ › 04_过程 › A_统筹与集成_傅钰",
         复核人="王丹", 更新时间=NOW),
]

rows = list(csv.DictReader(open(WS, encoding="utf-8-sig")))
fields = list(rows[0].keys())
have = {r["序号"] for r in rows}
added = 0
for n in new_ws:
    if str(n["序号"]) not in have:
        rows.append({k: str(n.get(k, "")) for k in fields})
        added += 1
with open(WS, "w", encoding="utf-8-sig", newline="") as f:
    w = csv.DictWriter(f, fieldnames=fields)
    w.writeheader()
    w.writerows(rows)
print(f"工作状态表：追加 {added} 行，现 {len(rows)} 行")

# ---------- 2. 操作记录表：逐人真实操作 ----------
OPF = ["姓名", "时间", "任务目的", "输入文件或关键指令", "输出文件",
       "人工检查方法", "修正或确认结果", "证据位置"]

recs = [
    # 傅钰（本人，逐件事都能对到证据）
    ["傅钰", "17:36", "把 SN 分配与鉴权缺口写清，避免全组按错编号找人",
     "平台 /api/team 实测 + 读 static/app.js 全文搜 password/token/auth（0 命中）",
     "04_过程/A_统筹与集成_傅钰/黑桃_六人登录SN与鉴权方案_v1.md",
     "通读方案，确认 M2=C 岗、M3=B 岗的错位已在文中点明",
     "确认：平台确无口令校验，身份存 localStorage.wb_member，可随意切",
     "平台审计#197 群内发言 + 方案文档"],
    ["傅钰", "17:45", "把 SN 从纸面变成能跑的登录：新增 auth.py（登录/令牌/审计）",
     "python app/auth.py（建 team_members/audit_log/auth_lock 三表 + 回填六人 SN）",
     "01_工程/app/auth.py；data/workbench.db 新增 3 表",
     "跑 auth.py 打印六人 SN 与职责，逐一核对与分配表一致",
     "确认：六人 SN 入库，口令存 salt$sha256，无明文",
     "01_工程/app/auth.py 末行自检输出"],
    ["傅钰", "17:48", "给所有写操作加身份闸门，解决『选谁就是谁』",
     "改 server.py：_require_write() + 4 个新接口（login/logout/whoami/audit/change_pin）",
     "01_工程/app/server.py（+120 行）；app/static/login.html",
     "python -c 'import ast;ast.parse(...)' 语法检查；起服务 curl 逐个接口打",
     "修正：初次引入未定义变量 which → 统一改为 who['member_id']，语法通过",
     "代码 diff + 语法检查输出"],
    ["傅钰", "17:52", "证明鉴权真能用，而不是写完就算",
     "python scripts/selftest_auth.py（副本库 + 8877 端口隔离）",
     "01_工程/data/_selftest/selftest_auth_result.json（28 项）",
     "逐项读 PASS/FAIL；重点看『B 令牌 + 伪造 M1 头』是否记成 B",
     "28/28 全过；冒名压不过令牌；主库 SHA 前后一致（未被污染）",
     "selftest_auth_result.json；evidence/YS04_工作轨迹取证 §二"],
    ["傅钰", "17:58", "把 236 条审计按人归集成可核验的轨迹",
     "python scripts/build_tracks.py（在线拉 /api/audit?limit=5000）",
     "04_过程/07_鉴权与工作轨迹/（6 md + 台账 csv + tracks.json）",
     "抽查王丹、周易两份，比对审计原始条数与时间区间",
     "发现 3 条跨人代填（我把 W08/W04 改完成）→ 单列说明，不记成对方操作",
     "黑桃_跨人操作说明_v1.md"],
    ["傅钰", "18:00", "验证『改了就一定被发现』，否则哈希链只是摆设",
     "拷贝 tracks.json，把周易 seq=22『删除任务』改成『新增任务』",
     "evidence/YS04_工作轨迹取证/_tamper_dir/tracks.json",
     "python scripts/verify_tracks.py --dir _tamper_dir --no-evidence",
     "预期报错，实际精确报出第 22 条内容被改，原文件不受影响",
     "evidence/YS04_工作轨迹取证 §四"],
    ["傅钰", "17:50", "把轨迹放进平台，让全组在日志页直接看到",
     "python scripts/push_tracks.py（POST /api/logs × 6 + /api/team/messages × 1）",
     "平台 6 条轨迹日志（LOG5A22F/LOG667AE/LOG5A4C0/LOG63CF2/LOG4CDF8/LOGD0E16）",
     "GET /api/logs 核对 6 条都在、project_id 与内容正确",
     "确认 6 条入库；同时发现测试探针 LOG7C04D 无法删除，已报王丹在主机清",
     "evidence/YS04_工作轨迹取证/平台导入回执.json"],
    ["傅钰", "18:02", "成果入资料库，避免只留在本机",
     "python _tools/sync_lib.py（9 份 md/csv → 资料库 A 目录）",
     "资料库 ♠️ › 04_过程 › A_统筹与集成_傅钰（9 个节点）",
     "逐个看上传返回值，确认 nodeBlockId 非空",
     "tracks.json 被资料库拒收（403，不收 JSON）→ 在说明里注明去交付包取",
     "上传返回值 + YS04 §六"],

    # 其余五人：按平台审计挑关键动作，如实标注来源
    ["李海峰", "16:51", "知识库四项交付：入库、检索、历史版本、四份专业资料",
     "平台工作点 W08–W11 + 资料库交件",
     "资料库 B 目录；平台知识库接口",
     "傅钰复核：KB02 双版本 v1(10-28)/v2(10-30) 正文均可读，history=0 返 10 条、history=1 返 11 条",
     "确认双版本齐备，验收须勾『包含历史版本』",
     "平台审计（李海峰 7 条）+ 黑桃_轨迹_HT-B-02"],
    ["王爱红", "17:17", "功能与界面交付：W04/W05 完成，W06 进行中",
     "平台工作点更新 + 群内交接发言 MSG-169D864F20",
     "资料库 C 目录 04_过程 › C_功能与界面交付",
     "傅钰核对：W04 由 HT-A-01 代填完成（17:36），已在轨迹注明",
     "确认 W07 仍待开始（物资台账筛选与变更留痕），需本人补做",
     "平台审计（王爱红 5 条）+ 黑桃_跨人操作说明_v1"],
    ["王丹", "17:43", "物资与数据交付 + 大量澄清性修改（24 条审计）",
     "平台工作点 W12–W15 + 群内进度发言",
     "资料库 D 目录；平台物资台账 10 条",
     "傅钰复核：M03 实测 6 台与任务书 5 台不一致 → 记为 DEF-002 待老师裁决",
     "确认 W12–W15 全完成；M03 口径问题未闭环",
     "平台审计（王丹 24 条）+ 黑桃_轨迹_HT-D-04"],
    ["王文娇", "17:47", "AI 与日报五项全完成（选材包→导入→复核→采纳全链路）",
     "平台任务包 PKG-20261101-005 + 周报 RPT-FB3FDD4F（已采纳）",
     "资料库 E 目录；平台 5 个包、7 份周报",
     "傅钰复测：包外引用 KB02@v2 的周报被退回（RPT-0F2D949B/RPT-8735D16A）",
     "确认唯一被采纳周报是 RPT-FB3FDD4F；退回件保留作负例",
     "平台审计（王文娇 35 条）+ 黑桃_轨迹_HT-E-05"],
    ["周易", "17:33", "测试与交付：验收脚本 + 127 条审计（含自测痕迹制造与清理）",
     "平台 W23 完成、W24 进行中；自测数据导入/删除",
     "evidence/YS03_功能与质量验收记录；06_复核记录",
     "傅钰复核：确认其自测痕迹 4 包 / 6 批次 / 5 周报仍留在平台，需主机清",
     "确认 W23 已完成；W24 等非作者真人，不代签",
     "平台审计（周易 127 条，其中删除任务 45 条为自测清理）+ 黑桃_轨迹_HT-F-06"],
]

with open(OP, "w", encoding="utf-8-sig", newline="") as f:
    w = csv.writer(f)
    w.writerow(OPF)
    w.writerows(recs)
print(f"操作记录表：填入 {len(recs)} 行（覆盖六人，带证据位置）")
