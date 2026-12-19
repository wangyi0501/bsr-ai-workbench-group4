/* 黑桃组 · 工作台前端 · 路由 router.js
   维护：傅钰（A）｜新增功能区在这里注册一行即可
   ---------------------------------------------------------------- */
import { renderDashboard } from './views/dashboard.js';
import { renderTasks } from './views/tasks.js';
import { renderProjects } from './views/projects.js';
import { renderKB } from './views/kb.js';
import { renderMaterials } from './views/materials.js';
import { renderLogs } from './views/logs.js';
import { renderReport } from './views/report.js';
import { renderImporter } from './views/importer.js';
import { renderSettings } from './views/settings.js';
import { API, Realtime } from './core.js';

/* ---------- 视图注册表 ---------- */
const ROUTES = {
  dashboard: { title: '工作总览', desc: '队务与培训协调 · 同一数据源，三处同步', render: renderDashboard },
  tasks:     { title: '任务中心', desc: '按业务主键去重，同 ID 取 updated_at 最新', render: renderTasks },
  projects:  { title: '项目管理', desc: 'P01 队员能力提升培训 · P02 装备物资盘点交接', render: renderProjects },
  kb:        { title: '知识库', desc: '正文检索 · 版本状态 · 原文与来源', render: renderKB },
  materials: { title: '物资台账', desc: '单位不合并统计 · 待检单列 · 变更留痕', render: renderMaterials },
  logs:      { title: '工作日志', desc: '可勾选进入周报选材', render: renderLogs },
  report:    { title: 'AI 周报', desc: '选材 → 任务包 → WorkBuddy 执行 → 导回校验 → 采纳', render: renderReport },
  importer:  { title: '数据导入', desc: '预览 → 提示重复与冲突 → 接受/跳过留记录', render: renderImporter },
  settings:  { title: '设置与备份', desc: '导出备份 · 隔离恢复 · 恢复核对', render: renderSettings }
};

/* ---------- 路由 ---------- */
async function route() {
  const hash = (location.hash || '#/dashboard').replace(/^#\//, '');
  const key = ROUTES[hash] ? hash : 'dashboard';
  const r = ROUTES[key];

  document.getElementById('page-title').textContent = r.title;
  document.getElementById('page-desc').textContent = r.desc;
  document.querySelectorAll('.nav-item').forEach(a =>
    a.classList.toggle('active', a.getAttribute('href') === '#/' + key));

  const view = document.getElementById('view');
  view.innerHTML = '<div class="loading">加载中…</div>';
  try {
    await r.render(view);
  } catch (e) {
    view.innerHTML = `<div class="phase"><strong>加载失败</strong>${esc(e.message)}
      <br><br>检查服务是否已启动，或数据库是否已构建（python scripts/build_seed.py）。</div>`;
  }
}

async function boot() {
  // 登录闸门：没登录（或令牌过期）一律先去登录页，写操作才有身份
  try {
    const me = await API.get('/whoami');
    if (!me.authed) { location.href = 'login.html'; return; }
  } catch {
    location.href = 'login.html'; return;      // 服务没起也先引导去登录页
  }

  const d = new Date();
  document.getElementById('sys-date').textContent =
    `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
  try {
    const p = await API.get('/ping');
    document.getElementById('db-state').textContent = '已连接';
    document.getElementById('schema-ver').textContent = 'v' + p.schema;
  } catch {
    document.getElementById('db-state').textContent = '未连接';
  }

  // 登录成功才开实时推送（SSE）；写操作成功后别的页面会收到 wb:remote 事件
  Realtime.start();

  window.addEventListener('hashchange', route);
  route();
}

boot();
