#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
黑桃组 · 救援机构 AI 工作台 · HTTP 服务 server.py
契约版本：v1.0 ｜ 维护：傅钰（A）

只做路由，不写业务规则。所有数据操作转给 store.py。
启动：python app/server.py        （默认 http://127.0.0.1:8765）
端口可用环境变量覆盖：WB_PORT=8080 python app/server.py
"""
import json, os, sys, io, re, mimetypes, queue
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs, quote as _urlquote

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
import store
import auth                       # SN 登录与审计（v1.1 新增，纯标准库）
import events                     # SSE 实时推送（v1.2 新增，纯标准库）
import files as files_mod         # FR-402/404 文件区（v2.0 新增，纯标准库）

STATIC = os.path.join(BASE, "static")
PORT   = int(os.environ.get("WB_PORT", "8765"))
# 产品版本号：每次发版随 release.py new 的版本号同步改（SKILL.md 铁律），
# 页脚经 /api/ping 动态读取，不再写死（v0.9 是 v2.1.2 前的写死遗留，DEF-E04）
VERSION = "v2.1.11"
# 统一入口（v2.1.11）：旧版前端会来取的资源前缀，一律 410 引导到正式入口。
# 依据：2026-11-02 21:27 实测，.116 那台 v2.2.1 页面指到本机会打 /api/reports/import（404）
# 并取 app.js；旧实现把 index.html 当 .js 返回，浏览器只报 "Unexpected token '<'"。
LEGACY_ASSETS = ("/app.js", "/app_v1.js", "/static/app.js", "/static/app_v1.js",
                 "/_legacy", "/static/_legacy", "/legacy")
# 本机组装方案：0.0.0.0 让同 Wi-Fi 下的队员能访问；只在本机用也不会受影响
HOST   = os.environ.get("WB_HOST", "0.0.0.0")


def _lan_ips():
    """取本机局域网 IPv4，给队员复制地址用；取不到就返回空列表，不报错。"""
    ips = []
    try:
        import socket
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.settimeout(0.2)
        try:
            s.connect(("223.5.5.5", 80))       # 不真的发包，只为让系统选出口网卡
            ip = s.getsockname()[0]
            if ip and not ip.startswith("127."):
                ips.append(ip)
        finally:
            s.close()
    except Exception:
        pass
    try:
        import socket
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ip = info[4][0]
            if ip not in ips and not ip.startswith("127."):
                ips.append(ip)
    except Exception:
        pass
    return ips


def _pk_of(table, body):
    """从请求体里取出这条记录的主键，供审计定位到具体一行。
    v1.1 修复 DEF-P03：原实现只读 body["pk"]，但 upsert 传的是 row，
    于是审计只记下「改了 tasks」，不记「改的是哪一条」——追责时定位不到记录。
    证据链要能指到行，不能只指到表。
    """
    pk = body.get("pk")
    if isinstance(pk, dict) and pk:
        return pk
    meta = store.TABLES.get(table or "")
    if not meta:
        return {}
    row = body.get("row") or {}
    got = {k: row.get(k) for k in meta["pk"] if k in row}
    return got or {}


class Handler(BaseHTTPRequestHandler):
    server_version = "HeitaoWorkbench/1.0"

    # ---------- 基础响应 ----------
    def _json(self, obj, code=200):
        body = json.dumps(obj, ensure_ascii=False, default=str).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _err(self, msg, code=400, **extra):
        obj = {"ok": False, "error": msg}
        obj.update(extra)
        self._json(obj, code)

    # ---------- 统一入口（v2.1.11）----------
    def _entry(self):
        """本机当前的正式入口地址，优先局域网地址。"""
        port = self.server.server_address[1]
        ips = _lan_ips()
        return ([f"http://{ip}:{port}" for ip in ips] or [f"http://127.0.0.1:{port}"])

    def _is_legacy_asset(self, p):
        """旧版前端会来取的资源路径（.116 那台 v2.2.x 的 app.js、单文件版 v1）。"""
        low = p.lower()
        for lp in LEGACY_ASSETS:
            if low == lp or low.startswith(lp):
                return True
        return (low.endswith("/app.js") or low.endswith("/app_v1.js")
                or "/_legacy/" in low or low.startswith("/legacy"))

    def _gone(self, p):
        """410 Gone：明确告诉旧页面「这条路永久下线，去新入口」，而不是白屏。"""
        entry = self._entry()[0]
        if p.lower().endswith(".js"):
            # 返回可执行 JS：旧页面的控制台会直接看到中文原因，而不是 "Unexpected token '<'"
            body = ('throw new Error("旧版前端已下线（410）：本项目已统一入口，'
                    f'请打开 {entry} 并 Ctrl+F5 强制刷新");').encode("utf-8")
            ctype = "application/javascript; charset=utf-8"
        else:
            body = (
                '<!doctype html><meta charset="utf-8">'
                '<title>旧版入口已下线</title>'
                f'<meta http-equiv="refresh" content="4;url={entry}">'
                '<div style="font:16px/1.9 \'Microsoft YaHei\',sans-serif;max-width:640px;'
                'margin:14vh auto;padding:0 24px;color:#111318">'
                '<h2 style="font-size:20px;margin:0 0 12px">旧版入口已下线（410 Gone）</h2>'
                '<p>本项目自 v2.1.11 起统一入口，旧的页面地址与旧接口不再提供服务。</p>'
                f'<p>请打开：<a href="{entry}" style="color:#A6132E">{entry}</a>'
                '（4 秒后自动跳转，进去后按 Ctrl+F5 强制刷新一次）</p>'
                '<p style="color:#6E7684">若你看到这条是别人发来的旧链接，请转告发链接的人。</p>'
                '</div>').encode("utf-8")
            ctype = "text/html; charset=utf-8"
        self.send_response(410)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _body(self):
        n = int(self.headers.get("Content-Length") or 0)
        if not n:
            return {}
        raw = self.rfile.read(n)
        try:
            return json.loads(raw.decode("utf-8"))
        except Exception:
            raise ValueError("请求体不是合法 JSON")

    def log_message(self, fmt, *args):
        # 只记录 API 调用与协议级错误，静态资源不刷屏。
        # v2.1.10 修复：遇到不支持的 HTTP 方法（PUT/OPTIONS/DELETE）时，基类 send_error()
        # 会把 HTTPStatus 枚举当 args[0] 传进来，旧实现直接做 "/api/" in args[0] 会抛
        # TypeError: argument of type 'HTTPStatus' is not iterable —— 请求线程当场折断，
        # 客户端拿不到任何响应。改为先安全格式化再判断，且协议级错误照常留痕。
        try:
            line = fmt % args
        except Exception:
            line = " ".join(str(a) for a in args)
        is_api = "/api/" in line
        is_protocol_err = ("code %d" in fmt) or ("Unsupported method" in line)
        if is_api or is_protocol_err:
            sys.stderr.write("%s  %s\n" % (self.log_date_time_string(), line))

    # ---------- 身份 ----------
    def _token(self):
        h = self.headers.get("Authorization") or ""
        return h[7:].strip() if h[:7].lower() == "bearer " else ""

    def _ip(self):
        return (self.headers.get("X-Forwarded-For") or
                self.client_address[0] if self.client_address else "")

    def _who(self):
        """返回 (会话信息|None, token, 是否鉴权通过)"""
        t = self._token()
        s = auth.whoami(t)
        return s, t, bool(s)

    def _require_write(self):
        """写操作身份闸门。
        鉴权通过 → 放行；
        只带 X-WB-Member（兼容期）→ 仅当 WB_ALLOW_LEGACY_MEMBER=1 时放行，审计标 authed=0；
        什么身份都没有 → 401。
        DEF-017：兼容通道默认关闭（原实现只看请求头即放行，可冒充任意成员写入）。
        """
        s, t, ok = self._who()
        if ok:
            return s, t, True
        legacy = (self.headers.get("X-WB-Member") or "").strip()
        if legacy and os.environ.get("WB_ALLOW_LEGACY_MEMBER", "0") == "1":
            return {"member_id": legacy, "sn": None, "name": legacy}, "", False
        raise auth.AuthError("未登录：写操作需要先登录拿令牌（Authorization: Bearer <token>）"
                             + ("；X-WB-Member 兼容通道已默认关闭（WB_ALLOW_LEGACY_MEMBER=1 开启）"
                                if legacy else ""), 401)

    # ---------- SSE 实时推送 ----------
    def _sse(self, ticket):
        """GET /api/events?ticket=…  → 长连接事件流。
        票据一次性（events.consume_ticket 用完即焚），60 秒有效。
        每 15 秒发一行心跳注释，防代理断连；客户端断开即退订。
        """
        who = events.consume_ticket(ticket)
        if not who:
            return self._err("SSE 票据无效或已过期，请重新领取", 401)
        sn, name = who
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        sub_id, q = events.subscribe()
        try:
            hello = json.dumps({"kind": "hello", "sn": sn, "name": name,
                                "clients": events.sub_count()}, ensure_ascii=False)
            self.wfile.write(f"retry: 3000\nevent: hello\ndata: {hello}\n\n".encode("utf-8"))
            self.wfile.flush()
            while True:
                try:
                    evt = q.get(timeout=15)
                except queue.Empty:
                    self.wfile.write(b": hb\n\n")     # 心跳
                    self.wfile.flush()
                    continue
                self.wfile.write(f"event: change\ndata: {evt}\n\n".encode("utf-8"))
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, OSError):
            pass                                      # 客户端断开属正常退出
        finally:
            events.unsubscribe(sub_id)

    # ---------- GET ----------
    def do_GET(self):
        u = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        p = u.path

        try:
            if p == "/api/ping":
                actual = self.server.server_address[1]
                return self._json({"ok": True, "port": actual,
                                   "schema": store.meta_get("schema_version", "1.0"),
                                   "version": VERSION,
                                   "lan": [f"http://{ip}:{actual}" for ip in _lan_ips()],
                                   "host": self.headers.get("Host", "")})

            if p == "/api/whoami":
                s, t, ok = self._who()
                return self._json({"ok": True, "authed": ok,
                                   "data": s if ok else None,
                                   "hint": "" if ok else "未登录：POST /api/login {login_sn, pin}"})

            if p == "/api/events":
                return self._sse(q.get("ticket", ""))

            if p in ("/api/members", "/api/sessions", "/api/audit"):
                # DEF-018：成员/会话/审计三条收口为登录可读（防 login_sn 枚举与操作流水外泄）
                self._require_write()
                if p == "/api/members":
                    return self._json({"ok": True, "data": auth.members()})
                if p == "/api/sessions":
                    return self._json({"ok": True, "data": auth.sessions()})
                return self._json({"ok": True, "data": auth.audit_rows(
                    limit=int(q.get("limit") or 200),
                    sn=q.get("sn") or None,
                    member_id=q.get("member") or None,
                    authed=None if q.get("authed") in (None, "", "all")
                    else int(q.get("authed"))) })

            if p == "/api/overview":
                return self._json({"ok": True, "data": store.overview()})

            if p == "/api/list":
                # DEF-E06：读接口收口为登录可读。原「只读免登录」等于把全量业务数据
                # （含 login_sn 关联信息、审计流水）裸露在局域网内，B/C 两岗均已按缺陷上报。
                # 前端 core.js 统一带令牌，登录态下无感；未登录一律 401。
                self._require_write()
                table = q.get("table", "")
                filters = json.loads(q["filters"]) if q.get("filters") else {}
                sort = q.get("sort") or None
                limit = int(q["limit"]) if q.get("limit") else None
                return self._json({"ok": True, "data": store.list(table, filters, sort, limit)})

            if p == "/api/modules":
                # FR-301 模块注册表（读免鉴权，与 /api/list 同口径；启停走 /api/upsert 留审计）
                return self._json({"ok": True, "data": store.list("modules", sort="nav_no")})

            if p == "/api/team/messages":
                # A19 消息通道·读：登录可看（POST 写分支在 do_POST）
                self._require_write()
                limit = int(q.get("limit") or 100)
                # 注意：limit 必须在排序之后才截断。若交给 store.list 的 SQL LIMIT，
                # 会先把 created_at 为空的旧行取出来（ASC 时它们排最前），再排序也没救。
                rows = store.list("messages", sort="created_at")
                rows.sort(key=lambda m: (bool(m.get("created_at")), m.get("created_at") or ""),
                          reverse=True)
                rows = rows[:max(0, min(limit, 500))]
                return self._json({"ok": True, "data": rows})

            if p == "/api/files":
                # FR-402 文件区：active + trash 一次取回；读口径与 /api/list 一致
                active, trash = files_mod.lists()
                return self._json({"ok": True, "data": {"active": active, "trash": trash,
                                                        "quota": files_mod.stats()}})

            m = re.fullmatch(r"/api/files/([A-Za-z0-9_-]+)/download", p)
            if m:
                # FR-402 下载：元数据定名，字节从 data/files/ 流出
                try:
                    path, row = files_mod.disk_path(m.group(1))
                except files_mod.FileError as e:
                    return self._err(str(e), 404)
                with open(path, "rb") as f:
                    data = f.read()
                self.send_response(200)
                self.send_header("Content-Type", row.get("mime") or "application/octet-stream")
                self.send_header("Content-Length", str(len(data)))
                self.send_header("Content-Disposition",
                                 "attachment; filename*=UTF-8''%s"
                                 % _urlquote(row["name"]))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(data)
                return None

            if p == "/api/knowledge/search":
                qs = q.get("q", "")
                hist = q.get("history", "0")
                hist = 1 if str(hist).lower() in ("1", "true", "yes", "on") else 0
                return self._json({"ok": True, "data": store.search_knowledge(
                    qs, history=hist,
                    category=q.get("category") or None,
                    doc_type=q.get("doc_type") or None,
                    limit=int(q.get("limit") or 50)),
                    "history": hist, "q": qs})

            if p == "/api/get":
                table = q.get("table", "")
                pk = json.loads(q["pk"]) if q.get("pk") else {}
                return self._json({"ok": True, "data": store.get(table, pk)})

            if p == "/api/verify":
                return self._json({"ok": True, "data": store.verify_restore()})

            if p == "/api/backups":
                return self._json({"ok": True, "data": store.list_backups(),
                                   "dir": store.BACKUP_DIR})

            if p == "/api/counts":
                return self._json({"ok": True, "data": store.table_counts()})

            if p == "/api/settings":
                return self._json({"ok": True, "data": {
                    "db_path": store.DB_PATH, "backup_dir": store.BACKUP_DIR,
                    "drill_dir": store.DRILL_DIR, "doc_dir": store.DOC_DIR,
                    "doc_files": store._doc_files(),
                    "init_done": store.meta_get("init_done"),
                    "sample_seeded": store.meta_get("sample_seeded"),
                    "sample_cleared": store.meta_get("sample_cleared"),
                    "sample_cleared_at": store.meta_get("sample_cleared_at"),
                    "schema_version": store.meta_get("schema_version", "1.0"),
                    "row_counts": store.table_counts(),
                }})

            if p.startswith("/api/"):
                # 统一入口纪律（v2.1.11）：未识别接口不再哑巴 404。
                # 旧版前端（.116 那台 v2.2.1 的 app.js）会把 /api/reports/import 这类
                # 本线不存在的路径打过来，回一句「去哪儿才对」，别让人猜是不是服务挂了。
                return self._err(f"未知接口 {p}", 404,
                                 hint="本接口不在 v2.1.x 契约内；若来自旧版页面，请改用统一入口",
                                 entry=self._entry()[0],
                                 version=VERSION)

            # ---- 旧版前端：统一入口后一律 410 下线（v2.1.11）----
            if self._is_legacy_asset(p):
                return self._gone(p)

            # 静态文件
            rel = p.lstrip("/") or "index.html"
            fp = os.path.normpath(os.path.join(STATIC, rel))
            if not fp.startswith(STATIC):
                return self._err("非法路径", 403)
            if not os.path.isfile(fp):
                # 带扩展名的资源请求不许回退成 index.html：
                # 旧实现会把 HTML 当 .js 返回，浏览器报 "Unexpected token '<'"，
                # 看着像前端崩了，实际是路径根本不存在。回退只服务无扩展名的路由路径。
                if os.path.splitext(p)[1]:
                    return self._err(f"静态资源不存在 {p}", 404,
                                     entry=self._entry()[0], version=VERSION)
                fp = os.path.join(STATIC, "index.html")   # 前端 hash 路由回退
            ctype = mimetypes.guess_type(fp)[0] or "application/octet-stream"
            if ctype.startswith("text/") or ctype in ("application/javascript",):
                ctype += "; charset=utf-8"
            with open(fp, "rb") as f:
                data = f.read()
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)

        except auth.AuthError as e:
            self._err(str(e), e.code)
        except (store.StoreError, files_mod.FileError) as e:
            # DEF-009：StoreError 自带 code（冲突 409 / 繁忙 503），其余仍按 400
            self._err(str(e), getattr(e, "code", 400))
        except Exception as e:
            self._err(f"{type(e).__name__}: {e}", 500)

    # ---------- POST ----------
    def do_POST(self):
        u = urlparse(self.path)
        p = u.path
        try:
            body = self._body()

            if p == "/api/login":
                d = auth.login(body.get("login_sn", ""), body.get("pin", ""), self._ip())
                return self._json({"ok": True, "data": d})
            #  ↑ 登录成功返回 {token, member_id, sn, name, role, exp}

            if p == "/api/logout":
                return self._json({"ok": True, "data": {"bye": auth.logout(self._token(), self._ip())}})

            if p == "/api/change_pin":
                auth.change_pin(self._token(), body.get("old_pin", ""), body.get("new_pin", ""))
                return self._json({"ok": True, "data": {"changed": True}})

            if p == "/api/team/messages":
                # A19 消息通道·写：登录必填 text，msg_id 服务端取号（app_meta 单调序列，删除不回落），
                # 写库走 upsert 留审计。
                who, tk, ok = self._require_write()
                text = (body.get("text") or "").strip()
                if not text:
                    return self._err("text 不能为空", 400)
                if len(text) > 2000:
                    return self._err("text 超长（上限 2000 字）", 400)
                con = store._conn()
                try:
                    cur_seq = con.execute(
                        "SELECT value FROM app_meta WHERE key='messages_seq'").fetchone()
                    seq = (int(cur_seq[0]) if cur_seq else
                           con.execute(
                               # v2.1.11 修复：SUBSTR 起点写成了 2，'MSG012' 被截成 'SG012'，CAST 后为 0，
                               # 一旦 app_meta 没有 messages_seq（新库/清空过）就会从 MSG001 重新取号并撞唯一键。
                               # 取号必须从第 4 位切，'MSG012' → '012'。
                               "SELECT COALESCE(MAX(CAST(SUBSTR(msg_id,4) AS INTEGER)),0) FROM messages"
                           ).fetchone()[0]) + 1
                    mid = f"MSG{seq:03d}"
                    con.execute(
                        "INSERT INTO app_meta(key,value) VALUES('messages_seq',?) "
                        "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                        (str(seq),))
                    con.commit()
                finally:
                    con.close()
                by = who.get("sn") or who.get("member_id") or "system"
                store.upsert("messages",
                             {"msg_id": mid,
                              "kind": body.get("kind") or "text",
                              "text": text,
                              "from_sn": by,
                              "from_name": who.get("name") or "",
                              "created_at": auth.now(),
                              "note": body.get("note") or ""},
                             changed_by=by,
                             keep_created_at=True)
                events.publish("change", action="upsert", table="messages",
                               pk={"msg_id": mid}, by=by)
                return self._json({"ok": True, "data": store.get("messages", {"msg_id": mid})})

            # ---- SSE 票据：带令牌领一次性票，再去 GET /api/events?ticket=… 开流 ----
            if p == "/api/events/ticket":
                s, t, ok = self._who()
                if not ok:
                    raise auth.AuthError("未登录：实时推送需要先登录", 401)
                tk = events.issue_ticket(s["sn"], s["name"])
                return self._json({"ok": True, "data": {"ticket": tk, "ttl": events.TICKET_TTL}})

            # ---- FR-402/404 文件区：上传 / 回收站三动作。走 files 模块 + store 通道，审计留痕 ----
            if p == "/api/files/upload":
                who, tk, ok = self._require_write()
                by = who.get("sn") or who["member_id"]
                row = files_mod.upload(body.get("name", ""), body.get("data_b64", ""),
                                       body.get("project_id", ""), by,
                                       body.get("note", ""))
                events.publish("change", action="upsert", table="files",
                               pk={"file_id": row["file_id"]}, by=by)
                _fpk = json.dumps({"file_id": row["file_id"]})
                auth.audit(who["name"], "上传文件", "files",
                           f"{by}｜{_fpk}",
                           member_id=who["member_id"] if ok else None, token=tk or None,
                           ip=self._ip(), authed=1 if ok else 0,
                           obj_table="files", obj_pk=_fpk,
                           old=None, new=row)
                return self._json({"ok": True, "data": row})

            def _file_op(action, fn):
                who, tk, ok = self._require_write()
                by = who.get("sn") or who["member_id"]
                fid = body.get("file_id", "")
                before = store.get("files", {"file_id": fid}) if fid else None
                r = fn(fid, by)
                events.publish("change", action="upsert", table="files",
                               pk={"file_id": fid}, by=by)
                auth.audit(who["name"], action, "files",
                           f"{by}｜{{\"file_id\": \"{fid}\"}}",
                           member_id=who["member_id"] if ok else None, token=tk or None,
                           ip=self._ip(), authed=1 if ok else 0,
                           obj_table="files", obj_pk=json.dumps({"file_id": fid}),
                           old=before, new=(store.get("files", {"file_id": fid})
                                            if action != "彻底删除文件" else None))
                return self._json({"ok": True, "data": r})

            if p == "/api/files/delete":
                return _file_op("删除文件（进回收站）", files_mod.soft_delete)
            if p == "/api/files/restore":
                return _file_op("恢复文件", files_mod.restore)
            if p == "/api/files/purge":
                return _file_op("彻底删除文件", files_mod.purge)

            if p == "/api/upsert":
                who, tk, ok = self._require_write()
                if body.get("table") == "modules":
                    # DEF-020：模块启停影响全员导航，收口到管理员白名单（RBAC 落地前过渡口径）
                    me_sn = who.get("sn") or ""
                    if me_sn not in files_mod._admin_sns():
                        raise auth.AuthError("模块启停仅限管理员（WB_ADMIN_SN 白名单）", 403)
                # DEF-E08：经 /api/upsert 直写 messages 时 created_at 会被 readonly 规则剥掉，
                # 落库成空串（脚本/通报写入时间恒为空）。消息表的时间属于业务字段，
                # 由服务端补默认值（调用方给了就尊重调用方），并对本表放行 created_at。
                _row = body.get("row", {})
                _keep_ct = False
                if body.get("table") == "messages" and isinstance(_row, dict):
                    if not _row.get("created_at"):
                        _row["created_at"] = auth.now()
                    _keep_ct = True
                r = store.upsert(body.get("table", ""), _row,
                                 body.get("changed_by") or who.get("sn") or who["member_id"],
                                 keep_created_at=_keep_ct,
                                 on_conflict=body.get("on_conflict") or "bump")
                events.publish("change", action="upsert", table=body.get("table", ""),
                               pk=_pk_of(body.get("table", ""), body),
                               by=who.get("sn") or who["member_id"])
                _chg = r.get("changed") if isinstance(r, dict) else None
                auth.audit(who["name"], "修改数据", f"{body.get('table','')}",
                           f"{who.get('sn') or who['member_id']}"
                           f"{'' if ok else '（未鉴权署名）'}｜{json.dumps(_pk_of(body.get('table',''), body), ensure_ascii=False)}",
                           member_id=who["member_id"] if ok else None, token=tk or None,
                           ip=self._ip(), authed=1 if ok else 0,
                           obj_table=body.get("table", ""),
                           obj_pk=json.dumps(_pk_of(body.get("table", ""), body), ensure_ascii=False),
                           old=({k: v[0] for k, v in _chg.items()} if _chg else None),
                           new=({k: v[1] for k, v in _chg.items()} if _chg else None))
                return self._json({"ok": True, "data": r})

            if p == "/api/remove":
                who, tk, ok = self._require_write()
                _tbl, _pk = body.get("table", ""), body.get("pk", {})
                _before = store.get(_tbl, _pk) if (_tbl and _pk) else None
                r = store.remove(_tbl, _pk,
                                 body.get("changed_by") or who.get("sn") or who["member_id"])
                events.publish("change", action="remove", table=_tbl,
                               pk=_pk,
                               by=who.get("sn") or who["member_id"])
                auth.audit(who["name"], "删除数据", f"{_tbl}",
                           f"{who.get('sn') or who['member_id']}"
                           f"{'' if ok else '（未鉴权署名）'}｜{json.dumps(_pk_of(_tbl, body), ensure_ascii=False)}",
                           member_id=who["member_id"] if ok else None, token=tk or None,
                           ip=self._ip(), authed=1 if ok else 0,
                           obj_table=_tbl,
                           obj_pk=json.dumps(_pk_of(_tbl, body), ensure_ascii=False),
                           old=_before, new=None)
                return self._json({"ok": True, "data": r})

            if p == "/api/query":
                return self._json({"ok": True, "data": store.query(body.get("sql", ""), body.get("params", []))})

            # ---- 备份：生成 data/backups/BAK-…/ （workbench.db + 资料/ + manifest.json）----
            if p == "/api/backup":
                who, tk, ok = self._require_write()
                m = store.backup_now(operator=who.get("sn") or who["member_id"],
                                     note=body.get("note", ""),
                                     version=body.get("version", "v0.9"))
                events.publish("backup", backup_id=m.get("backup_id", ""),
                               by=who.get("sn") or who["member_id"])
                auth.audit(who["name"], "备份", m.get("backup_id", ""),
                           f"{who.get('sn') or who['member_id']}{'' if ok else '（未鉴权署名）'}"
                           f"｜{body.get('note','')}",
                           member_id=who["member_id"] if ok else None, token=tk or None,
                           ip=self._ip(), authed=1 if ok else 0)
                return self._json({"ok": True, "data": m})

            # ---- 隔离恢复演练：复制到 data/restore_drill/<备份ID>/，主库不动 ----
            if p == "/api/drill":
                who, tk, ok = self._require_write()
                bid = body.get("backup_id", "")
                if not bid:
                    return self._err("缺少 backup_id")
                r = store.restore_drill(bid, who.get("sn") or who["member_id"])
                events.publish("drill", backup_id=bid, by=who.get("sn") or who["member_id"])
                auth.audit(who["name"], "恢复演练", bid,
                           f"{who.get('sn') or who['member_id']}{'' if ok else '（未鉴权署名）'}",
                           member_id=who["member_id"] if ok else None, token=tk or None,
                           ip=self._ip(), authed=1 if ok else 0)
                return self._json({"ok": True, "data": r})

            # ---- 清理演示数据：只删 is_demo=1 ----
            if p == "/api/clean_demo":
                who, tk, ok = self._require_write()
                r = store.clean_demo(body.get("confirm", ""), who.get("sn") or who["member_id"])
                events.publish("clean_demo", by=who.get("sn") or who["member_id"])
                auth.audit(who["name"], "清理演示数据", "is_demo=1",
                           f"{who.get('sn') or who['member_id']}{'' if ok else '（未鉴权署名）'}",
                           member_id=who["member_id"] if ok else None, token=tk or None,
                           ip=self._ip(), authed=1 if ok else 0)
                return self._json({"ok": True, "data": r})

            # 统一入口纪律（v2.1.11）：写接口未命中同样给出明确去处，避免调用方以为服务挂了
            return self._err(f"未知接口 {p}", 404,
                             hint="本接口不在 v2.1.x 契约内；若来自旧版页面，请改用统一入口",
                             entry=self._entry()[0], version=VERSION)

        except auth.AuthError as e:
            self._err(str(e), e.code)
        except (store.StoreError, files_mod.FileError) as e:
            # DEF-009：StoreError 自带 code（冲突 409 / 繁忙 503），其余仍按 400
            self._err(str(e), getattr(e, "code", 400))
        except Exception as e:
            self._err(f"{type(e).__name__}: {e}", 500)


def main():
    if not os.path.exists(store.DB_PATH):
        print("数据库不存在，先构建种子库：python scripts/build_seed.py")
        return 1

    auth.init()                          # 建 auth 表 + 回填六人 SN（幂等）

    srv = None
    port = PORT
    for i in range(20):                      # 8765 被占用时自动往后找，最多试 20 个
        try:
            srv = ThreadingHTTPServer((HOST, port), Handler)
            break
        except OSError as e:
            if i == 0:
                print(f"端口 {port} 不可用（{e.strerror or e}），自动向后查找…")
            port += 1
    if srv is None:
        print("连续 20 个端口都不可用，请设置 WB_PORT 指定其他端口")
        return 2

    ips = _lan_ips()
    print("=" * 60)
    print("  黑桃组 · 救援机构 AI 工作台")
    print("-" * 60)
    print(f"  本机打开   http://127.0.0.1:{port}")
    if ips:
        for ip in ips:
            print(f"  队员打开   http://{ip}:{port}     ← 把这条发群里")
    else:
        print("  队员打开   未检测到局域网地址，请确认已连 Wi-Fi")
    print("-" * 60)
    print("  统一入口   自 v2.1.11 起只认上面这个地址；旧页面/旧接口一律 410 引导过来")
    print("-" * 60)
    print(f"  数据库     {store.DB_PATH}")
    print(f"  备份目录   {store.BACKUP_DIR}")
    print(f"  恢复演练   {store.DRILL_DIR}")
    print("  六人登录   POST /api/login  {login_sn, pin}   → 拿 token 后写操作才放行")
    print(f"  实时推送   GET  /api/events（SSE）｜票据 POST /api/events/ticket")
    print("  停止服务   Ctrl+C")
    print("=" * 60)
    if ips:
        print("  队员打不开？① 连同一个 Wi-Fi ② 本机防火墙放行 python")
        print("=" * 60)

    # 自动开浏览器（端口是自适应找到的，所以在这里打开而不是在启动脚本里）
    if os.environ.get("WB_NO_BROWSER") != "1":
        try:
            import threading, webbrowser
            threading.Timer(0.8, lambda: webbrowser.open(f"http://127.0.0.1:{port}")).start()
        except Exception:
            pass

    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\n已停止")
    return 0


if __name__ == "__main__":
    sys.exit(main())
