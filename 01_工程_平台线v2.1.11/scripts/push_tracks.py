#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
把六人工作轨迹导入平台（logs）+ 群里发一条公告
维护：傅钰（HT-A-01）｜2026-11-01

背景：平台可写接口只有 POST /api/logs 与 POST /api/team/messages，没有 resources/knowledge 写入，
      也没有项目新建接口（只有 P01/P02）。所以轨迹摘要只能挂 P02，正文留长的放资料库。
"""
import json, os, sys, urllib.request, urllib.error
from datetime import datetime

PROJ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(PROJ)
TRACKS = os.path.join(ROOT, "04_过程", "07_鉴权与工作轨迹", "tracks.json")
HOST = "http://172.16.10.39:8765"
SN_NAME = {"HT-A-01": "傅钰", "HT-B-02": "李海峰", "HT-C-03": "王爱红",
           "HT-D-04": "王丹", "HT-E-05": "王文娇", "HT-F-06": "周易"}
PROJ_ID = "P02"          # 平台只有 P01/P02，没有交付筹备项目，轨迹摘要挂这里并在正文说明


def post(path, body, member="M1"):
    req = urllib.request.Request(HOST + path, data=json.dumps(body).encode("utf-8"),
                                 method="POST")
    req.add_header("Content-Type", "application/json")
    req.add_header("X-WB-Member", member)
    try:
        with urllib.request.urlopen(req, timeout=12) as r:
            return r.status, json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode("utf-8") or "{}")


def main():
    doc = json.load(open(TRACKS, encoding="utf-8"))
    fp = doc["chain_fingerprint"]
    items = doc["items"]
    per = {}
    for it in items:
        sn = it.get("sn") or ""
        if not sn:
            continue
        per.setdefault(sn, []).append(it)

    acts = {}
    for sn, rows in per.items():
        a = {}
        for r in rows:
            a[r["action"]] = a.get(r["action"], 0) + 1
        acts[sn] = "、".join(f"{k}×{v}" for k, v in sorted(a.items(), key=lambda x: -x[1]))

    # 工作点统计
    wp = doc.get("members") or []
    wpn = {m["sn"]: m for m in wp}

    print("=" * 70)
    print("导入六人轨迹到平台（logs）")
    print("=" * 70)
    ok = []
    for sn, _n in SN_NAME.items():
        rows = per.get(sn, [])
        m = wpn.get(sn, {})
        if not rows:
            print(f"  {sn} 跳过（无记录）")
            continue
        seqs = [r["seq"] for r in rows]
        content = (
            f"【轨迹·{sn} {SN_NAME[sn]}】平台操作 {len(rows)} 条"
            f"（{rows[0]['at'][11:19]}–{rows[-1]['at'][11:19]}，轨迹序号 {min(seqs)}–{max(seqs)}）；"
            f"名下工作点 {m.get('wp_total',0)} 项、已完成 {m.get('wp_done',0)} 项；"
            f"动作分布：{acts[sn]}。"
            f"本条为取证登记：本人完整轨迹见 04_过程/07_鉴权与工作轨迹/黑桃_轨迹_{sn}_{SN_NAME[sn]}.md，"
            f"交付物 SHA-256 已固化，整链指纹 {fp[:16]}…（校验：python 01_工程/scripts/verify_tracks.py）。"
            f"说明：平台暂无交付筹备项目（仅 P01/P02），轨迹摘要暂挂 P02，正文以资料库「黑桃A组」为准。"
        )
        c, b = post("/api/logs", {"date": datetime.now().strftime("%Y-%m-%d"),
                                  "project_id": PROJ_ID, "content": content,
                                  "evidence_id": f"07_鉴权与工作轨迹/黑桃_轨迹_{sn}_{SN_NAME[sn]}.md",
                                  "status": "已完成"})
        lid = (b or {}).get("log_id", "")
        print(f"  {sn} {SN_NAME[sn]:4s} → HTTP {c}  {lid}")
        ok.append((sn, lid))

    print(f"\n共导入 {len(ok)} 条")

    # ---- 群公告 ----
    text = (
        "【鉴权与工作轨迹·全组】六人 SN 已落地，每人一份可核验的工作轨迹已生成。\n"
        "\n"
        "一、SN 与初始口令（首次登录必须改，改完群里回一句，我登记）\n"
        "  HT-A-01 傅钰 HTA1101｜HT-B-02 李海峰 HTB1102｜HT-C-03 王爱红 HTC1103\n"
        "  HT-D-04 王丹 HTD1104｜HT-E-05 王文娇 HTE1105｜HT-F-06 周易 HTF1106\n"
        "\n"
        "二、鉴权已实现并自测通过 28/28（登录、令牌、冒名拦截、锁定、改密、主库保护）。\n"
        "关键一条：拿 B 的令牌再伪造 M1 请求头，审计仍记 B —— 冒名压不过令牌。\n"
        "\n"
        "三、每人轨迹在 04_过程/07_鉴权与工作轨迹/，含：名下工作点、平台操作时间线、\n"
        "交付物 SHA-256、以及'能证明什么/不能证明什么'。整链 227 条，指纹 "
        + fp[:16] + "…\n"
        "任何人可自己验：python 01_工程/scripts/verify_tracks.py\n"
        "我做过篡改测试：把周易一条'删除任务'改成'新增任务'，链立刻断并定位到第 22 条。\n"
        "\n"
        "四、必须说的一件事：审计里有 3 条跨人代填（都是我把别人的工作点改完成的 W08、W04×2）。\n"
        "我已在两人轨迹里注明'本人承担、他人代填'，不记成他们的平台操作，也不记成我的工作量。\n"
        "从这一刻起，谁的工作点谁自己改；确需代填的群里说一句再改。\n"
        "\n"
        "五、要王丹配合两件事：\n"
        "  1) 我在测日志写入时留了一条探针 LOG7C04D（内容 __PROBE__），平台无删除接口，请你在主机清掉；\n"
        "  2) 鉴权改造要在你主机上部署（server.py + 新增 auth.py + 前端登录框），我把补丁和步骤发你，\n"
        "     合并窗口二之前不动，你说了算。\n"
        "\n"
        "六、结论口径：现在轨迹是 L3（时间线+工作点+文件指纹都对得上），鉴权部署后升 L4。\n"
        "取证记录：evidence/YS04_工作轨迹取证/YS04_工作轨迹取证记录.md"
    )
    c, b = post("/api/team/messages", {"text": text, "kind": "进度",
                                       "ref": "#W03"})
    print(f"群公告 → HTTP {c}  {json.dumps(b, ensure_ascii=False)[:120]}")

    # 落一份导入回执
    out = os.path.join(ROOT, "evidence", "YS04_工作轨迹取证", "平台导入回执.json")
    json.dump({"at": datetime.now().strftime("%Y-%m-%dT%H:%M:%S+08:00"),
               "logs": [{"sn": s, "log_id": l} for s, l in ok],
               "message": b, "chain_fingerprint": fp},
              open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"回执：{out}")


if __name__ == "__main__":
    main()
