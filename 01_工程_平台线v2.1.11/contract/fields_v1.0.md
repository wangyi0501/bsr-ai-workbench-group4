# 黑桃组 · 字段与接口契约 v1.0

> **冻结时间：2026-11-01 17:30 · G1 闸口**
> 维护人：傅钰（A｜统筹与集成）｜复核：周易
> 依据：《学生任务书》八、数据说明与知识库文档（p33–p34）、附表 1–4、附表 13–14
> 配套文件：`schema_v1.0.sql`（可直接执行建库）

---

## 〇、先看这三条，看完再往下

**规则 1｜字段只增不改。** 17:30 之后，可以给表加新字段，**不许改名、不许改类型、不许删字段**。要加字段，在群里报一句「表名.字段名 类型 用途」，傅钰加进本文档并升版本号。

**规则 2｜各模块不许直接碰数据库。** 所有人只通过下面 5 个函数读写。谁绕过函数直接写 SQL，谁负责合并时的全部冲突。

**规则 3｜空值就是空值。** 空负责人、空日期存 `NULL`。**不存空字符串、不填默认值、不显示 1970 或 Invalid Date。** 界面上显示「待确认」。这条直接对 U04 用例，写错了就是扣分。

---

## 一、统一的 5 个数据接口

无论最终走 Python 还是 JS，函数名、参数、返回值必须完全一致：

| 函数 | 签名 | 说明 | 谁用 |
|---|---|---|---|
| `list` | `list(table, filters={}, sort=null, limit=null) → list[dict]` | 条件查询，filters 为等值字典 | 全部模块 |
| `get` | `get(table, pk_dict) → dict \| None` | 按主键取单条 | 全部模块 |
| `upsert` | `upsert(table, row, changed_by) → {"action":"insert"\|"update","id":...}` | 有则更新、无则插入；**自动写 material_history** | 任务/物资/日志/知识 |
| `remove` | `remove(table, pk_dict, changed_by) → bool` | 按主键删除 | 任务/物资 |
| `query` | `query(sql, params=()) → list[dict]` | 只读复杂查询（统计、聚合） | 总览/周报 |

**约束**：
- `upsert` / `remove` 是**唯一**的写入口，写入自动记 `app_meta` 变更时间。
- `remove` 前必须在界面弹确认并显示被删对象标题（U01 考点）。
- `query` 只允许 `SELECT`，执行 `INSERT/UPDATE/DELETE` 一律报错。

---

## 二、12 张表速查

| # | 表名 | 主键 | 数据来源 | 行数基准 | 归属 |
|---|---|---|---|---|---|
| 1 | `projects` | `project_id` | 附表 1 | **2** | 王爱红 |
| 2 | `tasks` | `task_id` | 附表 2（9 行→**8 条**） | **8** | 王爱红 |
| 3 | `logs` | `log_id` | 附表 3 | **6** | 王文娇 |
| 4 | `resources` | `resource_id` | 附表 4 | **4** | 王文娇 |
| 5 | `materials` | `material_id` | 附表 5（11 行→**10 个 ID**） | **10** | 王丹 |
| 6 | `material_history` | `id` 自增 | 系统生成 | 动态 | 王丹 |
| 7 | `members` | `member_id` | 附表 6 | **12**（演示批次 DEMO-V100 另有 100 条，可一键清理，不计入基准） | 王丹 |
| 8 | `knowledge` | **(`knowledge_id`,`version`)** | 附表 7 + 6 个 md | **7 版本 / 6 个 ID** | 李海峰 |
| 9 | `import_batches` | `batch_id` | 系统生成 | 动态 | 王丹 |
| 10 | `report_packs` | `pack_id` | 系统生成 | 动态 | 王文娇 |
| 11 | `reports` | `report_id` | 系统生成 | 动态 | 王文娇 |
| 12 | `app_meta` | `key` | 系统生成 | 6 | 傅钰 |

**这组数字是六项核对的基准**，U05/U06 恢复后必须完全一致：

> 项目 **2** ｜ 任务 **8** ｜ 日志 **6** ｜ 资料 **4** ｜ 知识版本 **7** ｜ 物资 **10**

