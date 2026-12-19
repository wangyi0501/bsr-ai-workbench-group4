/* 黑桃组 · 工作台前端 · 路由 router.js
   维护：傅钰（A）｜新增功能区在这里注册一行即可
   v2.0：导航由模块注册表（/api/modules，FR-301/302）驱动——
        停用的模块不出现在侧栏，直接输地址也会被拦在「模块停用」提示页；
        启停不删数据，重新启用后一切照旧。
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
import { renderFiles } from './views/files.js';
import { renderMembers } from './views/members.js';
import { API, esc, Realtime, checkPageBuild } from './core.js';

/* ---------- 视图注册表（key = modules.module_key） ---------- */
const ROUTES = {
  dashboard: { title: '工作总览', desc: '队务与培训协调 · 同一数据源，三处同步', render: renderDashboard },
  tasks:     { title: '任务中心', desc: '按业务主键去重，同 ID 取 updated_at 最新', render: renderTasks },
  projects:  { title: '项目管理', desc: 'P01 队员能力提升培训 · P02 装备物资盘点交接', render: renderProjects },
  kb:        { title: '知识库', desc: '正文检索 · 版本状态 · 原文与来源', render: renderKB },
  materials: { title: '物资台账', desc: '单位不合并统计 · 待检单列 · 变更留痕', render: renderMaterials },
  logs:      { title: '工作日志', desc: '可勾选进入周报选材', render: renderLogs },
  report:    { title: 'AI 周报', desc: '选材 → 任务包 → WorkBuddy 执行 → 导回校验 → 采纳', render: renderReport },
  importer:  { title: '数据导入', desc: '预览 → 提示重复与冲突 → 接受/跳过留记录', render: renderImporter },
  files:     { title: '文件区', desc: '项目文件 · 回收站 · 白名单与配额', render: renderFiles },
  members:   { title: '账号管理', desc: '队员名册与档案 · 口径对齐 .116 · 档案维护独立于登录账号', render: renderMembers },
  settings:  { title: '设置与备份', desc: '导出备份 · 隔离恢复 · 恢复核对 · 模块管理', render: renderSettings }
};

/* ---------- 模块注册表状态（FR-301/302） ---------- */
let MODULES = [];          // [{module_key,name,nav_no,enabled}]
async function loadModules() {
  try { MODULES = await API.get('/modules'); } catch { MODULES = []; }
}
const modOf = key => MODULES.find(m => m.module_key === key);
const enabled = key => { const m = modOf(key); return !m || m.enabled === 1 || m.enabled === '1'; };

/** 侧栏按注册表渲染：停用的不出现；注册表里没有的 key（如新增视图未登记）也不出现 */
function renderNav() {
  const nav = document.getElementById('nav');
  if (!nav) return;
  const items = MODULES.length
    ? MODULES.filter(m => enabled(m.module_key) && ROUTES[m.module_key])
    : Object.keys(ROUTES).map((k, i) => ({ module_key: k, nav_no: i + 1, name: ROUTES[k].title }));
  nav.innerHTML = items.map(m => `
    <a class="nav-item" href="#/${esc(m.module_key)}"><i>${String(m.nav_no).padStart(2, '0')}</i>${esc(m.name || (ROUTES[m.module_key] || {}).title || m.module_key)}</a>`).join('');
}

