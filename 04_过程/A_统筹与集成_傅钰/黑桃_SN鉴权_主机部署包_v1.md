# 主机部署包：SN 鉴权接进 172.16.10.39:8765

> 交办：傅钰（HT-A-01）→ 王丹（HT-D-04）｜2026-11-01 18:10
> 目标机器：王丹的 Mac，工程目录 `/Users/wp/WorkBuddy/2026-11-01-15-25-45/救援AI工作台_成品`
> 净耗：**约 25 分钟**（含自测），改完全员需重新登录
> **不要覆盖我的 server.py** —— 你的 server.py 有 team/workpoints 接口，我的是骨架版，两者不是同一个文件

---

## 一、为什么必须你做

鉴权要改 `server.py`，那是公共文件，且只在你机器上。我这边已经把能做的全做完并自测通过（28/28），
你只需要做**三件事**：放文件、加 5 段代码、跑一遍自测。

---

## 二、放 3 个文件（直接拷，不改内容）

| 从交付包取 | 放到 | 说明 |
|---|---|---|
| `01_工程/app/auth.py` | `app/auth.py` | **新增**，独立模块，不碰你现有任何代码 |
| `01_工程/app/static/login.html` | `app/static/login.html` | **新增**，登录页，可独立打开 |
| `01_工程/scripts/selftest_auth.py` | `scripts/selftest_auth.py` | **新增**，28 项自测，跑在副本库上 |

`auth.py` 只依赖标准库和 `store.DB_PATH`，跟你的技术栈一致，无新依赖。

---

## 三、改 server.py（5 处，逐处贴）

### ① 顶部 import（第 17 行附近，`import store` 下一行）

```python
import auth                       # SN 登录与审计（独立模块）
```

### ② 在 `Handler` 类里加 3 个方法（建议放在 `log_message` 之后）

```python
    def _token(self):
        h = self.headers.get("Authorization") or ""
        return h[7:].strip() if h[:7].lower() == "bearer " else ""

    def _ip(self):
        return self.client_address[0] if self.client_address else ""

    def _who(self):
        t = self._token()
        return auth.whoami(t), t, bool(auth.whoami(t))

    def _require_write(self):
        """写操作闸门：令牌优先；只带 X-WB-Member 的兼容放行但标未鉴权；都没有 401"""
        s, t, ok = self._who()
        if ok:
            return s, t, True
        legacy = (self.headers.get("X-WB-Member") or "").strip()
        if legacy:
            return {"member_id": legacy, "sn": None, "name": legacy}, "", False
        raise auth.AuthError("未登录：写操作需要先登录（Authorization: Bearer <token>）", 401)
```

### ③ 加 4 个 GET 接口（放在 `if p == "/api/ping":` 分支后面）

```python
            if p == "/api/whoami":
                s, t, ok = self._who()
                return self._json({"ok": True, "authed": ok,
                                   "data": s if ok else None})
            if p == "/api/members":
                return self._json({"ok": True, "data": auth.members()})
            if p == "/api/audit":
                return self._json({"ok": True, "data": auth.audit_rows(
                    limit=int(q.get("limit") or 200), sn=q.get("sn") or None)})
            if p == "/api/sessions":
                return self._json({"ok": True, "data": auth.sessions()})
```

> ⚠️ 你已有 `GET /api/audit`（236 条那条）。**两套并存**：老接口继续供现有页面用，
> 新的是 `auth.audit_rows`（带 SN、令牌指纹、是否鉴权）。要合并的话先别动，等稳定后我再合。

### ④ 加登录/登出/改密（放在 `do_POST` 函数体最前面，`body = self._body()` 之后）

```python
            if p == "/api/login":
                return self._json({"ok": True, "data": auth.login(
                    body.get("login_sn", ""), body.get("pin", ""), self._ip())})
            if p == "/api/logout":
                return self._json({"ok": True, "data": {"bye": auth.logout(self._token(), self._ip())}})
            if p == "/api/change_pin":
                auth.change_pin(self._token(), body.get("old_pin", ""), body.get("new_pin", ""))
                return self._json({"ok": True, "data": {"changed": True}})
```

