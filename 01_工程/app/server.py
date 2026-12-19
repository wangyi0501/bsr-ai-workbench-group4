#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
黑桃组 · 救援机构 AI 工作台 · HTTP 服务 server.py
契约版本：v1.0 ｜ 维护：傅钰（A）

只做路由，不写业务规则。所有数据操作转给 store.py。
启动：python app/server.py        （默认 http://127.0.0.1:8765）
端口可用环境变量覆盖：WB_PORT=8080 python app/server.py
"""
import json, os, sys, io, mimetypes, queue
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
import store
import auth                       # SN 登录与审计（v1.1 新增，纯标准库）
import events                     # SSE 实时推送（v1.2 新增，纯标准库）

STATIC = os.path.join(BASE, "static")
PORT   = int(os.environ.get("WB_PORT", "8765"))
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

    def _err(self, msg, code=400):
        self._json({"ok": False, "error": msg}, code)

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
        # 只记录 API 调用，静态资源不刷屏
        if "/api/" in (args[0] if args else ""):
            sys.stderr.write("%s  %s\n" % (self.log_date_time_string(), fmt % args))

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
        只带 X-WB-Member（兼容期）→ 放行但审计标 authed=0，detail 末尾加「（未鉴权署名）」；
        什么身份都没有 → 401。
        """
        s, t, ok = self._who()
        if ok:
            return s, t, True
        legacy = (self.headers.get("X-WB-Member") or "").strip()
        if legacy:
            return {"member_id": legacy, "sn": None, "name": legacy}, "", False
        raise auth.AuthError("未登录：写操作需要先登录拿令牌（Authorization: Bearer <token>）", 401)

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
                                   "lan": [f"http://{ip}:{actual}" for ip in _lan_ips()],
                                   "host": self.headers.get("Host", "")})

            if p == "/api/whoami":
                s, t, ok = self._who()
                return self._json({"ok": True, "authed": ok,
                                   "data": s if ok else None,
                                   "hint": "" if ok else "未登录：POST /api/login {login_sn, pin}"})

            if p == "/api/events":
                return self._sse(q.get("ticket", ""))

            if p == "/api/members":
                return self._json({"ok": True, "data": auth.members()})

            if p == "/api/sessions":
                return self._json({"ok": True, "data": auth.sessions()})

            if p == "/api/audit":
                return self._json({"ok": True, "data": auth.audit_rows(
                    limit=int(q.get("limit") or 200),
                    sn=q.get("sn") or None,
                    member_id=q.get("member") or None,
                    authed=None if q.get("authed") in (None, "", "all")
                    else int(q.get("authed"))) })

            if p == "/api/overview":
                return self._json({"ok": True, "data": store.overview()})

            if p == "/api/list":
                table = q.get("table", "")
                filters = json.loads(q["filters"]) if q.get("filters") else {}
                sort = q.get("sort") or None
                limit = int(q["limit"]) if q.get("limit") else None
                return self._json({"ok": True, "data": store.list(table, filters, sort, limit)})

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
                return self._err(f"未知接口 {p}", 404)

            # 静态文件
            rel = p.lstrip("/") or "index.html"
            fp = os.path.normpath(os.path.join(STATIC, rel))
            if not fp.startswith(STATIC):
                return self._err("非法路径", 403)
            if not os.path.isfile(fp):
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
        except store.StoreError as e:
            self._err(str(e), 400)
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

            # ---- SSE 票据：带令牌领一次性票，再去 GET /api/events?ticket=… 开流 ----
            if p == "/api/events/ticket":
                s, t, ok = self._who()
                if not ok:
                    raise auth.AuthError("未登录：实时推送需要先登录", 401)
                tk = events.issue_ticket(s["sn"], s["name"])
                return self._json({"ok": True, "data": {"ticket": tk, "ttl": events.TICKET_TTL}})

            if p == "/api/upsert":
                who, tk, ok = self._require_write()
                r = store.upsert(body.get("table", ""), body.get("row", {}),
                                 body.get("changed_by") or who.get("sn") or who["member_id"])
                events.publish("change", action="upsert", table=body.get("table", ""),
                               pk=_pk_of(body.get("table", ""), body),
                               by=who.get("sn") or who["member_id"])
                auth.audit(who["name"], "修改数据", f"{body.get('table','')}",
                           f"{who.get('sn') or who['member_id']}"
                           f"{'' if ok else '（未鉴权署名）'}｜{json.dumps(_pk_of(body.get('table',''), body), ensure_ascii=False)}",
                           member_id=who["member_id"] if ok else None, token=tk or None,
                           ip=self._ip(), authed=1 if ok else 0)
                return self._json({"ok": True, "data": r})

            if p == "/api/remove":
                who, tk, ok = self._require_write()
                r = store.remove(body.get("table", ""), body.get("pk", {}),
                                 body.get("changed_by") or who.get("sn") or who["member_id"])
                events.publish("change", action="remove", table=body.get("table", ""),
                               pk=body.get("pk", {}),
                               by=who.get("sn") or who["member_id"])
                auth.audit(who["name"], "删除数据", f"{body.get('table','')}",
                           f"{who.get('sn') or who['member_id']}"
                           f"{'' if ok else '（未鉴权署名）'}｜{json.dumps(_pk_of(body.get('table',''), body), ensure_ascii=False)}",
                           member_id=who["member_id"] if ok else None, token=tk or None,
                           ip=self._ip(), authed=1 if ok else 0)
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

            return self._err(f"未知接口 {p}", 404)

        except auth.AuthError as e:
            self._err(str(e), e.code)
        except store.StoreError as e:
            self._err(str(e), 400)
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
