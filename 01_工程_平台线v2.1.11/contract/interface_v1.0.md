# 黑桃组 · 前后端接口契约 v1.0（六人共用，17:00 冻结）

> 定版：2026-11-01 16:55　｜　出表：傅钰（A）　｜　**变更须经傅钰，改一处群里说一句**
> 为什么要这张表：六个人并行开发，最容易出的不是"写不出来"，而是**各自猜字段、各自造接口、各自写死地址**，合并时对不上。凡本表未写的，一律先问，不要自己发明。

---

## 一、返回信封（所有接口统一，没有例外）

```json
{ "ok": true,  "data": <任意> }
{ "ok": false, "error": "人能看懂的中文原因" }
```

- 前端**不要**自己写 `fetch`。统一用 `core.js` 的 `API.get(path, params)` / `API.post(path, body)`，它已经把信封拆好了，你在视图里拿到的是 `data` 本身；失败会 `throw`，`router.js` 会接住并显示错误页。
- HTTP 状态码：参数/业务错误 400，未知接口 404，内部异常 500。前端只判 `ok`，不判数字。

---

## 二、接口清单（14 个，**只有一个来源**）

| 方法 | 路径 | 参数 | 返回 data | 谁在用 |
|---|---|---|---|---|
| GET | `/api/ping` | — | `{port, schema, lan[], host}` | 顶栏连接状态 |
| GET | `/api/overview` | — | 总览聚合（项目/任务/物资/日志计数） | dashboard |
| GET | `/api/list` | `table`、`filters`(JSON)、`sort`、`limit` | 行数组 | 除 settings 外全部 |
| GET | `/api/get` | `table`、`pk`(JSON) | 单行对象 | 详情页 |
| GET | `/api/counts` | — | `{表名: 行数}` | settings、校验 |
| GET | `/api/settings` | — | 路径/初始化标记/行数 | settings |
| GET | `/api/backups` | — | 备份目录列表 | settings |
| GET | `/api/verify` | — | 演练对账结果 | settings（U06） |
| POST | `/api/upsert` | `{table, row, changed_by}` | `{action:"insert"\|"update", row}` | C/D/E 三个模块的增改 |
| POST | `/api/remove` | `{table, pk, changed_by}` | `{removed:n}` | 任务/物资删除 |
| POST | `/api/query` | `{sql, params}` | 结果数组（**只读用途，禁 DDL**） | 高级查询，尽量别用 |
| POST | `/api/backup` | `{operator, note, version}` | manifest 对象 | settings |
| POST | `/api/drill` | `{backup_id, operator}` | 逐表对账 | settings（U06） |
| POST | `/api/clean_demo` | `{confirm:"CLEAN-DEMO", operator}` | 删除统计 | settings（U11） |

**不存在**的接口：`/api/ai_report`、`/api/kb_search`、`/api/import`。
- 知识库检索 = 前端拿到 `knowledge` 全量后在本地过滤（7 份正文，量极小，不需要后端检索接口）。
- 导入 = 前端解析 CSV 后，逐行走 `/api/upsert`，批次信息写 `import_batches` 表。
- AI 周报 = 前端渲染，AI 执行在 WorkBuddy 侧，**不经过本服务**。

---

## 三、表名白名单（12 张，写错就是 400）

`projects` `tasks` `logs` `resources` `materials` `material_history`
`members` `knowledge` `import_batches` `report_packs` `reports` `app_meta`

字段定义见 `contract/fields_v1.0.md`。**主键**：项目 `project_id`、任务 `task_id`、物资 `material_id`、知识 `kb_id` + `version`、日志 `log_id`。

---

## 四、视图函数契约（一人一个文件，签名固定）

```js
// 每个 views/xxx.js 只导出这一个函数，名字与 router.js 的 import 完全一致
export async function renderXxx(container) {
  container.innerHTML = '<div class="loading">加载中…</div>';  // 或直接渲染
  const rows = await API.get('/list', { table: 'tasks' });
  container.innerHTML = `...`;
}
```

**四条禁令**（违反会互相踩）：
1. **不许改骨架**：`index.html` 的 `#view` 之内的内容是你的地盘，`#view` 以外（导航、顶栏、侧栏）一个字都不许动。
2. **不许写端口/域名**：`fetch` 都不许写，更不许出现 `8080`/`8765`/`localhost`。审核会问"换台机器还能跑吗"。
3. **不许在 JS 里内联 `<style>` 或 `style="..."` 大段样式**：要新样式找傅钰加到 `style.css`，否则六个人的样式会互相覆盖。
4. **不许自己造弹窗组件**：删除确认用 `confirm()` 或 `.phase` 面板；`toast()` 已在 `core.js`，直接用。

---

## 五、可复用的公共工具（`core.js`，别重复实现）

| 名字 | 用途 | 说明 |
|---|---|---|
| `API.get` / `API.post` | 调接口 | 已拆信封 |
| `esc(s)` | HTML 转义 | 拼接字符串时**必须**过一遍，否则 XSS 且会串标签 |
| `nz(v)` | 空值显示「待确认」 | 契约规则：不显示空字符串、不显示 1970 |
| `tag(v)` | 状态标签 | 已内置 `.tag-<状态>` 双编码（颜色 + 文字） |
| `toast(msg, isErr)` | 轻提示 | 2.6 秒自动消失 |
| `stripTime(ts)` | 时间截到分钟 | 展示统一格式 |

状态值限定五种：`未开始` `进行中` `已完成` `待确认` `已暂停`。**新增状态必须先说**，因为 `style.css` 的颜色映射是按这五个写的。

---

## 六、时间节点与接口的关系（谁卡谁）

| 时点 | 谁先动 | 谁在等 | 提前给的"解药" |
|---|---|---|---|
| 17:30 | 王爱红交 tokens | C/D/E 都要用颜色 | 先用 `style.css` 现有配色，不阻塞 |
| 19:00 | C 交任务中心 C 版 | 傅钰合并 | 接口已就绪，C 不用等任何人 |
| 21:40 | D 交导入器、E 交日志 | 傅钰合并 | 导入走 `/api/upsert`，无需新接口 |
| 22:40 | 全部交齐 → 冻结 | 周易开测 | **22:40 后不再接新代码**，只修缺陷 |

---

## 七、改了契约怎么办

1. 群里说：改哪个接口、加什么字段、为什么必须改。
2. 傅钰更新本文件版本号（v1.0 → v1.1）并在变更记录里留一行。
3. **受影响的视图由傅钰统一通知**，不要指望别人自己发现。

> 一句话：**契约先行，各写各的，合并窗口只做拼装不做修bug。**