---

## 三、字段清单

### 1. `projects` 项目（2 条）

| 字段 | 类型 | 必填 | 约束 | 来源列 |
|---|---|---|---|---|
| `project_id` | TEXT | 是 | 主键 | project_id |
| `name` | TEXT | 是 | | 名称 |
| `goal` | TEXT | 否 | | 目标 |
| `start_date` | TEXT | 否 | `YYYY-MM-DD`，空=NULL | 开始日期 |
| `due_date` | TEXT | 否 | 同上 | 截止日期 |
| `status` | TEXT | 否 | 建议值：进行中／已完成／已暂停 | 状态 |
| `is_demo` | INTEGER | 是 | 默认 1 | is_demo |
| `created_at` | TEXT | 是 | 系统时间 | — |

### 2. `tasks` 任务（8 条）

| 字段 | 类型 | 必填 | 约束 | 来源列 |
|---|---|---|---|---|
| `task_id` | TEXT | 是 | **主键**（去重键） | task_id |
| `project_id` | TEXT | 是 | 外键 → projects | project_id |
| `title` | TEXT | 是 | | 标题 |
| `owner` | TEXT | 否 | **空=NULL，禁止填空串** | 负责人 |
| `due_date` | TEXT | 否 | `YYYY-MM-DD`，空=NULL | 截止日期 |
| `priority` | TEXT | 否 | `高`\|`中`\|`低` | 优先级 |
| `status` | TEXT | 是 | `待开始`\|`进行中`\|`已完成`\|`待确认` | 状态 |
| `updated_at` | TEXT | 是 | **源数据时间戳，去重依据** | updated_at |
| `is_demo` | INTEGER | 是 | 默认 1 | is_demo |
| `batch_id` | TEXT | 否 | 导入批次号 | — |
| `created_at` | TEXT | 是 | 系统时间 | — |

> ⚠️ **最大的坑**：`updated_at` 是**源数据里的时间**，不是"这条记录被编辑的时间"。别拿它当"最后修改时间"显示给用户。系统编辑时间不在本表记录，看 `import_batches.imported_at`。

### 3. `logs` 工作日志（6 条）

| 字段 | 类型 | 必填 | 约束 |
|---|---|---|---|
| `log_id` | TEXT | 是 | 主键 |
| `log_date` | TEXT | 是 | **列名叫 log_date，不叫 date**（date 是 SQL 关键字） |
| `project_id` | TEXT | 否 | 外键 |
| `task_id` | TEXT | 否 | 外键，可空 |
| `content` | TEXT | 是 | 工作内容 |
| `evidence_id` | TEXT | 否 | 如 RES03 |
| `status` | TEXT | 否 | `已完成`\|`进行中`\|`待确认` |
| `is_demo` | INTEGER | 是 | 默认 1 |
| `in_weekly` | INTEGER | 是 | **默认 0**，1=已勾选进周报选材 |
| `batch_id` | TEXT | 否 | |
| `created_at` | TEXT | 是 | |

### 4. `resources` 资料索引（4 条）

| 字段 | 类型 | 必填 |
|---|---|---|
| `resource_id` | TEXT | 是（主键） |
| `project_id` | TEXT | 否（外键） |
| `title` | TEXT | 是 |
| `body` | TEXT | 否 |
| `source` | TEXT | 否 |
| `is_demo` | INTEGER | 是 |
| `batch_id` | TEXT | 否 |

### 5. `materials` 物资台账（10 个 ID）

| 字段 | 类型 | 必填 | 约束 |
|---|---|---|---|
| `material_id` | TEXT | 是 | **主键**（去重键） |
| `name` | TEXT | 是 | |
| `category` | TEXT | 否 | |
| `qty` | REAL | 是 | **与 unit 成对，禁止跨单位求和** |
| `unit` | TEXT | 是 | 台/个/套/件/顶/张 |
| `status` | TEXT | 否 | `已登记完好`\|`待检`（**待检不得显示为可借用**） |
| `location` | TEXT | 否 | 库位 |
| `owner` | TEXT | 否 | **空=NULL=未知**（M07 即此） |
| `check_date` | TEXT | 否 | 盘点日期 |
| `updated_at` | TEXT | 是 | 源数据时间戳，去重依据 |
| `is_demo` | INTEGER | 是 | |
| `batch_id` | TEXT | 否 | |
| `created_at` | TEXT | 是 | |

