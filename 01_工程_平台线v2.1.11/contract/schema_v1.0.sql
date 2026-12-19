-- =============================================================
-- 黑桃组 · 救援机构 AI 工作台 · 字段契约 v1.0
-- 定稿时间：2026-11-01 17:30（G1 契约冻结）
-- 维护人：傅钰（A｜统筹与集成）
-- 规则：本文冻结后【字段只增不改、不改名、不改类型】
-- 依据：《WorkBuddy 两天同题挑战赛·学生任务书》八、数据说明（p33–p34）、附表 1–4、附表 13–14
-- 引擎：SQLite 3（Python 3.13 内置 sqlite3 模块，零安装）
-- 编码：UTF-8 无 BOM
-- =============================================================
PRAGMA journal_mode = WAL;
PRAGMA foreign_keys = ON;

-- =============================================================
-- 一、业务核心表（7 张，直接映射原始 CSV）
-- =============================================================

-- 1) projects 项目  ← 03_模拟项目与任务数据/01_项目.csv
-- 记录数：2（P01/P02）
CREATE TABLE IF NOT EXISTS projects (
  project_id  TEXT PRIMARY KEY,                 -- 业务主键，如 P01
  name        TEXT NOT NULL,                    -- 名称
  goal        TEXT,                             -- 目标
  start_date  TEXT,                             -- 开始日期 YYYY-MM-DD，空=NULL
  due_date    TEXT,                             -- 截止日期 YYYY-MM-DD，空=NULL
  status      TEXT,                             -- 项目状态（未限定枚举，建议：进行中/已完成/已暂停）
  is_demo     INTEGER NOT NULL DEFAULT 1,       -- 1=模拟数据
  created_at  TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);

-- 2) tasks 任务  ← 03_模拟项目与任务数据/02_任务_含重复与缺失.csv
-- 原始 9 行 → 去重后 8 条（K02 两行合一）
-- ⚠️ updated_at 是【源数据字段】，用于去重取最新，不是系统编辑时间！
CREATE TABLE IF NOT EXISTS tasks (
  task_id     TEXT PRIMARY KEY,                 -- 业务主键，如 K02
  project_id  TEXT NOT NULL REFERENCES projects(project_id),
  title       TEXT NOT NULL,                    -- 标题
  owner       TEXT,                             -- 负责人，空=NULL（禁止填空串或默认值）
  due_date    TEXT,                             -- 截止日期，空=NULL（禁止填 1970-01-01）
  priority    TEXT CHECK (priority IN ('高','中','低')),
  status      TEXT NOT NULL CHECK (status IN ('待开始','进行中','已完成','待确认')),
  updated_at  TEXT NOT NULL,                    -- 源数据时间戳，去重依据，ISO8601 带时区
  is_demo     INTEGER NOT NULL DEFAULT 1,
  batch_id    TEXT,                             -- 来源导入批次
  created_at  TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);
CREATE INDEX IF NOT EXISTS idx_tasks_project ON tasks(project_id);
CREATE INDEX IF NOT EXISTS idx_tasks_status  ON tasks(status);

-- 3) logs 工作日志  ← 03_模拟项目与任务数据/03_工作日志.csv
-- 记录数：6（LOG01–LOG06）
-- ⚠️ 列名用 log_date，不用 date（date 为 SQL 关键字，易错）
CREATE TABLE IF NOT EXISTS logs (
  log_id      TEXT PRIMARY KEY,                 -- 如 LOG02
  log_date    TEXT NOT NULL,                    -- 日期 YYYY-MM-DD
  project_id  TEXT REFERENCES projects(project_id),
  task_id     TEXT REFERENCES tasks(task_id),   -- 可空
  content     TEXT NOT NULL,                    -- 工作内容
  evidence_id TEXT,                             -- 证据ID，如 RES03
  status      TEXT CHECK (status IN ('已完成','进行中','待确认')),
  is_demo     INTEGER NOT NULL DEFAULT 1,
  in_weekly   INTEGER NOT NULL DEFAULT 0,       -- 是否加入周报选材：1=已勾选
  batch_id    TEXT,
  created_at  TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);
CREATE INDEX IF NOT EXISTS idx_logs_date ON logs(log_date);

-- 4) resources 资料索引  ← 03_模拟项目与任务数据/04_资料索引.csv
-- 记录数：4（RES01–RES04）
CREATE TABLE IF NOT EXISTS resources (
  resource_id TEXT PRIMARY KEY,                 -- 如 RES01
  project_id  TEXT REFERENCES projects(project_id),
  title       TEXT NOT NULL,
  body        TEXT,                             -- 正文
  source      TEXT,                             -- 来源
  is_demo     INTEGER NOT NULL DEFAULT 1,
  batch_id    TEXT
);

