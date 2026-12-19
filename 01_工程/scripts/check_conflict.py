#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
黑桃组 · 合并前冲突预检  check_conflict.py
================================================================
为什么有这个脚本：
  六个人并行改，冲突不会在写的时候暴露，只在合并那一刻爆。
  所以把"合并时才发现"提前到"交件前 10 分钟"。

交件规则（所有人照做，30 秒）：
  1) 只把自己的文件放进  01_工程/_inbox/<你的姓>/ 
  2) 运行  python scripts/check_conflict.py --who 李海峰
  3) 看到「可以交件」才发群；看到 BLOCK 自己先改，别把问题留给合并窗口

检查项：
  C1 端口/地址硬编码      前端写死 8080/8765/localhost:端口 → 换机必翻车
  C2 文件归属越界          改了别人的文件，或往公共文件伸手
  C3 import/export 不匹配  路由登记了但视图没导出（整页白屏的直接原因）
  C4 调用不存在的接口      前端喊了一个服务端没有的 /api/xxx
  C5 使用不存在的表        前端 table=xxx 对不上 schema 的 12 张表
  C6 路由与导航不一致      ROUTES 的 key 与左侧导航 href 对不上
  C7 样式类缺失/覆盖       用了 style.css 没定义的类；或要改公共样式
  C8 数据库文件多处存放    出现第二份 workbench.db，合并必丢数据
  C9 时间戳超前            文档写了还没到的时间（答辩现场会被追问）

用法：
  python scripts/check_conflict.py                 # 预检：工程现状 + 全部收件箱
  python scripts/check_conflict.py --who 王爱红     # 只看某人交件是否可合并
  python scripts/check_conflict.py --report        # 另存 Markdown 报告
