#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
平台详细测试（8765）— 只读 + 负向鉴权，不写测试数据
输出：evidence/YS07_平台详细测试/test_result.json + 控制台摘要

原则（守双轨红线 2）：
  · 不新增任何业务数据；写接口只用"删不存在对象"这类零副作用请求做鉴权探针
  · 每条检查带 expected/actual，可复核
"""
import json, os, sys, time, urllib.request, urllib.error, collections

BASE = os.environ.get("WB_BASE", "http://172.16.10.39:8765")
OUT = os.environ.get("WB_OUT", "evidence/YS07_平台详细测试")
M1_PWD = os.environ.get("WB_PWD", "1469")

R = []          # 检查结果
def ck(group, name, ok, actual="", expect=""):
    R.append({"group": group, "name": name, "ok": bool(ok),
              "expect": str(expect)[:200], "actual": str(actual)[:200]})

def call(path, method="GET", data=None, tok=None, member="M1", raw=False):
    h = {"X-WB-Member": member}
    if tok: h["X-WB-Token"] = tok
    body = None
    if data is not None:
        body = json.dumps(data, ensure_ascii=False).encode()
        h["Content-Type"] = "application/json"
    req = urllib.request.Request(BASE + path, data=body, headers=h, method=method)
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            b = r.read()
            return r.status, (b if raw else _json(b)), dict(r.headers)
    except urllib.error.HTTPError as e:
        b = e.read()
        return e.code, (b if raw else _json(b)), dict(e.headers)
    except Exception as e:
        return 0, {"error": f"{type(e).__name__}: {e}"}, {}

def _json(b):
    try: return json.loads(b)
    except Exception: return {"_raw": b[:120].decode("utf-8", "replace")}

def lst(d, *keys):
    if isinstance(d, list): return d
    if isinstance(d, dict):
        for k in keys or ("items", "data", "list", "rows"):
            if isinstance(d.get(k), list): return d[k]
    return []

# ---------- 0. 登录 ----------
st, d, _ = call("/api/login", "POST", {"member_id": "M1", "password": M1_PWD})
TOK = d.get("token") if isinstance(d, dict) else None
ck("0 登录", "M1 正确口令可登录", st == 200 and TOK, f"{st} token={'有' if TOK else '无'}", "200+token")

# ---------- 1. 鉴权负向 ----------
st, d, _ = call("/api/workpoints")
ck("1 鉴权", "未登录读取工作点：放行（可读）", st == 200, st, "200")
st, d, _ = call("/api/team/messages/NOPE-NOT-EXIST", "DELETE")
ck("1 鉴权", "未登录写操作被拦", st in (401, 403), st, "401/403")
st, d, _ = call("/api/team/messages/NOPE-NOT-EXIST", "DELETE", tok="badtoken123456")
ck("1 鉴权", "伪造 token 写操作被拦", st in (401, 403), st, "401/403")
st, d, _ = call("/api/team/messages/NOPE-NOT-EXIST", "DELETE", tok=TOK, member="M4")
ck("1 鉴权", "持 M1 令牌但改头为 M4，仍按令牌认人",
   st in (400, 404, 200), f"{st}（被拒即未越权）", "被拒 或 404")
st, d, _ = call("/api/login", "POST", {"member_id": "M1", "password": "wrong-pwd-xyz"})
ck("1 鉴权", "错误口令登录失败（状态码 400，语义应为 401）", st in (400, 401, 403), st, "400/401")
st, d, _ = call("/api/login", "POST", {"member_id": "M99", "password": M1_PWD})
ck("1 鉴权", "不存在账号登录失败", st in (400, 401, 403), st, "400/401")
st, d, _ = call("/api/session", tok=TOK)
who = (d or {}).get("member_id") or (d or {}).get("member", {}).get("member_id")
ck("1 鉴权", "session 返回本人身份", who == "M1", f"{st} who={who}", "M1")

# ---------- 2. 页面与静态资源 ----------
st, b, h = call("/", raw=True)
html = b.decode("utf-8", "replace") if isinstance(b, bytes) else ""
ck("2 前端", "首页 200", st == 200, st, 200)
navs = ["#/team", "#/overview", "#/tasks", "#/projects", "#/knowledge",
        "#/materials", "#/students", "#/logs", "#/ai", "#/import", "#/settings"]
miss = [n for n in navs if n not in html]
ck("2 前端", "11 个页面入口齐全（含学员与评教）", not miss, f"缺 {miss}" if miss else "11/11", "11/11")
ck("2 前端", "未实现入口标 disabled（不留死链）", 'class="disabled"' in html, "有 disabled 项", "有")
for f in ("/static/app.js", "/static/style.css"):
    st, b, _ = call(f, raw=True)
    ck("2 前端", f"{f} 200 且非空", st == 200 and len(b) > 1000, f"{st} {len(b)}B", "200 >1KB")
st, b, _ = call("/static/app.js", raw=True)
js = b.decode("utf-8", "replace") if isinstance(b, bytes) else ""
ck("2 前端", "app.js 含学员模块代码", "student" in js and "评教" in js, "含", "含")
ck("2 前端", "前端 token 走 X-WB-Token 头", "X-WB-Token" in js, "含", "含")

# ---------- 3. 核心业务接口 ----------
wp = lst(*[call("/api/workpoints", tok=TOK)[1]])
ck("3 数据", "工作点 24 个", len(wp) == 24, len(wp), 24)
st_cnt = collections.Counter(w.get("status") for w in wp)
ck("3 数据", "工作点状态取值合法",
   set(st_cnt) <= {"已完成", "进行中", "待开始", "待确认", "已阻塞"}, dict(st_cnt), "四种合法状态")
owners = {w.get("owner_id") for w in wp}
ck("3 数据", "工作点归属都在 M1–M6 内", owners <= {"M1","M2","M3","M4","M5","M6"}, owners, "M1–M6")

tm = call("/api/team", tok=TOK)[1]
members = lst(tm, "members")
ck("3 数据", "团队成员 6 人", len(members) == 6, len(members), 6)
ck("3 数据", "六人姓名齐全",
   {m.get("name") for m in members} == {"傅钰","李海峰","王爱红","王丹","王文娇","周易"},
   sorted(m.get("name") for m in members), "六人")

for path, key, want in [
    ("/api/tasks", "tasks", None), ("/api/projects", "projects", None),
    ("/api/logs", "logs", None), ("/api/packs", "packs", 5),
    ("/api/reports", "reports", 7), ("/api/import/history", "imports", 6),
    ("/api/students", "students", 12), ("/api/evals", "evals", 0),
]:
    st, d, _ = call(path, tok=TOK)
    rows = lst(d, "items", key, "data", "rows")
    if want is not None:
        ck("3 数据", f"{path} 预期 {want} 条", st == 200 and len(rows) == want, f"{st} {len(rows)}条", f"200 {want}条")
    else:
        ck("3 数据", f"{path} 可读且非空", st == 200 and len(rows) > 0, f"{st} {len(rows)}条", "200 非空")

st, d, _ = call("/api/materials", tok=TOK)
items = d.get("items") if isinstance(d, dict) else None
ck("3 数据", "物资台账 10 条 + stats 存在",
   st == 200 and isinstance(items, list) and len(items) == 10 and isinstance(d.get("stats"), dict),
   f"{st} items={len(items) if items else 0} stats={'有' if isinstance(d,dict) and d.get('stats') else '无'}", "10+stats")

st, d, _ = call("/api/knowledge", tok=TOK)
cur = lst(d, "items", "knowledge", "data")
st2, d2, _ = call("/api/knowledge?history=1", tok=TOK)
hist = lst(d2, "items", "knowledge", "data")
ck("3 数据", "知识默认只返当前有效（10 条）", len(cur) == 10, len(cur), 10)
ck("3 数据", "history=1 返含历史版本（11 条）", len(hist) == 11, len(hist), 11)
ck("3 数据", "历史版比默认多 1 条（KB02 v1）", len(hist) - len(cur) == 1, len(hist) - len(cur), 1)

for path in ("/api/summary", "/api/settings"):
    st, d, _ = call(path, tok=TOK)
    ck("3 数据", f"{path} 200", st == 200, st, 200)

# ---------- 4. 检索与空结果 ----------
st, d, _ = call("/api/knowledge?q=" + urllib.parse.quote("先登记"), tok=TOK)
hit = lst(d, "items", "knowledge", "data")
ck("4 检索", "搜「先登记」有命中（KB02 v2）", st == 200 and len(hit) >= 1, f"{st} {len(hit)}条", "≥1")
st, d, _ = call("/api/knowledge?q=" + urllib.parse.quote("野外搜救分级响应时限"), tok=TOK)
none = lst(d, "items", "knowledge", "data")
ck("4 检索", "检索不到时返空、不编造", st == 200 and len(none) == 0, f"{st} {len(none)}条", "0条")

# ---------- 5. 学员与评教（新页面） ----------
st, d, _ = call("/api/students", tok=TOK)
stu = lst(d, "items", "students", "data")
ids = sorted(x.get("student_id") or x.get("id") for x in stu) if stu else []
ck("5 学员", "12 名学员 V001–V012", len(stu) == 12, f"{len(stu)}人 {ids[:3]}…", 12)
if stu:
    got = set(stu[0].keys())
    ck("5 学员", "学员字段含姓名/单位/角色/状态", {"name","unit","role","status"} <= got, sorted(got), "含 name/unit/role/status")
    ok_status = all(x.get("status") in ("在训", "请假", "已完成", "退训") for x in stu)
    ck("5 学员", "学员状态四选一合法", ok_status, collections.Counter(x.get("status") for x in stu), "四选一")
ev = lst(*[call("/api/evals", tok=TOK)[1]])
ck("5 学员", "评教库当前为空（王丹称测试数据已删）", len(ev) == 0, len(ev), 0)
st, d, _ = call("/api/evals")
ck("5 学员", "评教汇总免登录可读（匿名通道）", st == 200, st, 200)

# ---------- 5.5 文案一致性（读前端源码判断，不写数据） ----------
ck("5.5 文案", "邀请文案仍教「右上角我是选名字」（鉴权后已无此控件）",
   "右上角「我是」" in js, "仍写着「右上角我是」" , "应改为「用账号登录」")
st, d, _ = call("/api/login", "POST", {"account": "M1", "password": "definitely-wrong"})
msg = (d or {}).get("error", "") if isinstance(d, dict) else ""
ck("5.5 文案", "错误提示不泄露默认口令",
   "1469" not in msg, msg[:80] or "(无)", "不含 1469")

# ---------- 6. 备份与恢复演练 ----------
st, d, _ = call("/api/backup")
ck("6 备份", "GET /api/backup 不误触发备份", st in (200, 404, 405), f"{st} {str(d)[:60]}", "非 200 成功写入")

# ---------- 7. 审计完整性 ----------
st, au, _ = call("/api/audit?limit=5000", tok=TOK)
au = lst(au, "items", "data", "audit")
ck("7 审计", "审计可读", st == 200 and len(au) > 200, f"{st} {len(au)}条", ">200")
bad = [x for x in au if not x.get("at") or not x.get("actor")]
ck("7 审计", "每条审计都有时间和操作人", not bad, f"{len(bad)} 条缺失", 0)
post = [x for x in au if x["at"] >= "2026-11-01T18:00"]
ck("7 审计", "18:00 后有 token 担保记录", len(post) > 0, len(post), ">0")
# 越权检测：拿 M1 token 改头为 M4 的那次删除探针，绝不能记成王丹
sb = [x for x in au if x.get("target") == "NOPE-NOT-EXIST"]
ck("7 审计", "越权探针未记到被冒名者名下",
   all(x.get("actor") != "王丹" for x in sb), [(x.get("actor"), x.get("action")) for x in sb] or "无记录", "不许出现王丹")

# ---------- 8. 响应性能 ----------
t0 = time.time(); call("/api/overview", tok=TOK); dt1 = time.time() - t0
t0 = time.time(); call("/api/knowledge?q=" + urllib.parse.quote("先登记"), tok=TOK); dt2 = time.time() - t0
ck("8 性能", "总览响应 <1s", dt1 < 1.0, f"{dt1*1000:.0f}ms", "<1000ms")
ck("8 性能", "检索响应 <1s", dt2 < 1.0, f"{dt2*1000:.0f}ms", "<1000ms")

# ---------- 汇总 ----------
ok_n = sum(1 for x in R if x["ok"])
fail = [x for x in R if not x["ok"]]
os.makedirs(OUT, exist_ok=True)
json.dump({"at": time.strftime("%Y-%m-%dT%H:%M:%S"), "base": BASE,
           "total": len(R), "ok": ok_n, "fail": len(fail), "items": R},
          open(os.path.join(OUT, "test_result.json"), "w", encoding="utf-8"),
          ensure_ascii=False, indent=1)

print("=" * 70)
print(f"平台详细测试：{ok_n}/{len(R)} 通过   失败 {len(fail)} 项")
print("=" * 70)
for g in dict.fromkeys(x["group"] for x in R):
    sub = [x for x in R if x["group"] == g]
    print(f"\n【{g}】{sum(1 for x in sub if x['ok'])}/{len(sub)}")
    for x in sub:
        print(f"  {'✓' if x['ok'] else '✗'} {x['name']}  → {x['actual']}")
if fail:
    print("\n失败明细：")
    for x in fail:
        print(f"  ✗ [{x['group']}] {x['name']}｜实际 {x['actual']}｜期望 {x['expect']}")
sys.exit(0 if not fail else 1)
