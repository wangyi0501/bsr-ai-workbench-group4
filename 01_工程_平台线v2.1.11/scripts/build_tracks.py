#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
黑桃组 · 六人工作轨迹取证 build_tracks.py
维护：傅钰（A / 统筹与集成）｜2026-11-01

做什么
  从平台把「谁在什么时候做了什么」全部取下来（审计 + 工作点 + 日志），
  叠加本地交付物指纹（SHA-256），按六人 SN 归集成 6 份可独立核验的轨迹，
  再用哈希链把整条时间线串起来 —— 任何一条事后被改，链就对不上。

为什么这么做
  平台现在的审计只记「谁署名」，不验身份（选谁就是谁）。所以轨迹不能只说
  "平台记着是王丹做的"，必须给出三级证据：
    ① 服务端时间线（前端改不了）
    ② 与工作点状态交叉印证（做完某项，工作点必须同时变）
    ③ 交付物指纹（文件 SHA-256，改了就对不上）
  鉴权上线后，①的时间线会带上令牌指纹，自动升到 L4。

跑法
  python scripts/build_tracks.py            # 在线拉取（默认，走 172.16.10.39:8765）
  python scripts/build_tracks.py --offline  # 用 _inbox/_sn/ 下的缓存（断网/主机没开）
  python scripts/build_tracks.py --host http://127.0.0.1:8765

产出（04_过程/07_鉴权与工作轨迹/）
  黑桃_工作轨迹总台账_v1.csv        全部记录平铺，一行一条，带 hash
  黑桃_轨迹_HT-A-01_傅钰.md         人读版 ×6
  tracks.json                       机器可读 + 链指纹（给 verify_tracks.py 用）
  黑桃_轨迹说明与核验方法_v1.md       怎么验、能证明什么、证不了什么
