# 黑桃组 · 救援机构 AI 工作台 · 工程说明

> 契约版本 v1.0 ｜ 2026-11-01 17:30 冻结
> 维护：傅钰（A｜统筹与集成）｜复核：周易（F）

---

## 一、怎么启动

**Windows**：双击 `01_工程/启动.bat`
**macOS / Linux**：在终端执行 `sh 01_工程/启动.command`
**手动**：

```bash
cd 01_工程
python app/server.py          # 默认 http://127.0.0.1:8765，被占用会自动往后找
```

浏览器打开终端里打印的地址。**不要双击 html 文件**——页面必须通过 HTTP 服务访问，否则接口全部失效。

运行环境：只需 Python 3.10+，**零依赖、不联网、不需要任何密钥**。

---

## 二、目录结构

```
黑桃_救援机构AI工作台_最终版/
├── 01_工程/                     ← 代码，本次交付的可运行版本
│   ├── 启动.bat / 启动.command
│   ├── app/
│   │   ├── server.py            HTTP 路由（只转发，不写业务规则）
│   │   ├── store.py             ★ 唯一数据入口，5 个函数
│   │   └── static/
│   │       ├── index.html       九区导航壳
│   │       ├── app.js           路由 + 九个视图（各模块负责人替换自己的 render）
│   │       └── style.css        基础样式（王爱红用 tokens.css 覆盖）
│   ├── contract/                ★ 字段契约（冻结件，只增不改）
│   │   ├── fields_v1.0.md
│   │   └── schema_v1.0.sql
│   └── scripts/build_seed.py    从原始只读副本构建种子库 + 契约自检
├── 02_数据/
│   ├── 00_原始只读/             ★ 分发包原件 17 个，只读，禁止改动
│   ├── 10_工作副本/workbench.db  ★ 唯一业务数据库（SQLite）
│   └── 90_备份/
├── 03_AI证据/                   任务包、指令、原始输出、校验、采纳
├── 04_过程/                     分工表、操作记录、复核、变更、日报
├── 05_交接/                     中文使用说明
├── evidence/YS01–YS05/          五类验收证据
└── 90_隔离恢复测试/             ★ 备份文件与恢复后的库放这里（隔离的物理证据）
```

---

## 三、五条必须记住的规则

**1. 只改自己目录里的文件。** 公共件归属：`index.html`／`nav.js`／`store.py`／`app_meta` 归傅钰，`style.css` 归王爱红。

**2. 只走 5 个函数，不直接连数据库。**
```python
store.list(table, filters, sort, limit)
store.get(table, pk)
store.upsert(table, row, changed_by)
store.remove(table, pk, changed_by)
store.query(sql, params)      # 只读
```
绕过函数直接写 SQL 的，合并时自己解决全部冲突。

**3. 空值就是空值。** 空负责人、空日期存 `NULL`，界面显示「待确认」。**不填空字符串、不填默认值、不显示 1970 或 Invalid Date。**

**4. 去重按业务主键取 `updated_at` 最新。** 不按行号，不按导入顺序。同时刻不同值标「冲突待确认」，不自动选边。

**5. 字段只增不改。** 要加字段，在群里报「表名.字段名 类型 用途」，傅钰登记并升版本号。

> ⚠️ 已知坑：`store.py` 导出的 `list()` 会遮蔽 Python 内置 `list`。**在该模块内部一律用 `_py_list()`**，别写裸 `list(...)`。

---

## 四、六项核对基准

任何一次恢复、合并之后，这六个数必须完全一致：

| 项目 | 任务 | 日志 | 资料 | 知识版本 | 物资 |
|---|---|---|---|---|---|
| **2** | **8** | **6** | **4** | **7**（6 个逻辑 ID） | **10** |

抽查两项：**M03 = 6 台** ｜ **K02 = 进行中 / 2026-10-30**

设置页有「执行恢复核对」按钮，一键跑完这 8 项并给出逐条判定。

---

## 五、谁改哪个文件

| 代号 | 姓名 | 可改 | 只读 |
|---|---|---|---|
| A | 傅钰 | `server.py` `store.py` `index.html` `app.js`(路由部分) `contract/*` `scripts/*` | — |
| B | 李海峰 | `app.js` 的 `renderKB()` 及知识库相关接口 | `store.py` |
| C | 王爱红 | `style.css`、`app.js` 的 `renderDashboard/Tasks/Projects()` | `store.py` |
| D | 王丹 | `app.js` 的 `renderImporter()`、导入器后端 | `store.py` |
| E | 王文娇 | `app.js` 的 `renderLogs/Report()`、周报后端 | `store.py` |
| F | 周易 | `test/` `evidence/`（**不碰业务代码**） | 全部 |

> 同一个 `app.js` 有六个人要改会冲突。**建议今晚 19:00 前把它按模块拆开**：
> `app.js` 保留路由与工具函数，各模块写到 `views/tasks.js` 等独立文件，`index.html` 里依次引入。

---

## 六、常见问题

**Q：端口 8765 被占用？**
A：不用管，脚本会自动往后找（8766、8767…），终端里打印的地址就是实际地址。

**Q：数据库被我改坏了？**
A：跑 `python scripts/build_seed.py` 重建，会回到原始基准并自动自检。**原始文件不会被改动。**

**Q：页面白屏？**
A：按 F12 看 Console。最常见是没通过 HTTP 服务打开（双击了 html）。

**Q：备份怎么导？**
A：设置页点「导出当前数据库」，得到 `backup_黑桃_YYYYMMDD_HHMM_v0.9.json`，**另存到 `90_隔离恢复测试/` 目录**。