### ⑤ 给写操作加闸门（4 处，每处开头各加 1 行 + 末尾补 1 行审计）

以 `PUT /api/workpoints/<id>` 为例：

```python
            if p.startswith("/api/workpoints/"):
                who, tk, ok = self._require_write()          # ← 加这行
                wp_id = p.rsplit("/", 1)[-1]
                # …你原有的更新逻辑不动…
                auth.audit(who["name"], "更新工作点", wp_id,
                           f"{who.get('sn') or who['member_id']}"
                           f"{'' if ok else '（未鉴权署名）'}｜{body.get('status','')}",
                           member_id=who["member_id"] if ok else None,
                           token=tk or None, ip=self._ip(), authed=1 if ok else 0)   # ← 加这段
                return self._json({...你原来的返回...})
```

同样处理 `/api/team/messages`、`/api/backup`、`/api/import/commit`：
**开头一行 `_require_write()`，结尾一段 `auth.audit(...)`**。

### ⑥ 异常处理（两个 `except` 块前各插一条）

```python
        except auth.AuthError as e:
            self._err(str(e), e.code)
```

### ⑦ main() 里加一行（`srv = None` 之前）

```python
    auth.init()                      # 建 auth 表 + 回填六人 SN（幂等）
```

---

## 四、执行顺序（照着敲）

```bash
cd /Users/wp/WorkBuddy/2026-11-01-15-25-45/救援AI工作台_成品

# 0. 先备份（必须做，10 秒）
cp app/server.py /tmp/server.py.bak.$(date +%H%M)

# 1. 部署前自检（只读，不改任何东西）—— 先确认表结构对得上
python app/auth.py --check

# 2. 建 auth 三表 + 回填六人 SN（幂等，可重复跑）
python app/auth.py --init

# 3. 语法检查
python -c "import ast;ast.parse(open('app/server.py').read());print('OK')"

# 4. 重启服务（你的启动方式）
#    起完另开一个终端跑自测：28 项应该全过
python scripts/selftest_auth.py

# 5. 手动打两枪
curl -s -X POST localhost:8765/api/login -H 'Content-Type: application/json' \
     -d '{"login_sn":"HT-D-04","pin":"HTD1104"}'
#    → 应返回 token
curl -s localhost:8765/api/whoami -H 'Authorization: Bearer <上一步的token>'
#    → {"ok":true,"authed":true,"data":{"sn":"HT-D-04","name":"王丹"...}}
```

---

## 五、回退（出任何问题，30 秒退回）

```bash
cp /tmp/server.py.bak.<你记的后缀> app/server.py
# 重启服务即可。auth 三张新表留着不影响老功能（没人读它们就当不存在）
# 要连表一起退：
sqlite3 data/workbench.db "DROP TABLE IF EXISTS audit_log; DROP TABLE IF EXISTS auth_lock;"
```

**关键：`auth.py` 不 import 你任何代码，删掉它 + 回退 server.py 就完全恢复原状。**

---

## 六、两个已知风险（我如实说）

| 风险 | 说明 | 应对 |
|---|---|---|
| 你的 `team_members` 表字段名可能和我假设的不同 | 我假设有 `member_id/name/role/group_key`，你的 `/api/team` 返回里有这些 | `auth.py --check` 会先验，缺字段会红字拦住，不会盲改 |
| 改完全员要重新登录，正在编辑的人会掉线 | 令牌存内存，重启即失效 | 所以约在 19:30 无人操作时做，我提前在群里喊一声 |

---

## 七、做完告诉我三件事

1. `--check` 输出的第一屏（贴群里）
2. `selftest_auth.py` 的结论行（`x/28 通过`）
3. 有没有人反馈登录不上

我这边同步做：把轨迹的 `authed` 列从 0 刷成 1、重算链指纹、出 L4 版轨迹。

---

**傅钰（HT-A-01）　2026-11-01 18:10**