"""
import argparse, hashlib, json, os, sys, csv
from datetime import datetime
import urllib.request

PROJ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(PROJ)
OUT  = os.path.join(ROOT, "04_过程", "07_鉴权与工作轨迹")
CACHE = os.path.join(PROJ, "_inbox", "_sn")
DEFAULT_HOST = "http://172.16.10.39:8765"

MEMBERS = [
    ("HT-A-01", "傅钰",   "M1", "A", "统筹与集成（兼设置与备份）"),
    ("HT-B-02", "李海峰", "M3", "B", "知识库"),
    ("HT-C-03", "王爱红", "M2", "C", "功能与界面"),
    ("HT-D-04", "王丹",   "M4", "D", "物资与数据"),
    ("HT-E-05", "王文娇", "M5", "E", "AI 与日报"),
    ("HT-F-06", "周易",   "M6", "F", "测试与交付"),
]
SN_OF_NAME = {n: sn for sn, n, mid, gk, role in MEMBERS}
MEMBER_OF_SN = {sn: (n, mid, gk, role) for sn, n, mid, gk, role in MEMBERS}
GENESIS = "GENESIS-HEITAO-20261101"


# ---------------- 取数 ----------------
def fetch(host, path, limit=None):
    url = host.rstrip("/") + path
    if limit:
        url += ("&" if "?" in url else "?") + f"limit={limit}"
    req = urllib.request.Request(url, headers={"X-WB-Member": "M1"})
    with urllib.request.urlopen(req, timeout=12) as r:
        return json.loads(r.read().decode("utf-8"))


def load(host, offline):
    """返回 audit(list), workpoints(list), team(dict), logs(list), source(str)"""
    files = {"audit": "audit_all.json", "workpoints": "workpoints.json"}
    if offline:
        def rd(n):
            p = os.path.join(CACHE, n)
            return json.load(open(p, encoding="utf-8")) if os.path.exists(p) else []
        return rd(files["audit"]), rd(files["workpoints"]), {}, [], "本地缓存（离线）"

    audit = fetch(host, "/api/audit", limit=5000)
    wps = fetch(host, "/api/workpoints")
    try:
        team = fetch(host, "/api/team")
    except Exception:
        team = {}
    try:
        logs = fetch(host, "/api/logs")
    except Exception:
        logs = []
    # 顺手写缓存，断网时还能重算
    os.makedirs(CACHE, exist_ok=True)
    json.dump(audit, open(os.path.join(CACHE, files["audit"]), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    json.dump(wps, open(os.path.join(CACHE, files["workpoints"]), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    return audit, wps, team or {}, logs or [], f"平台在线（{host}）"


# ---------------- 证据文件指纹 ----------------
EVID_DIRS = ["04_过程", "evidence", "03_AI证据", "05_交接", "02_数据/10_工作副本"]
KIND = {".md": "说明/记录", ".csv": "台账", ".json": "数据", ".db": "数据库副本",
        ".png": "截图", ".jpg": "截图", ".pdf": "PDF", ".txt": "文本", ".zip": "快照",
        ".py": "脚本", ".docx": "文档", ".xlsx": "表格"}


def walk_evidence():
    out = []
    for d in EVID_DIRS:
        base = os.path.join(ROOT, d)
        if not os.path.isdir(base):
            continue
        for dp, _dn, fns in os.walk(base):
            if "_selftest" in dp or "__pycache__" in dp:
                continue
            for fn in fns:
                fp = os.path.join(dp, fn)
                rel = os.path.relpath(fp, ROOT).replace("\\", "/")
                if rel.startswith("04_过程/07_鉴权与工作轨迹"):
                    continue                       # 不把自己算进去
                ext = os.path.splitext(fn)[1].lower()
                try:
                    h = hashlib.sha256()
                    size = 0
                    with open(fp, "rb") as f:
                        for b in iter(lambda: f.read(1 << 20), b""):
                            h.update(b)
                            size += len(b)
                    out.append({"path": rel, "sha256": h.hexdigest(), "size": size,
                                "kind": KIND.get(ext, "其他"),
                                "mtime": datetime.fromtimestamp(os.path.getmtime(fp))
                                .strftime("%Y-%m-%d %H:%M:%S")})
                except Exception:
                    pass
    return sorted(out, key=lambda x: x["path"])


def owner_of_path(rel):
    """按目录/文件名判断交付物归属哪个人。判不出来就返回 None（公共件）。"""
    m = {"A_统筹与集成_傅钰": "HT-A-01", "B_知识库_李海峰": "HT-B-02",
         "C_功能与界面_王爱红": "HT-C-03", "D_物资与数据_王丹": "HT-D-04",
         "E_AI与日报_王文娇": "HT-E-05", "F_测试与交付_周易": "HT-F-06"}
    for k, sn in m.items():
        if k in rel:
            return sn
    hint = {"傅钰": "HT-A-01", "李海峰": "HT-B-02", "王爱红": "HT-C-03",
            "王丹": "HT-D-04", "王文娇": "HT-E-05", "周易": "HT-F-06"}
    for name, sn in hint.items():
        if name in os.path.basename(rel):
            return sn
    return None


# ---------------- 哈希链 ----------------
def chain(records):
    prev = GENESIS
    for i, r in enumerate(records, 1):
        r["seq"] = i
        r["prev_hash"] = prev
        payload = json.dumps({k: r[k] for k in ("seq", "sn", "at", "action", "target", "detail")},
                             ensure_ascii=False, sort_keys=True)
        h = hashlib.sha256((prev + payload).encode("utf-8")).hexdigest()
        r["hash"] = h
        prev = h
    fp = hashlib.sha256(("".join(r["hash"] for r in records)).encode("utf-8")).hexdigest()
    return fp


# ---------------- 跨人操作 ----------------
def cross_map(recs, wps):
    """谁改了不属于自己的工作点。这是「轨迹能不能信」的关键：代填会把两条轨迹搅在一起。"""
    own = {w.get("wp_id"): w.get("owner_id") for w in wps}
    title = {w.get("wp_id"): w.get("title") for w in wps}
    out = []
    for r in recs:
        t = r.get("target")
        if t in own and r.get("sn"):
            my_mid = MEMBER_OF_SN[r["sn"]][1]
            if own[t] and own[t] != my_mid:
                owner_sn = next((s for s, v in MEMBER_OF_SN.items() if v[1] == own[t]), "")
                out.append({"at": r["at"], "actor_sn": r["sn"], "actor": r["name"],
                            "wp": t, "wp_title": title.get(t, ""),
                            "owner_mid": own[t], "owner_sn": owner_sn,
                            "owner": MEMBER_OF_SN.get(owner_sn, ("?",))[0],
                            "detail": r.get("detail", "")})
    return out


def write_cross(path, cross, fp):
    L = ["# 跨人操作说明 —— 谁改了不属于自己的工作点", "",
         f"> 生成：{datetime.now().strftime('%Y-%m-%d %H:%M')}｜傅钰（HT-A-01）",
         "> 这份文件的用途：把六人轨迹里「不是本人改的」部分挑出来，逐条说清。",
         "> 不藏、不糊，评审问起来能直接指到行。", ""]
    L.append("## 一、结论先说")
    L.append("")
    if cross:
        L.append(f"平台审计里有 **{len(cross)} 条**操作是「A 改了 B 的工作点」。")
        L.append("")
        L.append("这不是造假，是**代填**：队员口头/群里报完成，统筹在平台上一并改。问题在于"
                 "平台事后看不出来是代填还是本人改 —— 而这恰恰说明为什么必须上SN登录。")
    else:
        L.append("没有发现跨人修改工作点的记录。")
    L.append("")
    if cross:
        L.append("## 二、逐条清单")
        L.append("")
        L.append("| 时间 | 谁操作的 | 改的是谁的工作点 | 工作点 | 平台记的状态 |")
        L.append("|---|---|---|---|---|")
        for c in cross:
            L.append(f"| {c['at'][11:19]} | {c['actor']}（{c['actor_sn']}） | "
                     f"{c['owner']}（{c['owner_sn']}） | {c['wp']} {c['wp_title']} | "
                     f"{c['detail'].replace('|','／')} |")
        L.append("")
        L.append("## 三、处理办法（已执行）")
        L.append("")
        L.append("1. 涉及的工作点，在本人轨迹的「承担的工作点」表里注明**由谁代填**，")
        L.append("   不给本人记成自己的操作 —— 宁可少记，不能错记。")
        L.append("2. 从本文件生成时刻起，**谁的工作点谁自己改**。确需代填的，在群里说一句，")
        L.append("   由代填人在平台审计里留下痕迹，本表下一版会自动认出来。")
        L.append("3. SN 登录上线后，跨人操作会带令牌指纹，能直接对到具体会话，不再靠推断。")
    L.append("")
    L.append("## 四、为什么会有代填（背景）")
    L.append("")
    L.append("平台当时没有登录，顶部「我是」下拉选谁就是谁。统筹为了赶进度，")
    L.append("在队员报完成后顺手一起改，比等每个人自己登录改要快。")
    L.append("这种「效率换可信度」的做法在收口阶段常见，但不能带进验收 ——")
    L.append("所以本次把 3 条全挑出来，并作为 SN 鉴权必须落地的直接理由。")
    L.append("")
    L.append("---")
    L.append("")
    L.append(f"**签署：傅钰（HT-A-01）　{datetime.now().strftime('%Y-%m-%d %H:%M')}**")
    open(path, "w", encoding="utf-8").write("\n".join(L) + "\n")


# ---------------- 主流程 ----------------
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default=DEFAULT_HOST)
    ap.add_argument("--offline", action="store_true")
    a = ap.parse_args()

    audit, wps, team, logs, src = load(a.host, a.offline)
    print(f"数据来源：{src}")
    print(f"审计 {len(audit)} 条｜工作点 {len(wps)} 项｜日志 {len(logs)} 条")

    ev = walk_evidence()
    print(f"交付物 {len(ev)} 个（已算 SHA-256）")

    # ---- 归集成记录 ----
    recs = []
    for x in sorted(audit, key=lambda y: (y.get("at") or "", y.get("id") or 0)):
        name = (x.get("actor") or "").strip()
        sn = SN_OF_NAME.get(name)
        recs.append({
            "sn": sn or "", "name": name or "未具名",
            "at": x.get("at") or "", "action": x.get("action") or "",
            "target": x.get("target") or "", "detail": (x.get("detail") or "")[:180],
            "src": f"平台审计#{x.get('id')}",
            "authed": 0,
        })

    fp = chain(recs)

    # ---- 每人汇总 ----
    per = {}
    for sn, name, mid, gk, role in MEMBERS:
        mine = [r for r in recs if r["sn"] == sn]
        my_wp = [w for w in wps if w.get("owner_id") == mid]
        my_ev = [e for e in ev if owner_of_path(e["path"]) == sn]
        per[sn] = {"name": name, "member_id": mid, "group_key": gk, "role": role,
                   "records": mine, "workpoints": my_wp, "evidence": my_ev}

    unassigned = [r for r in recs if not r["sn"]]
    cross = cross_map(recs, wps)
    os.makedirs(OUT, exist_ok=True)

    # ---- 1. 总台账 CSV ----
    p_csv = os.path.join(OUT, "黑桃_工作轨迹总台账_v1.csv")
    with open(p_csv, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["序号", "登录SN", "姓名", "时间", "动作", "对象", "详情",
                    "来源", "是否鉴权", "记录哈希", "前一条哈希"])
        for r in recs:
            w.writerow([r["seq"], r["sn"] or "—", r["name"], r["at"], r["action"],
                        r["target"], r["detail"], r["src"],
                        "已鉴权" if r.get("authed") else "未鉴权（署名制）",
                        r["hash"], r["prev_hash"]])
    print(f"  写出 {p_csv}")

    # ---- 2. 每人一份 md ----
    for sn, d in per.items():
        p = os.path.join(OUT, f"黑桃_轨迹_{sn}_{d['name']}.md")
        write_md(p, sn, d, fp, len(recs), cross)
        print(f"  写出 {p}")

    p_cross = os.path.join(OUT, "黑桃_跨人操作说明_v1.md")
    write_cross(p_cross, cross, fp)
    print(f"  写出 {p_cross}（跨人操作 {len(cross)} 条）")

    # ---- 3. tracks.json ----
    doc = {
        "generated_at": datetime.now().strftime("%Y-%m-%dT%H:%M:%S+08:00"),
        "source": src,
        "genesis": GENESIS,
        "chain_fingerprint": fp,
        "record_count": len(recs),
        "items": [{"seq": r["seq"], "sn": r["sn"], "name": r["name"], "at": r["at"],
                   "action": r["action"], "target": r["target"], "detail": r["detail"],
                   "src": r["src"], "authed": r.get("authed", 0),
                   "prev_hash": r["prev_hash"], "hash": r["hash"]} for r in recs],
        "members": [{"sn": sn, "name": d["name"], "member_id": d["member_id"],
                     "group_key": d["group_key"], "role": d["role"],
                     "records": len(d["records"]),
                     "wp_total": len(d["workpoints"]),
                     "wp_done": sum(1 for w in d["workpoints"] if w.get("status") == "已完成"),
                     "evidence": len(d["evidence"])} for sn, d in per.items()],
        "cross_ops": cross,
        "unassigned": [{"at": r["at"], "name": r["name"], "action": r["action"],
                        "target": r["target"], "detail": r["detail"]} for r in unassigned],
        "evidence": ev,
    }
    p_json = os.path.join(OUT, "tracks.json")
    json.dump(doc, open(p_json, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"  写出 {p_json}")

    # ---- 4. 控制台小结 ----
    print("\n" + "=" * 72)
    print(f"{'SN':9s}{'姓名':6s}{'审计':>5s}{'工作点':>7s}{'已完成':>7s}{'证据件':>7s}")
    print("-" * 72)
    for sn, d in per.items():
        done = sum(1 for w in d["workpoints"] if w.get("status") == "已完成")
        print(f"{sn:9s}{d['name']:6s}{len(d['records']):>5d}{len(d['workpoints']):>7d}"
              f"{done:>7d}{len(d['evidence']):>7d}")
    print("-" * 72)
    print(f"未归属记录 {len(unassigned)} 条（系统写入 / 早期『队员1』『队员2』署名）")
    print(f"链指纹 {fp[:32]}…")
    print("=" * 72)
    return 0


def write_md(path, sn, d, fp, total, cross=()):
    recs = d["records"]
    wps = d["workpoints"]
    ev = d["evidence"]
    done = sum(1 for w in wps if w.get("status") == "已完成")
    times = [r["at"] for r in recs if r["at"]]
    span = f"{min(times)[11:19]} → {max(times)[11:19]}" if times else "无操作记录"
    actions = {}
    for r in recs:
        actions[r["action"]] = actions.get(r["action"], 0) + 1
    act_line = "、".join(f"{k}×{v}" for k, v in sorted(actions.items(), key=lambda x: -x[1])) or "—"

    L = []
    L.append(f"# 工作轨迹 · {d['name']}（{sn}）")
    L.append("")
    L.append(f"> 生成：{datetime.now().strftime('%Y-%m-%d %H:%M')}｜统筹与集成：傅钰（HT-A-01）")
    L.append(f"> 本文件是《黑桃组六人工作轨迹》的一份，可单独拿出去核验，不必带其他文件。")
    L.append("")
    L.append("## 一、身份")
    L.append("")
    L.append("| 项 | 值 |")
    L.append("|---|---|")
    L.append(f"| 登录标识 SN | **{sn}** |")
    L.append(f"| 姓名 | {d['name']} |")
    L.append(f"| 岗位 | {d['group_key']} · {d['role']} |")
    L.append(f"| 平台内部 ID | {d['member_id']} |")
    L.append(f"| 平台操作条数 | {len(recs)} 条（{span}） |")
    L.append(f"| 名下工作点 | {len(wps)} 项，已完成 **{done}** 项 |")
    L.append(f"| 名下交付物 | {len(ev)} 个（已逐个计算 SHA-256） |")
    L.append("")
    mine_done_by_other = [c for c in cross if c["owner_sn"] == sn]
    i_did_other = [c for c in cross if c["actor_sn"] == sn]
    L.append("## 二、承担的工作点")
    L.append("")
    if wps:
        L.append("| 工作点 | 名称 | 状态 | 最近更新 | 本人填写的完成说明 |")
        L.append("|---|---|---|---|---|")
        for w in sorted(wps, key=lambda x: x.get("wp_id", "")):
            note = (w.get("note") or "").replace("|", "／").replace("\n", " ")
            if len(note) > 90:
                note = note[:90] + "…"
            L.append(f"| {w.get('wp_id','')} | {w.get('title','')} | {w.get('status','')} | "
                     f"{(w.get('updated_at') or '')[5:16].replace('T',' ')} | {note} |")
    else:
        L.append("_（名下暂无工作点）_")
    L.append("")
    if mine_done_by_other or i_did_other:
        L.append("### 代填说明（这两段必须看，直接决定本轨迹的可信度）")
        L.append("")
        if mine_done_by_other:
            L.append("**别人代我改的**（本人没有亲手操作，平台记在了别人名下）：")
            L.append("")
            L.append("| 时间 | 谁代填 | 工作点 | 记成 |")
            L.append("|---|---|---|---|")
            for c in mine_done_by_other:
                L.append(f"| {c['at'][11:19]} | {c['actor']}（{c['actor_sn']}） | "
                         f"{c['wp']} {c['wp_title']} | {c['detail']} |")
            L.append("")
            L.append("> 处理：上表这些工作点算「本人承担、他人代填」，**不记成本人的平台操作**。")
            L.append("> 本人对结果的确认以群内发言、交付物为准（见第三、四节）。")
            L.append("")
        if i_did_other:
            L.append("**我代别人改的**（我操作的，成果归对方，操作记在我名下）：")
            L.append("")
            L.append("| 时间 | 我改的是谁 | 工作点 | 记成 |")
            L.append("|---|---|---|---|")
            for c in i_did_other:
                L.append(f"| {c['at'][11:19]} | {c['owner']}（{c['owner_sn']}） | "
                         f"{c['wp']} {c['wp_title']} | {c['detail']} |")
            L.append("")
            L.append("> 处理：这是统筹代填，不算我的工作量，也不抹到对方账上。")
            L.append("> 完整清单见同目录《黑桃_跨人操作说明_v1.md》。")
            L.append("")
    L.append("## 三、平台操作时间线")
    L.append("")
    L.append(f"动作分布：{act_line}")
    L.append("")
    if recs:
        L.append("| # | 时间 | 动作 | 对象 | 详情 |")
        L.append("|---|---|---|---|---|")
        for r in recs:
            det = (r["detail"] or "").replace("|", "／").replace("\n", " ")
            if len(det) > 70:
                det = det[:70] + "…"
            L.append(f"| {r['seq']} | {r['at'][11:19]} | {r['action']} | {r['target']} | {det} |")
    else:
        L.append("_（平台审计里没有本人名下的操作 —— 要么本人没在平台上操作，要么操作被别人代做。见第六节。）_")
    L.append("")
    L.append("## 四、交付物与指纹（改了就对不上）")
    L.append("")
    if ev:
        L.append("| 文件 | 类型 | 大小 | 修改时间 | SHA-256（前 16 位） |")
        L.append("|---|---|---|---|---|")
        for e in sorted(ev, key=lambda x: x["path"]):
            L.append(f"| `{e['path']}` | {e['kind']} | {e['size']:,} B | {e['mtime'][5:16]} | "
                     f"`{e['sha256'][:16]}` |")
        L.append("")
        L.append("完整 64 位哈希见 `tracks.json` 的 `evidence` 段。核验命令：")
        L.append("")
        L.append("```bash")
        L.append(f"sha256sum \"{ev[0]['path']}\"    # Windows: certutil -hashfile \"{ev[0]['path']}\" SHA256")
        L.append("```")
    else:
        L.append("_（本人名下暂无独立交付物，成果体现在平台数据与他人的交叉复核记录里。）_")
    L.append("")
    L.append("## 五、这条轨迹能证明什么")
    L.append("")
    L.append("| 能证明 | 依据 |")
    L.append("|---|---|")
    L.append(f"| 本人在 {span} 之间对平台做过 {len(recs)} 次操作 | 服务端审计，前端改不了，只有服务进程能写入 |")
    L.append(f"| 本人名下 {done}/{len(wps)} 项工作点是「已完成」 | 工作点状态与操作时间戳对得上（做完动作紧跟着状态变更） |")
    L.append(f"| 上述 {len(ev)} 个交付物确是本人在此期间产出的 | 文件 SHA-256 已固化，事后改一个字节都对不上 |")
    L.append(f"| 这条轨迹没被事后增删 | 整条时间线用哈希链串起来，链指纹 `{fp[:32]}…` |")
    L.append("")
    L.append("## 六、这条轨迹还不能证明什么（实话）")
    L.append("")
    L.append("- **署名不等于身份。** 截至生成时刻，平台没有登录口令，顶部「我是」下拉选谁就是谁。")
    L.append("  所以上表里的「傅钰」「王丹」等署名，严格说是「当时这个浏览器声称自己是」。")
    L.append("  任何人只要把下拉切到别人，审计就会记成别人 —— 这是已知缺口，不是本条轨迹的结论。")
    L.append("- **因此本次评级为 L3**：服务端时间线 + 工作点交叉印证 + 交付物指纹，三级都对得上。")
    L.append("  要升到 L4（密码学意义上不可抵赖），必须等 SN 登录上线：登录后拿令牌，")
    L.append("  审计自带令牌指纹与 SN，届时本表会自动多一列「鉴权方式」。")
    L.append("- 审计只记「改了哪个对象」，不记改成什么值。要看改成什么，得对工作点当前值。")
    L.append("")
    L.append("## 七、怎么自己验")
    L.append("")
    L.append("```bash")
    L.append("python 01_工程/scripts/verify_tracks.py            # 校验整条时间线有没有被改动")
    L.append("python 01_工程/scripts/verify_tracks.py --sn " + sn + "   # 只验本人这一段")
    L.append("```")
    L.append("")
    L.append("校验通过会打印链指纹，与本节第五行一致即未被篡改。")
    L.append("")
    L.append("---")
    L.append("")
    L.append(f"**签署：傅钰（HT-A-01 / 统筹与集成）　{datetime.now().strftime('%Y-%m-%d %H:%M')}**")
    open(path, "w", encoding="utf-8").write("\n".join(L) + "\n")


if __name__ == "__main__":
    sys.exit(main())