### 6. `material_history` 变更留痕

| 字段 | 类型 | 说明 |
|---|---|---|
| `id` | INTEGER | 自增主键 |
| `material_id` | TEXT | 必填 |
| `field` | TEXT | 变更字段名：qty／status／owner |
| `old_value` | TEXT | 旧值 |
| `new_value` | TEXT | 新值 |
| `batch_id` | TEXT | 来源批次 |
| `changed_at` | TEXT | 系统时间 |
| `changed_by` | TEXT | 操作人 |

### 7. `members` 队员名册（12 条）

| 字段 | 类型 | 必填 |
|---|---|---|
| `member_id` | TEXT | 是（主键） |
| `name_code` | TEXT | 是 |
| `duty_role` | TEXT | 否 |
| `training_intent` | TEXT | 否 |
| `device_ready` | TEXT | 否（含「待确认」） |
| `is_demo` | INTEGER | 是 |
| `batch_id` | TEXT | 否 |

**v2.1.9 新增档案字段**（口径对齐旧平台 `.116`「账号管理」，两边可互导；按规则 5「只增不改」登记）

| 字段 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `gender` | TEXT | 否 | 性别（男 / 女） |
| `education` | TEXT | 否 | 学历（高中 / 中专 / 大专 / 本科 / 硕士） |
| `unit` | TEXT | 否 | 所属单位 |
| `phone` | TEXT | 否 | 联系电话（11 位；演示数据一律虚拟号段） |
| `post` | TEXT | 否 | 搜救岗位（搜救组长 / 破拆 / 绳索 / 水域 / 医疗急救 / 通信保障 / 后勤保障 / 驾驶员 / 信息员） |
| `function_tag` | TEXT | 否 | 职能（现场指挥 / 技术操作 / 信息支撑 / 后勤保障） |
| `ability` | TEXT | 否 | 能力标签，顿号分隔（绳索、破拆、水域、无人机、急救、驾驶、AI 工具、无线电） |
| `cert` | TEXT | 否 | 证件 / 资质（红十字救护员证 / 应急救援员五级 / 无人机驾驶员证 / 无线电操作证 / 无） |
| `joined_at` | TEXT | 否 | 入队日期 `YYYY-MM-DD`（走 DEF-008 日期校验） |
| `status` | TEXT | 否 | 在队 / 请假 / 离队，默认「在队」 |
| `remark` | TEXT | 否 | 备注 |
| `updated_at` | TEXT | 否 | 档案更新时间，**由服务端推进**，不接受手填 |

> 名册（`members`）与登录账号（`team_members`）是两张表：名册记业务对象档案，账号管登录与口令。
> 「账号管理」页只维护名册档案，**不开号、不改口令**，避免把名册误当账号批权限。

### 8. `knowledge` 知识库

| 字段 | 类型 | 必填 | 约束 |
|---|---|---|---|
| `knowledge_id` | TEXT | 是 | **复合主键之一** |
| `version` | TEXT | 是 | **复合主键之一**，v1／v2 |
| `title` | TEXT | 是 | |
| `category` | TEXT | 否 | 6 类 |
| `version_status` | TEXT | 是 | `当前有效`\|`历史`（**只有一条能是"当前有效"**） |
| `update_date` | TEXT | 否 | |
| `file_name` | TEXT | 否 | |
| `source` | TEXT | 否 | |
| `doc_type` | TEXT | 是 | `队务知识`\|`专业资料` |
| `lang` | TEXT | 否 | zh／en |
| `pages` | INTEGER | 否 | 专业资料必填 |
| `file_path` | TEXT | 否 | 「打开原文」指向此 |
| `body` | TEXT | 否 | **档务 md 全文；专业资料 PDF 留空** |
| `is_demo` | INTEGER | 是 | |
| `batch_id` | TEXT | 否 | |