-- 5) materials 物资台账  ← 04_队员与物资数据/01_物资台账_含更新.csv
-- 原始 11 行 → 去重后 10 个 ID（M01–M10），M03 取 updated_at 最新 = 6 台
-- ⚠️ qty 与 unit 成对存储，【禁止跨单位求和】；"已登记完好"是记录状态，不代表专业检查合格
CREATE TABLE IF NOT EXISTS materials (
  material_id TEXT PRIMARY KEY,                 -- 如 M03
  name        TEXT NOT NULL,
  category    TEXT,
  qty         REAL NOT NULL,                    -- 数量（REAL，兼容后续小数）
  unit        TEXT NOT NULL,                    -- 单位（台/个/套/件/顶/张）
  status      TEXT CHECK (status IN ('已登记完好','待检')),
  location    TEXT,                             -- 库位，如 B01
  owner       TEXT,                             -- 责任人，空=NULL 表示未知（M07 即此情况）
  check_date  TEXT,                             -- 盘点日期
  updated_at  TEXT NOT NULL,                    -- 源数据时间戳，去重依据
  is_demo     INTEGER NOT NULL DEFAULT 1,
  batch_id    TEXT,
  created_at  TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);
CREATE INDEX IF NOT EXISTS idx_materials_status ON materials(status);

-- 6) material_history 物资变更留痕
-- 依据任务书 p34「保留旧记录与更新来源」
CREATE TABLE IF NOT EXISTS material_history (
  id          INTEGER PRIMARY KEY AUTOINCREMENT,
  material_id TEXT NOT NULL,
  field       TEXT NOT NULL,                    -- 变更字段：qty / status / owner / unit ...
  old_value   TEXT,
  new_value   TEXT,
  batch_id    TEXT,
  changed_at  TEXT NOT NULL DEFAULT (datetime('now','localtime')),
  changed_by  TEXT
);
CREATE INDEX IF NOT EXISTS idx_mh_material ON material_history(material_id);

-- 7) members 模拟队员名册  ← 04_队员与物资数据/02_模拟队员名册.csv
-- 记录数：12（业务对象，非参赛名单）
CREATE TABLE IF NOT EXISTS members (
  member_id       TEXT PRIMARY KEY,             -- 如 V001
  name_code       TEXT NOT NULL,                -- 姓名代号
  duty_role       TEXT,                         -- 队务角色
  training_intent TEXT,                         -- 培训意向
  device_ready    TEXT,                         -- 设备准备（含"待确认"）
  is_demo         INTEGER NOT NULL DEFAULT 1,
  batch_id        TEXT,
  -- v2.1.9 队员档案（对齐旧平台 .116「账号管理」字段口径，便于两边互导；迁移脚本会补列）
  gender          TEXT DEFAULT '',              -- 性别
  education       TEXT DEFAULT '',              -- 学历
  unit            TEXT DEFAULT '',              -- 所属单位
  phone           TEXT DEFAULT '',              -- 联系电话（演示数据一律虚拟号）
  post            TEXT DEFAULT '',              -- 搜救岗位
  function_tag    TEXT DEFAULT '',              -- 职能
  ability         TEXT DEFAULT '',              -- 能力（专业标签，逗号分隔）
  cert            TEXT DEFAULT '',              -- 证件 / 资质
  joined_at       TEXT DEFAULT '',              -- 入队日期（YYYY-MM-DD）
  status          TEXT DEFAULT '在队',           -- 在队 / 请假 / 离队
  remark          TEXT DEFAULT '',              -- 备注
  updated_at      TEXT DEFAULT ''               -- 档案更新时间
);