/* ---------- 路由 ---------- */
async function route() {
  const hash = (location.hash || '#/dashboard').replace(/^#\//, '');
  let key = ROUTES[hash] ? hash : 'dashboard';
  const view = document.getElementById('view');

  // FR-302：停用模块——不渲染内容，给明确提示（数据未删，恢复启用即回来）
  if (MODULES.length && !enabled(key)) {
    const m = modOf(key);
    document.getElementById('page-title').textContent = (ROUTES[key] || {}).title || m.name;
    document.getElementById('page-desc').textContent = '模块停用';
    document.querySelectorAll('.nav-item').forEach(a => a.classList.remove('active'));
    view.innerHTML = `<div class="phase"><strong>模块「${esc(m.name || key)}」已停用</strong>
      停用只是不显示入口，${esc(m.name || key)}的数据完好无损；请到「设置与备份 → 模块管理」重新启用。</div>`;
    return;
  }

  const r = ROUTES[key];
  document.getElementById('page-title').textContent = r.title;
  document.getElementById('page-desc').textContent = r.desc;
  document.querySelectorAll('.nav-item').forEach(a =>
    a.classList.toggle('active', a.getAttribute('href') === '#/' + key));

  view.innerHTML = '<div class="loading">加载中…</div>';
  try {
    await r.render(view);
  } catch (e) {
    view.innerHTML = `<div class="phase"><strong>加载失败</strong>${esc(e.message)}
      <br><br>检查服务是否已启动，或数据库是否已构建（python scripts/build_seed.py）。</div>`;
  }
}

/* ---------- FR-201 首登强制改密闸门 ----------
   会话本身有效（whoami 已过），所以改密走 /api/change_pin 不需要再登录。
   成功后服务端清掉 must_change_pin 并作废旧口令，reload 即正常进入。 */
function installGate() {
  const gate = document.getElementById('gate');
  const $ = id => document.getElementById(id);
  gate.hidden = false;
  $('gate-form').addEventListener('submit', async e => {
    e.preventDefault();
    const msg = $('gate-msg'), go = $('gate-go');
    const old1 = $('gate-old').value, n1 = $('gate-new').value, n2 = $('gate-new2').value;
    msg.className = 'gate-msg'; msg.textContent = '';
    if (!old1 || !n1) { msg.textContent = '当前口令和新口令都要填'; return; }
    if (n1.length < 6) { msg.textContent = '新口令至少 6 位'; return; }
    if (n1 !== n2) { msg.textContent = '两次输入的新口令不一致'; return; }
    if (n1 === old1) { msg.textContent = '新口令不能与当前口令相同'; return; }
    go.disabled = true; go.textContent = '保存中…';
    try {
      await API.post('/change_pin', { old_pin: old1, new_pin: n1 });
      msg.className = 'gate-msg ok'; msg.textContent = '已保存，正在进入工作台…';
      setTimeout(() => location.reload(), 700);
    } catch (err) {
      msg.textContent = err.message || '保存失败，请重试';
      go.disabled = false; go.textContent = '保存新口令';
    }
  });
}

async function boot() {
  // 登录闸门：没登录（或令牌过期）一律先去登录页，写操作才有身份
  let me = null;
  try {
    me = await API.get('/whoami');
    // DEF-E03 修复：/api/whoami 的 authed 在响应外层，API.get 只回 data；
    // 用业务字段（sn）判会话，不再依赖 authed（v1.20 起就误判，登录后被踢回登录页）
    if (!me || !me.sn) { location.href = 'login.html'; return; }
  } catch {
    location.href = 'login.html'; return;      // 服务没起也先引导去登录页
  }

  // FR-201：首登强制改密 —— 闸门盖住工作台，改完口令才放行
  if (me.must_change_pin) {
    installGate();
    return;                                    // 不加载后续页面与实时推送
  }

  const d = new Date();
  document.getElementById('sys-date').textContent =
    `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;

  // 模块注册表：先加载再画侧栏；别人启停模块时（wb:remote table=modules）动态跟随
  await loadModules();
  renderNav();
  window.addEventListener('wb:remote', async e => {
    if (e.detail.table === 'modules') { await loadModules(); renderNav(); route(); }
  });

  try {
    const p = await API.get('/ping');
    document.getElementById('db-state').textContent = '已连接';
    document.getElementById('schema-ver').textContent = 'v' + p.schema;
    // DEF-E04：页脚版本号从服务端动态取（server.py VERSION），不再写死
    if (p.version) document.getElementById('app-ver').textContent = '黑桃组 · ' + p.version;
    // v2.1.11 统一入口：标签页版本落后于服务端时挂黄条，提示 Ctrl+F5
    checkPageBuild(p.version);
  } catch {
    document.getElementById('db-state').textContent = '未连接';
  }

  // 登录成功才开实时推送（SSE）；写操作成功后别的页面会收到 wb:remote 事件
  Realtime.start();

  window.addEventListener('hashchange', route);
  route();
}

boot();