> ⚠️ 主键是 `(knowledge_id, version)` **复合键**。用 `knowledge_id` 单键查询会拿到两行（KB02）。

### 9–12. 支撑表

`import_batches`、`report_packs`、`reports`、`app_meta` 四张表的完整字段见 `schema_v1.0.sql`。`app_meta` 已占用 6 个键（`schema_version`／`init_done`／`sample_cleared`／`active_namespace`／`last_backup_at`／`system_date_override`），**其他人不得新增同名键**。

---

## 四、枚举封版（不得自行扩展）

| 字段 | 允许值 | 依据 |
|---|---|---|
| `tasks.status` | 待开始 · 进行中 · 已完成 · 待确认 | 任务书 p33 明文限定 |
| `tasks.priority` | 高 · 中 · 低 | 任务书 p33 明文限定 |
| `materials.status` | 已登记完好 · 待检 | 附表 5 实际值 |
| `knowledge.version_status` | 当前有效 · 历史 | 附表 7 实际值 |
| `logs.status` | 已完成 · 进行中 · 待确认 | 附表 3 实际值 |
| `report_packs.status` | 待执行 · 已导回 · 已校验 · 已采纳 | 状态机，只能单向推进 |

**状态双编码**：界面上状态必须「颜色 + 文字」同时呈现，不能只用颜色区分（无障碍要求，王爱红负责）。

---

## 五、去重规则（U03 / M-T01 的判定依据）

**统一规则：按业务主键去重，取 `updated_at` 最大的一条。同时刻不同值时标「冲突待确认」，不自动选一边。**

| 场景 | 主键 | 结果 |
|---|---|---|
| 重复导入任务 CSV（9 行） | `task_id` | K02 两行合一 → 取 `2026-10-29T18:00` 那行（**进行中 / 截止 2026-10-30**）→ 总 **8 条** |
| 重复导入物资 CSV（11 行） | `material_id` | M03 两行合一 → 取 `2026-10-30T11:00` 那行（**6 台**）→ 总 **10 个 ID** |
| 同一批导第二次 | 同上 | **行数不增**，`import_batches` 记一行 `rows_inserted=0` |

**导入必须三步走**：预览 → 提示重复与冲突 → 接受/跳过留记录。不许「一按就进库」。

---

## 六、九区 → 表 → 负责人

| # | 功能区 | 读写的表 | 负责人 | 不碰 |
|---|---|---|---|---|
| 1 | 工作总览 | `query` 聚合 tasks/logs/materials | 王爱红 | — |
| 2 | 任务中心 | `tasks` | 王爱红 | materials |
| 3 | 项目管理 | `projects` `tasks`（只读） | 王爱红 | — |
| 4 | 知识库 | `knowledge` | 李海峰 | tasks |
| 5 | 物资台账 | `materials` `material_history` | 王丹 | tasks |
| 6 | 工作日志 | `logs` | 王文娇 | materials |
| 7 | AI 周报 | `report_packs` `reports` `logs`（只读）`knowledge`（只读） | 王文娇 | tasks |
| 8 | 数据导入 | `import_batches` + 各业务表写入 | 王丹 | 知识库正文导入归李海峰 |
| 9 | 设置与备份 | `app_meta` + 全库导出/导入 | 傅钰 | 业务表 |

**共享只读**：`projects`、`tasks` 所有模块可读，只有王爱红可写。

---

## 七、模块关系图