-- 8) knowledge 知识索引（含正文）  ← 05_模拟队务知识文档/00_知识索引.csv + 6 个 md
-- 原始 7 行 = 6 个逻辑 ID（KB02 有 v1/v2 两个版本）
-- ⚠️ 主键是 (knowledge_id, version) 复合键，不是 knowledge_id 单键！
CREATE TABLE IF NOT EXISTS knowledge (
  knowledge_id   TEXT NOT NULL,                 -- 如 KB02
  version        TEXT NOT NULL,                 -- 如 v1 / v2
  title          TEXT NOT NULL,
  category       TEXT,                          -- 培训管理/物资管理/队务管理/复盘与报告/资料归档/AI使用
  version_status TEXT NOT NULL CHECK (version_status IN ('当前有效','历史')),
  update_date    TEXT,
  file_name      TEXT,
  source         TEXT,
  doc_type       TEXT NOT NULL DEFAULT '队务知识' CHECK (doc_type IN ('队务知识','专业资料')),
  lang           TEXT DEFAULT 'zh',             -- zh / en
  pages          INTEGER,                       -- 页数（专业资料必填）
  file_path      TEXT,                          -- 原文相对路径，"打开原文"指向此处
  body           TEXT,                          -- 正文：队务知识 md 全文；专业资料 PDF 留空
  is_demo        INTEGER NOT NULL DEFAULT 1,
  batch_id       TEXT,
  PRIMARY KEY (knowledge_id, version)
);
CREATE INDEX IF NOT EXISTS idx_kb_status ON knowledge(version_status);

-- =============================================================
-- 二、支撑表（4 张，功能自建）
-- =============================================================

-- 9) import_batches 导入批次
-- 依据任务书 p33「同一批次导入需预览、提示重复与冲突、给出接受/跳过记录」
CREATE TABLE IF NOT EXISTS import_batches (
  batch_id      TEXT PRIMARY KEY,               -- 形如 IMP_20261101_1930_01
  imported_at   TEXT NOT NULL DEFAULT (datetime('now','localtime')),
  file_name     TEXT NOT NULL,
  target_table  TEXT NOT NULL,                  -- tasks / materials / knowledge ...
  rows_total    INTEGER NOT NULL DEFAULT 0,
  rows_inserted INTEGER NOT NULL DEFAULT 0,
  rows_updated  INTEGER NOT NULL DEFAULT 0,
  rows_skipped  INTEGER NOT NULL DEFAULT 0,
  rows_conflict INTEGER NOT NULL DEFAULT 0,     -- 冲突（同时刻不同值）待人工确认数
  operator      TEXT,
  note          TEXT
);

-- 10) report_packs AI 任务包
-- 依据任务书 p33 周报选材窗口 2026-10-26 至 2026-10-30（含）
CREATE TABLE IF NOT EXISTS report_packs (
  pack_id      TEXT PRIMARY KEY,                -- 唯一包ID，形如 PACK_20261101_2105
  created_at   TEXT NOT NULL DEFAULT (datetime('now','localtime')),
  date_from    TEXT NOT NULL,                   -- 2026-10-26
  date_to      TEXT NOT NULL,                   -- 2026-10-30
  source_items TEXT NOT NULL,                   -- JSON 数组，如 ["LOG02","LOG05","KB04@v1"]
  instruction  TEXT,                            -- 发给模型的完整指令原文
  model        TEXT,                            -- 实际使用的模型标识
  status       TEXT NOT NULL DEFAULT '待执行'
               CHECK (status IN ('待执行','已导回','已校验','已采纳')),
  created_by   TEXT
);

-- 11) reports 周报
CREATE TABLE IF NOT EXISTS reports (
  report_id   TEXT PRIMARY KEY,
  pack_id     TEXT NOT NULL REFERENCES report_packs(pack_id),
  content     TEXT,                             -- 四段式周报正文
  raw_output  TEXT,                             -- 模型原始输出（逐字保留，禁止编辑）
  imported_at TEXT,
  adopted     INTEGER NOT NULL DEFAULT 0,       -- 0=未采纳 1=已采纳（未确认不得显示"已采纳"）
  verified_by TEXT,
  note        TEXT
);

-- 12) app_meta 系统元数据
CREATE TABLE IF NOT EXISTS app_meta (
  key        TEXT PRIMARY KEY,
  value      TEXT,
  updated_at TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);
-- 已占用键（其他人不得新增同名键）：
--   schema_version      当前 1.0
--   init_done           0/1，样例数据是否已初始化（一次性开关）
--   sample_cleared      0/1，样例数据是否已清理
--   active_namespace    main / restore_20261101 ...
--   last_backup_at      ISO8601
--   system_date_override 空 或 YYYY-MM-DD（模拟日期选择器，界面必须明确标注"模拟日期"）

-- =============================================================
-- 三、初始化元数据
-- =============================================================
INSERT OR IGNORE INTO app_meta(key,value) VALUES
  ('schema_version','1.0'),
  ('init_done','0'),
  ('sample_cleared','0'),
  ('active_namespace','main'),
  ('last_backup_at',''),
  ('system_date_override','');