退出码：0 可以交件 ／ 1 有 BLOCK，先改再交
================================================================
"""
import argparse
import os
import re
import sys
from datetime import datetime, timedelta

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # 01_工程/
STATIC = os.path.join(ROOT, "app", "static")
VIEWS = os.path.join(STATIC, "js", "views")
INBOX = os.path.join(ROOT, "_inbox")
SERVER = os.path.join(ROOT, "app", "server.py")
SCHEMA = os.path.join(ROOT, "contract", "schema_v1.0.sql")
STYLE = os.path.join(STATIC, "style.css")
ROUTER = os.path.join(STATIC, "js", "router.js")
INDEX = os.path.join(STATIC, "index.html")

# ---------- 分工表 v1.2 的文件归属（改这里等于改分工，需傅钰确认）----------
OWNER = {
    "dashboard.js": "王爱红", "tasks.js": "王爱红", "projects.js": "王爱红",
    "kb.js": "李海峰",
    "materials.js": "王丹", "importer.js": "王丹",
    "logs.js": "王文娇", "report.js": "王文娇",
    "settings.js": "傅钰",
}
PUBLIC = {                      # 只有傅钰能改，别人碰 = BLOCK
    "core.js": "傅钰", "router.js": "傅钰",
    "store.py": "傅钰", "server.py": "傅钰",
    "style.css": "傅钰", "index.html": "傅钰",
}
TABLE_ALLOW = {"projects", "tasks", "logs", "resources", "materials", "material_history",
               "members", "knowledge", "import_batches", "report_packs", "reports", "app_meta"}

results = []   # (level, code, who, msg, hint)


def add(level, code, who, msg, hint=""):
    results.append(dict(level=level, code=code, who=who or "-", msg=msg, hint=hint))


def read(p):
    try:
        with open(p, "r", encoding="utf-8", errors="replace") as f:
            return f.read()
    except Exception:
        return ""


def owner_of(fname):
    if fname in OWNER:
        return OWNER[fname]
    if fname in PUBLIC:
        return PUBLIC[fname]
    return None


def collect(who=None):
    """收集待检查文件：工程现有文件 + 收件箱（收件箱优先，模拟合并后状态）"""
    files = {}
    for d, tag in ((VIEWS, "views"), (os.path.join(STATIC, "js"), "js"), (STATIC, "static")):
        if not os.path.isdir(d):
            continue
        for fn in os.listdir(d):
            if fn.endswith((".js", ".css", ".html")) and os.path.isfile(os.path.join(d, fn)):
                files[fn] = dict(path=os.path.join(d, fn), src="工程", who=owner_of(fn), tag=tag)
    # 收件箱覆盖同名文件
    if os.path.isdir(INBOX):
        for person in os.listdir(INBOX):
            pdir = os.path.join(INBOX, person)
            if not os.path.isdir(pdir):
                continue
            if who and person != who:
                continue
            for fn in os.listdir(pdir):
                if fn.endswith((".js", ".css", ".html", ".md")):
                    files[fn] = dict(path=os.path.join(pdir, fn), src="收件箱:" + person,
                                     who=person, tag="inbox")
    return files


def dirs_all(person_dirs):
    return person_dirs


# ---------------- C1 端口/地址硬编码 ----------------
ADDR_RE = re.compile(r"(?:localhost|127\.0\.0\.1|192\.168\.\d{1,3}\.\d{1,3}|0\.0\.0\.0):(\d{2,5})")
BARE_PORT_RE = re.compile(r"[\"']:(\d{4})[\"']|https?://[^\"'\s]*:(8765|8766|8080)")


def c1_port(files):
    for fn, info in files.items():
        if not fn.endswith((".js", ".html")):
            continue
        txt = read(info["path"])
        for m in ADDR_RE.finditer(txt):
            port = m.group(1)
            if info["tag"] in ("views", "inbox") or fn == "index.html":
                add("BLOCK", "C1", info["who"],
                    f"{fn} 写死了地址 {m.group(0)}",
                    "前端一律用相对路径 fetch('/api/xxx')；端口由服务端打印，界面不许出现端口号")
                break
        if info["tag"] == "inbox" and fn.endswith(".md") and ADDR_RE.search(txt):
            add("WARN", "C1", info["who"], f"{fn}（文档）出现带端口的地址",
                "文档里写地址请注明「以终端打印为准」，避免背端口")


# ---------------- C2 文件归属越界 ----------------
def c2_owner(files):
    for fn, info in files.items():
        if info["tag"] != "inbox":
            continue
        base = os.path.basename(fn)
        if base in PUBLIC:
            add("BLOCK", "C2", info["who"],
                f"往公共文件 {base} 伸手了（公共文件只有傅钰能改）",
                "把你的改动写进自己的 views 文件；确需改公共文件，先发群里说，由傅钰在合并窗口统一改")
            continue
        own = OWNER.get(base)
        if own and own != info["who"]:
            add("BLOCK", "C2", info["who"],
                f"{base} 归 {own}，不该由你提交",
                "只交自己那一列的文件；要联动别人，走群消息而不是直接改")
        # 文件头维护人自述与提交人不一致
        head = "\n".join(read(info["path"]).splitlines()[:8])
        m = re.search(r"维护[:：]\s*([\u4e00-\u9fa5]{2,4})", head)
        if m and m.group(1) != info["who"]:
            add("WARN", "C2", info["who"],
                f"{base} 文件头写「维护：{m.group(1)}」，但你以 {info['who']} 身份提交",
                "把文件头改成自己的名字，否则合并后追溯不到责任人")


# ---------------- C3 import / export 匹配 ----------------
def c3_import(files):
    if "router.js" not in files:
        return
    rtxt = read(ROUTER)
    imports = dict(re.findall(r"import\s*\{\s*(\w+)\s*\}\s*from\s*['\"]\./views/([\w.-]+\.js)['\"]", rtxt))
    if not imports:
        imports = {m[1]: m[0] for m in
                   re.findall(r"from\s*['\"]\./views/([\w.-]+\.js)['\"]|import\s*\{\s*(\w+)\s*\}", rtxt)}
    for fn, sym in [(v, k) for k, v in imports.items()]:
        f = files.get(fn)
        if not f:
            add("BLOCK", "C3", "傅钰", f"router.js 引用了 {fn}，但文件不存在",
                "缺文件时整站白屏，必须补齐或在 router.js 里先注释掉这行")
            continue
        txt = read(f["path"])
        has = re.search(r"export\s+(?:async\s+)?function\s+" + re.escape(sym) + r"\b", txt) or \
              re.search(r"export\s*\{[^}]*\b" + re.escape(sym) + r"\b", txt) or \
              re.search(r"export\s+(?:const|let)\s+" + re.escape(sym) + r"\b", txt)
        if not has:
            add("BLOCK", "C3", f.get("who") or f["who"],
                f"{fn} 没有导出 {sym}（router.js 需要它）",
                f"文件末尾加 export {{ {sym} }}，或按 router.js 的函数名改名")


# ---------------- C4 前端调用了不存在的接口 ----------------
API_WHITELIST = {"/ping", "/overview", "/list", "/get", "/verify", "/backups", "/counts",
                 "/settings", "/upsert", "/remove", "/query", "/backup", "/drill", "/clean_demo"}


def c4_api(files):
    pat = re.compile(r"API\.(?:get|post)\(\s*['\"]([^'\"]+)['\"]")
    for fn, info in files.items():
        if not fn.endswith(".js") or info["tag"] not in ("views", "inbox"):
            continue
        for p in set(pat.findall(read(info["path"]))):
            seg = "/" + p.lstrip("/").split("?")[0].strip("/")
            if seg not in API_WHITELIST:
                add("BLOCK", "C4", info["who"], f"{fn} 调用了不存在的接口 {seg}",
                    "可用接口见 contract/interface_v1.0.md；需要新接口找傅钰加，不要自己编")


# ---------------- C5 使用了不存在的表 ----------------
def c5_table(files):
    pat = re.compile(r"table\s*[=:]\s*['\"]([a-z_]+)['\"]")
    for fn, info in files.items():
        if not fn.endswith(".js"):
            continue
        for t in set(pat.findall(read(info["path"]))):
            if t not in TABLE_ALLOW:
                add("BLOCK", "C5", info["who"], f"{fn} 用了不存在的表 {t}",
                    "12 张表见 contract/fields_v1.0.md；表名写错接口会返回「未知表」")


# ---------------- C6 路由与导航 ----------------
def c6_route(files):
    if not os.path.isfile(ROUTER) or not os.path.isfile(INDEX):
        return
    keys = set(re.findall(r"^\s{2}(\w+)\s*:\s*\{\s*title", read(ROUTER), re.M))
    hrefs = set(re.findall(r'href="#/(\w+)"', read(INDEX)))
    for k in sorted(keys - hrefs):
        add("WARN", "C6", "傅钰", f"路由 {k} 有页面但左侧导航没有入口", "在 index.html 补一行 href=\"#/{k}\"")
    for k in sorted(hrefs - keys):
        add("BLOCK", "C6", "傅钰", f"导航指向 {k}，但 ROUTES 里没注册", "点进去会静默回退到工作总览，评审会当成功能缺失")


# ---------------- C7 样式 ----------------
BUILTIN = {"tag", "unknown", "show", "err", "active", "loading", "toast"}


def c7_style(files):
    if not os.path.isfile(STYLE):
        return
    css = read(STYLE)
    defined = set(re.findall(r"\.([a-zA-Z][\w-]*)", css))
    for fn, info in files.items():
        if not fn.endswith(".js"):
            continue
        for cls in set(re.findall(r'class="([^"]+)"', read(info["path"]))):
            for c in cls.split():
                if c.startswith("$") or "${" in c:
                    continue
                if c in defined or c in BUILTIN or c.startswith("tag-"):
                    continue
                add("WARN", "C7", info["who"], f"{fn} 用了 .{c}，style.css 里没有定义",
                    "要么在 style.css 补（找傅钰），要么换成已有的 .card/.grid/.field/.btn")


# ---------------- C8 数据库唯一性 ----------------
def c8_db():
    hits = []
    for d, _, fs in os.walk(os.path.dirname(ROOT)):
        for f in fs:
            if f.endswith((".db", ".sqlite", ".sqlite3")):
                p = os.path.join(d, f).replace("\\", "/")
                if "/data/backups/" in p or "/data/restore_drill/" in p:
                    continue
                # 已归档并明确标注「勿用」的副本不算冲突（如 _历史副本/…旧副本勿用.db）
                if "_历史副本" in p or "勿用" in f or "_archive" in p:
                    continue
                hits.append(p)
    canon = os.path.join(ROOT, "data", "workbench.db").replace("\\", "/")
    extra = [h for h in hits if h != canon]
    for h in extra:
        add("WARN", "C8", "-", f"多出一份数据库 {os.path.relpath(h, os.path.dirname(ROOT))}",
            "全组只有集成机上的 data/workbench.db 是权威库；本地自测库不要进交付包，合并 .db 必丢数据")
    if not os.path.isfile(canon):
        add("BLOCK", "C8", "傅钰", "权威库 data/workbench.db 不存在", "先跑 python scripts/build_seed.py")


# ---------------- C9 时间戳超前 ----------------
# 只查「声称已经发生」的时间；计划/目标/时点/截止这类排期是合法的未来时间，不查。
TS = re.compile(r"2026-11-0([12])\s+(\d{1,2}):(\d{2})")
DONE_WORDS = ("完成", "已生成", "已上传", "定版", "更新于", "实测", "导出", "签发", "出表", "取证于")
PLAN_WORDS = ("计划", "目标", "时点", "截止", "待", "排期", "节点", "之前", "前完成", "交付目标")


def c9_time():
    now = datetime.now() + timedelta(minutes=5)
    for d, _, fs in os.walk(os.path.dirname(ROOT)):
        if any(x in d.replace("\\", "/") for x in ("_inbox", "data/backups", "data/restore_drill", ".git")):
            continue
        for f in fs:
            if not f.endswith(".md"):
                continue
            p = os.path.join(d, f)
            for line in read(p).splitlines():
                if any(w in line for w in PLAN_WORDS):
                    continue
                if not any(w in line for w in DONE_WORDS):
                    continue
                for m in TS.finditer(line):
                    try:
                        t = datetime(2026, 11, int(m.group(1)), int(m.group(2)), int(m.group(3)))
                    except ValueError:
                        continue
                    if t > now:
                        add("WARN", "C9", os.path.basename(p),
                            f"{f} 把 {m.group(0)} 写成已发生的时刻，但现在还没到",
                            "实际做完了再写时间；超前的时间戳一旦被对照出来，整份材料的可信度都会被质疑")


# 今晚的硬节点：谁、几点、交什么。改这里就等于改计划，别随手改。
NODES = [
    ("17:30", "王爱红", "C", "令牌（CSS 变量 + 工具类）"),
    ("19:00", "王爱红", "C", "任务中心三页"),
    ("19:00", "李海峰", "B", "知识库去向答复（A 并入 / B 单列）"),
    ("19:00", "周易",   "F", "接管 22 条用例表"),
    ("21:40", "王丹",   "D", "导入器 + 清理后 CSV"),
    ("21:40", "王文娇", "E", "日志 / 周报界面"),
    ("21:40", "李海峰", "B", "KB-T01–T06 六条截图"),
    ("22:40", "全组",   "", "代码冻结 v1.0"),
]


def _w(s):
    """显示宽度：中日韩全角算 2，其余算 1。终端对齐用。"""
    return sum(2 if ord(c) > 0x2E80 else 1 for c in str(s))


def _pad(s, width):
    s = str(s)
    return s + " " * max(0, width - _w(s))


def inbox_board():
    """交件看板：谁交了、谁没交、离节点还有多久。统筹盯盘用。"""
    now = datetime.now()
    today = now.replace(second=0, microsecond=0)

    # 各人收件箱现状
    box = {}
    if os.path.isdir(INBOX):
        for person in sorted(os.listdir(INBOX)):
            pdir = os.path.join(INBOX, person)
            if not os.path.isdir(pdir):
                continue
            fs = [f for f in os.listdir(pdir) if os.path.isfile(os.path.join(pdir, f))]
            mt = max((os.path.getmtime(os.path.join(pdir, f)) for f in fs), default=None)
            box[person] = (fs, mt)

    print("=" * 74)
    print(f"黑桃组 · 交件看板　{now:%Y-%m-%d %H:%M}　（预检：{os.path.basename(__file__)}）")
    print("=" * 74)
    print(_pad("节点", 8) + _pad("姓名", 8) + _pad("代号", 6) + _pad("交件内容", 32) + "状态")
    print("-" * 74)

    overdue = 0
    for hhmm, who, code, what in NODES:
        h, m = map(int, hhmm.split(":"))
        due = today.replace(hour=h, minute=m)
        left = int((due - now).total_seconds() // 60)
        fs, mt = box.get(who, ([], None))
        if left >= 0:
            tag = f"待交（剩 {left} 分）" + (f"｜已有 {len(fs)} 个文件" if fs else "")
        else:
            if fs:
                tag = f"已交 {len(fs)} 个文件（{datetime.fromtimestamp(mt):%H:%M}）"
            else:
                tag = f"❗逾期 {abs(left)} 分，未交"
                overdue += 1
        print(_pad(hhmm, 8) + _pad(who, 8) + _pad(code, 6) + _pad(what, 32) + tag)

    print("-" * 74)
    idle = [p for p in ("傅钰", "李海峰", "王爱红", "王丹", "王文娇", "周易")
            if not box.get(p, ([], None))[0]]
    if idle:
        print(f"零交件：{'、'.join(idle)}")
    if overdue:
        print(f"⚠ 逾期节点 {overdue} 个 —— 按《衔接与冲突规避 v1》第二节启动兜底，别等。")
    else:
        print("✅ 无逾期节点。")

    print("\n提示：收件箱有文件 ≠ 可以合并，先跑 --who <姓名> 看有没有 BLOCK。")
    return 0


def main():
    ap = argparse.ArgumentParser(description="黑桃组合并前冲突预检")
    ap.add_argument("--who", help="只检查某人的交件（姓名，如 王爱红）")
    ap.add_argument("--report", action="store_true", help="另存 Markdown 报告到 04_过程/A_统筹与集成_傅钰/")
    ap.add_argument("--inbox", action="store_true", help="只看交件看板：谁交了、谁逾期（不跑冲突检查）")
    a = ap.parse_args()

    if a.inbox:
        return inbox_board()

    files = collect(a.who)
    c1_port(files)
    c2_owner(files)
    c3_import(files)
    c4_api(files)
    c5_table(files)
    c6_route(files)
    c7_style(files)
    c8_db()
    c9_time()

    blk = [r for r in results if r["level"] == "BLOCK"]
    warn = [r for r in results if r["level"] == "WARN"]

    stamp = datetime.now().strftime("%Y-%m-%d %H:%M")
    print("=" * 66)
    print(f"黑桃组 · 合并前冲突预检　{stamp}　范围：{a.who or '全体'}")
    print("=" * 66)
    print(f"检查文件 {len(files)} 个　｜　BLOCK {len(blk)}　WARN {len(warn)}")

    if blk:
        print("\n【BLOCK · 必须先改，否则别交件】")
        for r in blk:
            print(f"  ✗ [{r['code']}] {r['who']}｜{r['msg']}")
            if r["hint"]:
                print(f"         → {r['hint']}")
    if warn:
        print("\n【WARN · 可以交，但合并时会被追问】")
        for r in warn:
            print(f"  ! [{r['code']}] {r['who']}｜{r['msg']}")
            if r["hint"]:
                print(f"         → {r['hint']}")
    if not results:
        print("\n  全部通过，可以交件。")

    print()
    print("结论：" + ("❌ 暂不可交件，先把 BLOCK 清零（预计 10–20 分钟）" if blk
                    else "✅ 可以交件，把文件放进 _inbox 后在群里报一句「已交，预检通过」"))

    if a.report:
        out_dir = os.path.join(os.path.dirname(ROOT), "04_过程", "A_统筹与集成_傅钰")
        os.makedirs(out_dir, exist_ok=True)
        out = os.path.join(out_dir, f"冲突扫描报告_{datetime.now():%Y%m%d_%H%M}.md")
        lines = [f"# 黑桃组 · 合并前冲突预检报告", "",
                 f"- 时间：{stamp}", f"- 范围：{a.who or '全体'}", f"- 文件数：{len(files)}",
                 f"- 结论：{'不可交件（有 BLOCK）' if blk else '可交件'}", "",
                 "| 级别 | 代码 | 责任人 | 问题 | 处理建议 |", "|---|---|---|---|---|"]
        for r in sorted(results, key=lambda x: (x["level"] != "BLOCK", x["code"])):
            lines.append(f"| {r['level']} | {r['code']} | {r['who']} | {r['msg']} | {r['hint']} |")
        if not results:
            lines.append("| — | — | — | 无冲突 | — |")
        with open(out, "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
        print(f"\n报告已存：{out}")

    return 1 if blk else 0


if __name__ == "__main__":
    sys.exit(main())