```
                        ┌─────────────────┐
                        │  app_meta       │  init_done / namespace
                        │  （傅钰独写）    │  last_backup_at
                        └────────┬────────┘
                                 │ 全局开关
        ┌────────────────────────┼────────────────────────┐
        │                        │                        │
   ┌────▼─────┐            ┌─────▼──────┐          ┌──────▼──────┐
   │ 设置与备份│            │  数据导入   │          │  工作总览    │
   │ （傅钰）  │            │  （王丹）   │          │  （王爱红）  │
   └────┬─────┘            └─────┬──────┘          └──────┬──────┘
        │ 导出/导入全库           │ 写 tasks/materials     │ 只读聚合
        │                        │                        │
        │        ┌───────────────┼───────────────┐        │
        │        │               │               │        │
   ┌────▼────┐ ┌─▼──────┐  ┌─────▼─────┐  ┌──────▼────┐   │
   │实现：傅钰│ │tasks   │  │materials  │  │  logs     │◄──┘
   │取证：周易│ │projects│  │+history   │  │           │
   └─────────┘ │（王爱红）│  │（王丹）   │  │（王文娇） │
               └────┬───┘  └─────┬─────┘  └──────┬────┘
                    │            │               │
                    │            │        ┌──────▼──────┐
                    │            │        │  AI 周报     │
                    │            │        │  （王文娇）  │
                    │            │        └──────┬──────┘
                    │            │               │ 引用
                    │            │        ┌──────▼──────┐
                    │            │        │ knowledge   │
                    │            │        │ （李海峰）   │
                    │            │        └─────────────┘
                    │            │
                    └────────────┴──── 全部读写经 5 个函数，不直连库
```

**关键约束**：
- 「AI 周报」只能**读** `logs` 与 `knowledge`，不能改写它们的状态。周报说某任务已完成，不等于任务真的完成（任务书 p33 明文）。
- 「数据导入」是 `tasks`/`materials` 的**唯一**批量写入口，个人模块的增删改走 `upsert`/`remove`。
- 「设置与备份」可以导出全库，但**不得**直接修改业务表内容。

---

## 八、备份与隔离恢复的命名空间设计

| 项 | 规则 |
|---|---|
| 命名空间 | `main`（正式）／`restore_YYYYMMDD`（恢复演练） |
| 导出文件名 | `backup_黑桃_YYYYMMDD_HHMM_v<版本>.json` |
| 导出内容 | `meta` + 12 张表全量 + `row_counts`（六项基数） |
| 恢复方式 | **导入为新空间，不覆盖 main**（覆盖就不叫"隔离"） |
| 物理隔离 | 备份文件与恢复库放在 `90_隔离恢复测试/`，与正式库不同目录 |
| 恢复后必须核对 | 项目 2／任务 8／日志 6／资料 4／知识版本 7／物资 10，抽查 M03=6 台、K02=进行中 |

---

## 九、冲突仲裁

| 情形 | 处理 |
|---|---|
| 两人都要加字段 | 加，各自字段名不得重复；傅钰登记进本文档 |
| 字段名有争议 | **以本文档为准**，17:30 后不改名 |
| 数据类型有争议 | TEXT 存日期（`YYYY-MM-DD`），TEXT 存时间戳（ISO8601 带时区） |
| 空值处理有争议 | 一律 `NULL`，显示层转「待确认」 |
| 发现契约本身有错 | 群里报，傅钰改 + 升版本号 + 记 `04_过程/版本与变更`，**不许自行绕过** |

---

## 十、每个模块的最低自测（合并前必须自己跑过）

| 模块 | 自测三件事 |
|---|---|
| 任务/项目 | 新增→改标题→改状态→删除，四处都生效且删除前弹确认显标题 |
| 知识库 | 搜「先登记」命中 KB02@v2 正文；KB02 两个版本都能打开；无命中显示「待补充」不编造 |
| 物资 | 导两次不增行；M03 显示 6 台；M07 责任人显示「待确认」；M04/M07 在待检筛选里 |
| 日志/AI | 勾选两条日志生成任务包，包内不含未勾选项；错误来源 ID 被拒收 |
| 导入 | 预览 → 冲突提示 → 接受/跳过，三步都有界面 |
| 设置 | 导出→改数据→导入→数据回滚到导出时状态 |

---

**版本历史**

| 版本 | 时间 | 变更 | 变更人 |
|---|---|---|---|
| v1.0 | 2026-11-01 17:30 | 初版冻结：12 张表、5 个接口、6 条枚举、去重规则、命名空间设计 | 傅钰 |
