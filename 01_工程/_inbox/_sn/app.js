/* 救援机构 AI 工作台 —— 前端（原生 JS，无构建步骤） */
'use strict';

const S = {
  route: 'overview',
  param: '',
  simDate: '',
  member: localStorage.getItem('wb_member') || '',
  team: null,
  poll: null,
  filters: {
    tasks: { project: '', status: '', q: '', sort: 'due', due: '' },
    materials: { category: '', status: '', location: '' },
    logs: { project: '' }
  },
  tab: { project: 'tasks' },
  selection: new Set()
};

const STATUS = ['待开始', '进行中', '已完成', '待确认'];
const PRIORITY = ['高', '中', '低'];

/* ---------------------------------------------------------------- 工具 */
const $ = (s, r) => (r || document).querySelector(s);
const esc = s => String(s == null ? '' : s).replace(/[&<>"']/g, c => (
  { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const dash = v => (v === null || v === undefined || v === '') ? '<span class="tag">待确认</span>' : esc(v);

function toast(msg, kind) {
  const box = $('#toasts');
  const t = document.createElement('div');
  t.className = 'toast' + (kind ? ' ' + kind : '');
  t.textContent = msg;
  box.appendChild(t);
  setTimeout(() => t.remove(), kind === 'err' ? 5200 : 2600);
}

async function api(path, opt) {
  const o = Object.assign({ headers: {} }, opt || {});
  if (S.member) o.headers['X-WB-Member'] = S.member;
  if (o.body && typeof o.body !== 'string') {
    o.body = JSON.stringify(o.body);
    o.headers['Content-Type'] = 'application/json';
  }
  const r = await fetch('/api' + path, o);
  let data = null;
  try { data = await r.json(); } catch (e) { data = null; }
  if (!r.ok) throw new Error((data && data.error) || ('请求失败 ' + r.status));
  return data;
}

const pill = s => `<span class="pill s-${esc(s)}">${esc(s || '待确认')}</span>`;
const pad = n => (n < 10 ? '0' + n : '' + n);
function localDate(d) {
  d = d || new Date();
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}

async function copyText(text) {
  try {
    await navigator.clipboard.writeText(text);
    toast('已复制，粘贴到群里即可', 'ok');
    return;
  } catch (e) { /* 非 https 或旧浏览器走兜底 */ }
  const ta = document.createElement('textarea');
  ta.value = text;
  ta.style.position = 'fixed';
  ta.style.opacity = '0';
  document.body.appendChild(ta);
  ta.select();
  try { document.execCommand('copy'); toast('已复制，粘贴到群里即可', 'ok'); }
  catch (e) { toast('复制失败，请手动选中复制', 'err'); }
  ta.remove();
}

function inviteText(urls) {
  const url = (urls || [])[0] || location.origin;
  return [
    '【救援机构 AI 工作台 · 队员接入】',
    '1. 连上和主机同一个 Wi-Fi',
    '2. 浏览器打开：' + url,
    '3. 右上角「我是」选自己的名字（第一次要选，之后浏览器会记住）',
    '4. 左侧第一项「团队群」：发言选类型（讨论/进度/求助/决定/交接），定了的事点「置顶」',
    '',
    '注意：',
    '· 主机别关机、别休眠，否则大家都打不开',
    '· 数据只有主机那一份，不要自己另存一份改',
    '· 改同一条记录（任务/物资/工作点）前先在群里喊一声',
    '· 打不开先检查 Wi-Fi 是否同一网络、主机防火墙是否放行 python3'
  ].join('\n');
}

function modal(title, bodyHtml, footHtml, wide) {
  const root = $('#modalRoot');
  root.innerHTML = `<div class="mask"><div class="modal${wide ? ' wide' : ''}">
    <div class="modal-h"><h2>${esc(title)}</h2><button class="x" data-close>×</button></div>
    <div class="modal-b">${bodyHtml}</div>
    <div class="modal-f">${footHtml || '<button class="btn" data-close>关闭</button>'}</div>
  </div></div>`;
  const mask = $('.mask', root);
  mask.addEventListener('click', e => {
    if (e.target === mask || e.target.hasAttribute('data-close')) closeModal();
  });
  return root;
}
function closeModal() { $('#modalRoot').innerHTML = ''; }

function confirmBox(title, html, okText, onOk, danger) {
  modal(title, html,
    `<button class="btn" data-close>取消</button>
     <button class="btn ${danger ? 'danger' : 'primary'}" id="cfmOk">${esc(okText || '确认')}</button>`, true);
  $('#cfmOk').onclick = async () => {
    $('#cfmOk').disabled = true;
    try { await onOk(); } catch (e) { $('#cfmOk').disabled = false; toast(e.message, 'err'); }
  };
}

/* ---------------------------------------------------------------- 路由 */
function go(hash) { location.hash = hash; }

function parseHash() {
  const h = (location.hash || '#/overview').slice(2);
  const parts = h.split('/').filter(Boolean);
  let route = parts[0] || 'overview';
  const param = parts[1] ? decodeURIComponent(parts[1]) : '';
  if (route === 'projects' && param) route = 'project';
  S.route = route;
  S.param = param;
}

function setNav() {
  document.querySelectorAll('#nav a[data-k]').forEach(a => {
    a.classList.toggle('on', a.dataset.k === S.route ||
      (S.route === 'project' && a.dataset.k === 'projects') ||
      (S.route === 'knowledgeItem' && a.dataset.k === 'knowledge'));
  });
}

async function render() {
  parseHash();
  setNav();
  if (S.poll) { clearInterval(S.poll); S.poll = null; }
  const view = $('#view');
  if (!VIEWS[S.route]) {
    view.innerHTML = `<div class="error">页面不存在：${esc(S.route)}</div>`;
    return;
  }
  try {
    await VIEWS[S.route](view);
  } catch (e) {
    view.innerHTML = `<div class="error">加载失败：${esc(e.message)}</div>`;
  }
  window.scrollTo({ top: 0 });
}

/* ---------------------------------------------------------------- 总览 */
const VIEWS = {};

VIEWS.overview = async (view) => {
  const d = await api('/summary' + (S.simDate ? '?date=' + S.simDate : ''));
  S.simDate = d.is_simulated ? d.date : S.simDate;
  const c = d.counts;
  const rows = d.today_tasks.length ? d.today_tasks.map(t => `
    <tr class="clickable" data-task="${esc(t.task_id)}">
      <td>${esc(t.title)} <span class="tag">${esc(t.task_id)}</span></td>
      <td>${esc(t.project_id)}</td>
      <td>${dash(t.owner)}</td>
      <td class="mono">${dash(t.due_date)}</td>
      <td>${pill(t.status)}</td>
    </tr>`).join('') :
    `<tr><td colspan="5"><div class="empty">这一天没有到期任务。可切换模拟日期查看 2026-10-30 的历史样例。</div></td></tr>`;

  const pend = d.pending_tasks.length ? d.pending_tasks.map(t => `
    <tr class="clickable" data-task="${esc(t.task_id)}">
      <td>${esc(t.task_id)}</td><td>${esc(t.title)}</td>
      <td>${t.owner ? esc(t.owner) : '<span class="tag">缺负责人</span>'}</td>
      <td>${t.due_date ? '<span class="mono">' + esc(t.due_date) + '</span>' : '<span class="tag">缺日期</span>'}</td>
    </tr>`).join('') : `<tr><td colspan="4"><div class="empty">没有待确认项。</div></td></tr>`;

  view.innerHTML = `
    <h1 class="page">工作总览</h1>
    <div class="sub">统计与任务库同源，改一条任务各处同步；今日按系统日期计算，模拟日期会单独标注。</div>

    <div class="grid g4" style="margin-bottom:16px">
      ${kpi('今日截止', c.today, 'tasks', 'status=&due=' + d.date)}
      ${kpi('逾期未完成', c.overdue, 'tasks', 'status=')}
      ${kpi('进行中', c.doing, 'tasks', 'status=进行中')}
      ${kpi('待确认', c.pending, 'tasks', 'status=待确认')}
    </div>

    ${d.team ? `<section class="card team-banner">
      <div class="row" style="padding:10px 14px">
        <span class="pres ${d.team.online ? 'on' : ''}"></span>
        <b>团队 ${d.team.online}/${d.team.members} 在线</b>
        <span class="tag">今日群内发言 ${d.team.today_messages}</span>
        ${d.team.unassigned_workpoints ? `<span class="tag demo">待认领工作点 ${d.team.unassigned_workpoints}</span>` : ''}
        <div style="flex:1"></div>
        <button class="btn sm" data-go="#/team">进团队群</button>
      </div>
    </section>` : ''}

    <div class="grid g2">
      <section class="card">
        <div class="card-h"><h3>今日任务</h3><span class="tag">${esc(d.date)}</span>
          <div style="flex:1"></div><button class="btn sm" id="qNewTask">＋ 新建</button></div>
        <table><thead><tr><th>标题</th><th>项目</th><th>负责人</th><th>截止</th><th>状态</th></tr></thead>
        <tbody>${rows}</tbody></table>
      </section>
      <section class="card">
        <div class="card-h"><h3>待确认</h3><span class="tag">缺日期 / 缺负责人 / 待确认</span></div>
        <table><thead><tr><th>ID</th><th>标题</th><th>负责人</th><th>截止</th></tr></thead>
        <tbody>${pend}</tbody></table>
      </section>
    </div>

    <h3 style="margin:22px 0 10px;font-size:14px">近期项目</h3>
    <div class="grid g2">
      ${d.projects.map(p => `
        <section class="card kpi clickable" data-project="${esc(p.project_id)}">
          <div class="row"><b>${esc(p.name)}</b><span class="tag">${esc(p.project_id)}</span>
            <div style="flex:1"></div>${pill(p.status)}</div>
          <div class="sub" style="margin:6px 0 8px">${esc(p.goal)}</div>
          <div class="row"><span class="hint">完成 ${p.done}/${p.total} 条任务 · 截止 ${esc(p.end_date)}</span>
            <div style="flex:1"></div><span class="hint">进度按任务口径</span></div>
        </section>`).join('')}
    </div>

    <h3 style="margin:22px 0 10px;font-size:14px">快捷入口</h3>
    <div class="row">
      <button class="btn" data-go="#/tasks">新建任务</button>
      <button class="btn" data-go="#/logs">记录日志</button>
      <button class="btn" data-go="#/import">导入材料</button>
      <button class="btn" data-go="#/ai">制作周报</button>
    </div>`;

  view.querySelectorAll('[data-task]').forEach(tr => tr.onclick = () => openTask(tr.dataset.task));
  view.querySelectorAll('[data-project]').forEach(el => el.onclick = () => go('#/projects/' + el.dataset.project));
  view.querySelectorAll('[data-go]').forEach(b => b.onclick = () => go(b.dataset.go));
  view.querySelectorAll('.kpi[data-filter]').forEach(el => el.onclick = () => {
    const f = S.filters.tasks; f.project = ''; f.q = '';
    const p = new URLSearchParams(el.dataset.filter);
    f.status = p.get('status') || '';
    f.due = p.get('due') || '';
    go('#/tasks');
  });
  const b = $('#qNewTask', view); if (b) b.onclick = () => openTask(null);
};

function kpi(label, n, route, filter) {
  return `<section class="card kpi clickable" data-filter="${esc(filter || '')}">
    <div class="n">${n}</div><div class="l">${esc(label)}</div></section>`;
}

/* ---------------------------------------------------------------- 任务 */
VIEWS.tasks = async (view) => {
  const f = S.filters.tasks;
  const qs = new URLSearchParams();
  if (f.project) qs.set('project', f.project);
  if (f.status) qs.set('status', f.status);
  if (f.q) qs.set('q', f.q);
  if (f.due) qs.set('due', f.due);
  qs.set('sort', f.sort);
  const [tasks, projects] = await Promise.all([api('/tasks?' + qs), api('/projects')]);
  const rows = tasks.length ? tasks.map(t => `
    <tr class="clickable" data-task="${esc(t.task_id)}">
      <td><b>${esc(t.title)}</b><div class="hint">${esc(t.task_id)}${t.note ? ' · ' + esc(t.note) : ''}</div></td>
      <td>${esc(t.project_id)}</td>
      <td>${dash(t.owner)}</td>
      <td class="mono">${dash(t.due_date)}</td>
      <td>${esc(t.priority)}</td>
      <td>${pill(t.status)}</td>
      <td class="hint mono">${esc((t.updated_at || '').slice(0, 16).replace('T', ' '))}</td>
    </tr>`).join('') :
    `<tr><td colspan="7"><div class="empty">还没有任务，先新建一条或导入比赛材料。</div></td></tr>`;

  view.innerHTML = `
    <h1 class="page">任务中心</h1>
    <div class="sub">按 task_id 唯一；负责人与日期可未知，未知时显示待确认，不自动猜补。</div>
    <div class="card" style="margin-bottom:14px"><div class="card-b row">
      <select id="fProject"><option value="">全部项目</option>
        ${projects.map(p => `<option value="${esc(p.project_id)}"${f.project === p.project_id ? ' selected' : ''}>${esc(p.project_id)} ${esc(p.name)}</option>`).join('')}
      </select>
      <select id="fStatus"><option value="">全部状态</option>
        ${STATUS.map(s => `<option${f.status === s ? ' selected' : ''}>${s}</option>`).join('')}
      </select>
      <input id="fQ" placeholder="标题 / 负责人 / ID" value="${esc(f.q)}" style="padding:7px 10px;border:1px solid var(--line);border-radius:8px;width:200px">
      <select id="fSort"><option value="due"${f.sort === 'due' ? ' selected' : ''}>按截止日期</option>
        <option value="updated"${f.sort === 'updated' ? ' selected' : ''}>按更新时间</option></select>
      ${f.due ? `<span class="chip">截止 ${esc(f.due)}<button id="fDue">×</button></span>` : ''}
      <button class="btn" id="fClear">清除筛选</button>
      <div style="flex:1"></div>
      <span class="hint">共 ${tasks.length} 条</span>
      <button class="btn primary" id="tNew">＋ 新增任务</button>
    </div></div>
    <div class="card"><table>
      <thead><tr><th>标题</th><th>项目</th><th>负责人</th><th>截止日期</th><th>优先级</th><th>状态</th><th>更新时间</th></tr></thead>
      <tbody>${rows}</tbody></table></div>`;

  $('#fProject', view).onchange = e => { S.filters.tasks.project = e.target.value; render(); };
  $('#fStatus', view).onchange = e => { S.filters.tasks.status = e.target.value; render(); };
  $('#fSort', view).onchange = e => { S.filters.tasks.sort = e.target.value; render(); };
  $('#fQ', view).onchange = e => { S.filters.tasks.q = e.target.value.trim(); render(); };
  $('#fClear', view).onclick = () => { S.filters.tasks = { project: '', status: '', q: '', sort: 'due', due: '' }; render(); };
  const dueBtn = $('#fDue', view); if (dueBtn) dueBtn.onclick = () => { S.filters.tasks.due = ''; render(); };
  $('#tNew', view).onclick = () => openTask(null);
  view.querySelectorAll('[data-task]').forEach(tr => tr.onclick = () => openTask(tr.dataset.task));
};

async function openTask(tid) {
  const [projects, task] = await Promise.all([
    api('/projects'), tid ? api('/tasks/' + tid) : Promise.resolve(null)]);
  const t = task || { task_id: '', project_id: S.filters.tasks.project || 'P01', title: '', owner: '', due_date: '', priority: '中', status: '待开始', note: '' };
  const isNew = !task;
  modal(isNew ? '新增任务' : '任务详情 · ' + t.task_id, `
    <div class="field"><label>任务 ID ${isNew ? '<span class="hint">（留空自动生成）</span>' : ''}</label>
      <input id="tId" value="${esc(t.task_id)}" ${isNew ? '' : 'disabled'} class="mono"></div>
    <div class="field"><label>标题 <span class="req">*</span></label><input id="tTitle" value="${esc(t.title)}" placeholder="必填"></div>
    <div class="split">
      <div class="field"><label>项目</label><select id="tProject">
        ${projects.map(p => `<option value="${esc(p.project_id)}"${t.project_id === p.project_id ? ' selected' : ''}>${esc(p.project_id)} ${esc(p.name)}</option>`).join('')}
      </select></div>
      <div class="field"><label>负责人 <span class="hint">（可留空 = 待确认）</span></label>
        <input id="tOwner" value="${esc(t.owner || '')}" placeholder="如 模拟队员乙"></div>
    </div>
    <div class="split">
      <div class="field"><label>截止日期 <span class="hint">（可留空 = 待确认）</span></label>
        <input id="tDue" type="date" value="${esc(t.due_date || '')}"></div>
      <div class="field"><label>优先级</label><select id="tPriority">
        ${PRIORITY.map(p => `<option${t.priority === p ? ' selected' : ''}>${p}</option>`).join('')}</select></div>
    </div>
    <div class="field"><label>状态</label><select id="tStatus">
      ${STATUS.map(s => `<option${t.status === s ? ' selected' : ''}>${s}</option>`).join('')}</select></div>
    <div class="field"><label>说明</label><textarea id="tNote" rows="2">${esc(t.note || '')}</textarea></div>
    ${isNew ? '' : `<div class="notice mut">最近更新 ${esc(t.updated_at)}${t.user_edited ? ' · 已被手工编辑' : ''}${t.is_demo ? ' · 演示数据' : ' · 用户新建'}</div>`}
  `, `${isNew ? '' : '<button class="btn danger" id="tDel">删除</button>'}<div style="flex:1"></div>
      <button class="btn" data-close>取消</button>
      <button class="btn primary" id="tSave">保存</button>`, true);

  $('#tSave').onclick = async () => {
    const title = $('#tTitle').value.trim();
    if (!title) { toast('标题必填', 'err'); $('#tTitle').focus(); return; }
    const payload = {
      task_id: $('#tId').value.trim() || undefined,
      title, project_id: $('#tProject').value,
      owner: $('#tOwner').value.trim() || null,
      due_date: $('#tDue').value || null,
      priority: $('#tPriority').value,
      status: $('#tStatus').value,
      note: $('#tNote').value.trim()
    };
    try {
      if (isNew) await api('/tasks', { method: 'POST', body: payload });
      else await api('/tasks/' + encodeURIComponent(t.task_id), { method: 'PUT', body: payload });
      closeModal(); toast('已保存，总览与项目详情同步更新', 'ok'); render();
    } catch (e) {
      toast('任务未保存，请检查输入后重试。' + e.message, 'err');
    }
  };

  if (!isNew) {
    $('#tDel').onclick = async () => {
      try {
        const r = await api('/tasks/' + encodeURIComponent(t.task_id), { method: 'DELETE' });
        if (r.need_confirm) {
          confirmBox('确认删除任务', `<p>将删除任务 <b>${esc(t.title)}</b>（${esc(t.task_id)}）。</p>
            <div class="notice warn">${esc(r.message)}</div>`,
            '仍要删除', async () => {
              await api('/tasks/' + encodeURIComponent(t.task_id) + '?force=1', { method: 'DELETE' });
              closeModal(); toast('已删除', 'ok'); render();
            }, true);
        } else { closeModal(); toast('已删除', 'ok'); render(); }
      } catch (e) { toast(e.message, 'err'); }
    };
  }
}

/* ---------------------------------------------------------------- 项目 */
VIEWS.projects = async (view) => {
  const ps = await api('/projects');
  view.innerHTML = `
    <h1 class="page">项目管理</h1>
    <div class="sub">项目进度只按任务口径计算，分母写明总数；不展示没有来源的满意度或节省时间。</div>
    <div class="grid g2">${ps.map(p => `
      <section class="card kpi clickable" data-project="${esc(p.project_id)}">
        <div class="row"><b>${esc(p.name)}</b><span class="tag">${esc(p.project_id)}</span>
          <div style="flex:1"></div>${pill(p.status)}</div>
        <div class="sub" style="margin:6px 0 10px">${esc(p.goal)}</div>
        <div class="row hint"><span>起止 ${esc(p.start_date)} ～ ${esc(p.end_date)}</span>
          <div style="flex:1"></div><span>已完成 ${p.task_done} / 共 ${p.task_total} 条任务</span></div>
      </section>`).join('')}</div>`;
  view.querySelectorAll('[data-project]').forEach(el => el.onclick = () => go('#/projects/' + el.dataset.project));
};

VIEWS.project = async (view) => {
  const pid = S.param;
  const d = await api('/projects/' + encodeURIComponent(pid));
  const tab = S.tab.project || 'tasks';
  const tabs = [
    ['tasks', `关联任务 ${d.tasks.length}`], ['resources', `资料 ${d.resources.length}`],
    ['logs', `日志 ${d.logs.length}`], ['materials', `物资 ${d.materials.length}`]
  ];
  const doneCount = d.tasks.filter(t => t.status === '已完成').length;

  let body = '';
  if (tab === 'tasks') {
    body = `<table><thead><tr><th>任务</th><th>负责人</th><th>截止</th><th>优先级</th><th>状态</th></tr></thead><tbody>
      ${d.tasks.length ? d.tasks.map(t => `<tr class="clickable" data-task="${esc(t.task_id)}">
        <td><b>${esc(t.title)}</b> <span class="tag">${esc(t.task_id)}</span></td>
        <td>${dash(t.owner)}</td><td class="mono">${dash(t.due_date)}</td>
        <td>${esc(t.priority)}</td><td>${pill(t.status)}</td></tr>`).join('')
      : `<tr><td colspan="5"><div class="empty">该项目下还没有任务。</div></td></tr>`}
      </tbody></table>`;
  } else if (tab === 'resources') {
    body = d.resources.length ? d.resources.map(r => `
      <div style="padding:11px 0;border-bottom:1px solid var(--line-2)">
        <div class="row"><b>${esc(r.title)}</b><span class="tag">${esc(r.resource_id)}</span>
          <span class="tag">${esc(r.source)}</span></div>
        <div class="body-text" style="margin-top:4px">${esc(r.body)}</div></div>`).join('')
      : `<div class="empty">该项目下还没有资料。</div>`;
  } else if (tab === 'logs') {
    body = d.logs.length ? `<table><thead><tr><th>日期</th><th>日志</th><th>关联任务</th><th>状态</th></tr></thead><tbody>
      ${d.logs.map(l => `<tr><td class="mono">${esc(l.date)}</td>
        <td>${esc(l.content)} <span class="tag">${esc(l.log_id)}</span></td>
        <td>${l.task_id ? esc(l.task_id) : '<span class="tag">无</span>'}</td>
        <td>${pill(l.status)}</td></tr>`).join('')}</tbody></table>`
      : `<div class="empty">该项目下还没有工作日志。</div>`;
  } else {
    body = d.materials.length ? `<table><thead><tr><th>ID</th><th>名称</th><th>数量</th><th>单位</th><th>状态</th><th>库位</th><th>责任人</th></tr></thead><tbody>
      ${d.materials.map(m => `<tr><td class="mono">${esc(m.material_id)}</td><td>${esc(m.name)}</td>
        <td>${m.qty}</td><td>${esc(m.unit)}</td><td>${pill(m.status)}</td>
        <td>${esc(m.location)}</td><td>${dash(m.owner)}</td></tr>`).join('')}</tbody></table>`
      : `<div class="empty">该项目暂未关联物资（本版按口径只把物资台账关联到 P02）。</div>`;
  }

  view.innerHTML = `
    <div class="row" style="margin-bottom:4px"><button class="btn sm" data-go="#/projects">← 返回项目列表</button></div>
    <h1 class="page">${esc(d.name)} <span class="tag">${esc(d.project_id)}</span></h1>
    <div class="sub">${esc(d.goal)}</div>
    <div class="grid g3" style="margin-bottom:16px">
      <div class="card kpi"><div class="n">${doneCount}/${d.tasks.length}</div><div class="l">任务完成（分母为该项目的任务总数）</div></div>
      <div class="card kpi"><div class="n">${esc(d.start_date)}</div><div class="l">开始日期</div></div>
      <div class="card kpi"><div class="n">${esc(d.end_date)}</div><div class="l">截止日期 · ${esc(d.status)}</div></div>
    </div>
    <div class="card">
      <div class="card-h" style="padding-bottom:0;border:0">
        <div class="tabs" style="margin:0;border:0">
          ${tabs.map(([k, label]) => `<button data-tab="${k}" class="${tab === k ? 'on' : ''}">${esc(label)}</button>`).join('')}
        </div>
        <div style="flex:1"></div>
        ${tab === 'tasks' ? '<button class="btn sm primary" id="pNewTask">＋ 新增关联任务（带入 ' + esc(pid) + '）</button>' : ''}
      </div>
      <div class="card-b">${body}</div>
    </div>`;
  view.querySelectorAll('[data-tab]').forEach(b => b.onclick = () => { S.tab.project = b.dataset.tab; render(); });
  view.querySelectorAll('[data-task]').forEach(tr => tr.onclick = () => openTask(tr.dataset.task));
  view.querySelectorAll('[data-go]').forEach(b => b.onclick = () => go(b.dataset.go));
  const nt = $('#pNewTask', view);
  if (nt) nt.onclick = () => { S.filters.tasks.project = pid; openTask(null); };
};

/* ---------------------------------------------------------------- 知识库 */
VIEWS.knowledge = async (view) => {
  const q = S.filters.tasks.kq || '';
  const history = S.filters.tasks.khistory ? 1 : 0;
  const cat = S.filters.tasks.kcat || '';
  const items = await api(`/knowledge?q=${encodeURIComponent(q)}&history=${history}&category=${encodeURIComponent(cat)}`);
  const allK = cat ? await api('/knowledge?q=') : items;
  const cats = [...new Set(allK.map(i => i.category))];

  view.innerHTML = `
    <h1 class="page">知识库</h1>
    <div class="sub">检索的是文档正文，不是文件名；结果带命中片段、知识 ID 与版本。默认只查当前有效版本，勾选后可查历史。</div>
    <div class="card" style="margin-bottom:14px"><div class="card-b row">
      <input id="kQ" placeholder="输入正文关键词，如：先登记 / 借还 / 待检" value="${esc(q)}"
        style="flex:1;min-width:240px;padding:8px 11px;border:1px solid var(--line);border-radius:8px">
      <select id="kCat"><option value="">全部分类</option>
        ${cats.map(c => `<option${cat === c ? ' selected' : ''}>${esc(c)}</option>`).join('')}</select>
      <label class="hint" style="display:flex;gap:6px;align-items:center">
        <input type="checkbox" id="kHis" ${history ? 'checked' : ''}> 包含历史版本</label>
      <button class="btn primary" id="kGo">检索</button>
    </div></div>

    <div class="card">
      <div class="card-h"><h3>命中 ${items.length} 条</h3>
        <div style="flex:1"></div><span class="hint">引用格式：知识ID@版本，如 KB02@v2</span></div>
      ${items.length ? items.map(i => `
        <div style="padding:13px 16px;border-bottom:1px solid var(--line-2)" class="k-item" data-k="${esc(i.knowledge_id)}" data-v="${esc(i.version)}">
          <div class="row" style="margin-bottom:5px">
            <b class="k-title" style="cursor:pointer">${esc(i.title)}</b>
            <span class="tag">${esc(i.cite)}</span>
            <span class="tag${i.version_status === '当前有效' ? '' : ' demo'}">${esc(i.version_status)}</span>
            <span class="tag">${esc(i.category)}</span>
            <span class="tag">${esc(i.updated_date)}</span>
            <div style="flex:1"></div>
            <button class="btn sm" data-open="${esc(i.knowledge_id)}|${esc(i.version)}">打开全文</button>
          </div>
          <div class="snippet">${i.snippet.replace(new RegExp('(' + q.replace(/[.*+?^${}()|[\]\\]/g, '\\$&') + ')', 'gi'), '<mark>$1</mark>')}</div>
          <div class="hint" style="margin-top:4px">命中位置：${esc(i.hit_in)} · 来源：${esc(i.source)}${i.filename ? ' · 文件 ' + esc(i.filename) : ''}</div>
        </div>`).join('')
      : `<div class="empty">没有命中。可换关键词，或勾选“包含历史版本”。正文没写的规则应标待补充，不要凭空补写。</div>`}
    </div>`;

  const run = () => { S.filters.tasks.kq = $('#kQ', view).value.trim(); render(); };
  $('#kGo', view).onclick = run;
  $('#kQ', view).onkeydown = e => { if (e.key === 'Enter') run(); };
  $('#kCat', view).onchange = e => { S.filters.tasks.kcat = e.target.value; render(); };
  $('#kHis', view).onchange = e => { S.filters.tasks.khistory = e.target.checked; render(); };
  view.querySelectorAll('[data-open]').forEach(b => b.onclick = ev => {
    ev.stopPropagation();
    const [k, v] = b.dataset.open.split('|');
    openKnowledge(k, v);
  });
  view.querySelectorAll('.k-item').forEach(el => el.onclick = () => openKnowledge(el.dataset.k, el.dataset.v));
};

async function openKnowledge(kid, ver) {
  const d = await api(`/knowledge/${encodeURIComponent(kid)}?version=${encodeURIComponent(ver)}`);
  const isProf = d.category === '专业资料';
  modal(`${d.title} · ${d.cite}`, `
    <div class="kv" style="margin-bottom:14px">
      <dt>知识 ID</dt><dd class="mono">${esc(d.knowledge_id)}</dd>
      <dt>版本</dt><dd>${esc(d.version)} <span class="tag${d.version_status === '当前有效' ? '' : ' demo'}">${esc(d.version_status)}</span></dd>
      <dt>分类</dt><dd>${esc(d.category)}</dd>
      <dt>更新日期</dt><dd>${esc(d.updated_date)}</dd>
      <dt>来源</dt><dd>${esc(d.source)}</dd>
      <dt>所有版本</dt><dd>${d.versions.map(v => `<span class="tag">${esc(v.version)} ${esc(v.version_status)}</span>`).join(' ')}</dd>
    </div>
    <div class="field"><label>正文</label>
      <div class="body-text" style="max-height:300px;overflow:auto;border:1px solid var(--line);border-radius:8px;padding:12px">${esc(d.body || '（无正文）')}</div></div>
    ${d.filename ? `<div class="notice mut">原始文件：${esc(d.filename)} · <a href="/资料/${isProf ? '专业资料' : '队务知识'}/${encodeURIComponent(d.filename)}" target="_blank">打开原文</a></div>` : ''}
  `, `<button class="btn" data-close>关闭</button>
      <button class="btn primary" id="kAdd">加入 AI 任务包</button>`, true);
  $('#kAdd').onclick = () => {
    S.selection.add('knowledge|' + d.cite);
    toast('已加入选材：' + d.cite + '（去 AI 周报页生成任务包）', 'ok');
    closeModal();
  };
}

/* ---------------------------------------------------------------- 物资 */
VIEWS.materials = async (view) => {
  const f = S.filters.materials;
  const qs = new URLSearchParams();
  ['category', 'status', 'location'].forEach(k => { if (f[k]) qs.set(k, f[k]); });
  const d = await api('/materials?' + qs);
  const all = await api('/materials');
  const cats = [...new Set(all.items.map(i => i.category))];
  const locs = [...new Set(all.items.map(i => i.location))];

  view.innerHTML = `
    <h1 class="page">物资台账</h1>
    <div class="sub">按 material_id 更新、按 updated_at 取最新；待检不等于可用，不同单位不直接合计。</div>
    <div class="grid g4" style="margin-bottom:14px">
      <div class="card kpi"><div class="n">${d.stats.total}</div><div class="l">物资 ID 数</div></div>
      <div class="card kpi"><div class="n" style="color:var(--warn)">${d.stats.pending.length}</div>
        <div class="l">待检（${esc(d.stats.pending.join('、'))}）</div></div>
      <div class="card kpi"><div class="n" style="color:var(--warn)">${d.stats.missing_owner.length}</div>
        <div class="l">责任人待确认（${esc(d.stats.missing_owner.join('、'))}）</div></div>
      <div class="card kpi"><div class="n" style="font-size:13px;line-height:1.6">${Object.entries(d.stats.by_unit).map(([u, n]) => esc(u) + ' ' + n).join(' · ')}</div>
        <div class="l">按单位分列，不做总库存合计</div></div>
    </div>
    <div class="card" style="margin-bottom:14px"><div class="card-b row">
      <select id="mCat"><option value="">全部类别</option>${cats.map(c => `<option${f.category === c ? ' selected' : ''}>${esc(c)}</option>`).join('')}</select>
      <select id="mStatus"><option value="">全部状态</option>
        ${[...new Set(all.items.map(i => i.status))].map(s => `<option${f.status === s ? ' selected' : ''}>${esc(s)}</option>`).join('')}</select>
      <select id="mLoc"><option value="">全部库位</option>${locs.map(l => `<option${f.location === l ? ' selected' : ''}>${esc(l)}</option>`).join('')}</select>
      <button class="btn" id="mClear">清除筛选</button>
      <div style="flex:1"></div><span class="hint">共 ${d.items.length} 条</span>
    </div></div>
    <div class="card"><table>
      <thead><tr><th>ID</th><th>名称</th><th>类别</th><th>数量</th><th>单位</th><th>状态</th><th>库位</th><th>责任人</th><th>盘点日期</th></tr></thead>
      <tbody>${d.items.length ? d.items.map(m => `
        <tr class="clickable" data-m="${esc(m.material_id)}">
          <td class="mono">${esc(m.material_id)}</td><td>${esc(m.name)}</td><td>${esc(m.category)}</td>
          <td><b>${m.qty}</b></td><td>${esc(m.unit)}</td>
          <td>${pill(m.status)}</td><td>${esc(m.location)}</td>
          <td>${dash(m.owner)}</td><td class="mono">${esc(m.stocktake_date)}</td>
        </tr>`).join('')
      : `<tr><td colspan="9"><div class="empty">没有符合筛选条件的物资。</div></td></tr>`}
      </tbody></table></div>`;

  $('#mCat', view).onchange = e => { f.category = e.target.value; render(); };
  $('#mStatus', view).onchange = e => { f.status = e.target.value; render(); };
  $('#mLoc', view).onchange = e => { f.location = e.target.value; render(); };
  $('#mClear', view).onclick = () => { S.filters.materials = { category: '', status: '', location: '' }; render(); };
  view.querySelectorAll('[data-m]').forEach(tr => tr.onclick = () => openMaterial(tr.dataset.m));
};

async function openMaterial(mid) {
  const d = await api('/materials');
  const m = d.items.find(x => x.material_id === mid);
  if (!m) return toast('物资不存在', 'err');
  modal(`物资 ${m.material_id} · ${m.name}`, `
    <div class="split">
      <div class="field"><label>名称</label><input id="mName" value="${esc(m.name)}"></div>
      <div class="field"><label>类别</label><input id="mCategory" value="${esc(m.category)}"></div>
    </div>
    <div class="split">
      <div class="field"><label>数量</label><input id="mQty" type="number" value="${m.qty}"></div>
      <div class="field"><label>单位</label><input id="mUnit" value="${esc(m.unit)}"></div>
    </div>
    <div class="split">
      <div class="field"><label>状态 <span class="hint">（待检 ≠ 可用）</span></label>
        <select id="mStat">${[...new Set(['已登记完好', '待检', '待确认', '已借出'])]
          .map(s => `<option${m.status === s ? ' selected' : ''}>${s}</option>`).join('')}</select></div>
      <div class="field"><label>库位</label><input id="mLoc2" value="${esc(m.location)}"></div>
    </div>
    <div class="split">
      <div class="field"><label>责任人 <span class="hint">（可留空 = 待确认）</span></label><input id="mOwner" value="${esc(m.owner || '')}"></div>
      <div class="field"><label>盘点日期</label><input id="mDate" type="date" value="${esc(m.stocktake_date || '')}"></div>
    </div>
    <div class="field"><label>变更记录（最近 5 条）</label>
      ${m.changes.length ? `<table><thead><tr><th>时间</th><th>字段</th><th>原值</th><th>新值</th><th>来源</th></tr></thead><tbody>
        ${m.changes.map(c => `<tr><td class="mono">${esc((c.changed_at || '').slice(0, 16).replace('T', ' '))}</td>
          <td>${esc(c.field)}</td><td>${esc(c.old_value)}</td><td>${esc(c.new_value)}</td><td class="hint">${esc(c.source)}</td></tr>`).join('')}
      </tbody></table>` : '<div class="hint">暂无变更记录（初始导入值）。</div>'}
    </div>
  `, `<button class="btn" data-close>取消</button><button class="btn primary" id="mSave">保存</button>`, true);

  $('#mSave').onclick = async () => {
    try {
      await api('/materials/' + encodeURIComponent(mid), {
        method: 'PUT', body: {
          name: $('#mName').value.trim(), category: $('#mCategory').value.trim(),
          qty: parseInt($('#mQty').value || '0', 10), unit: $('#mUnit').value.trim(),
          status: $('#mStat').value, location: $('#mLoc2').value.trim(),
          owner: $('#mOwner').value.trim() || null,
          stocktake_date: $('#mDate').value || null
        }
      });
      closeModal(); toast('已保存，变更记入台账', 'ok'); render();
    } catch (e) { toast('物资未保存：' + e.message, 'err'); }
  };
}

/* ---------------------------------------------------------------- 日志 */
VIEWS.logs = async (view) => {
  const f = S.filters.logs;
  const [logs, projects] = await Promise.all([
    api('/logs' + (f.project ? '?project=' + f.project : '')), api('/projects')]);
  view.innerHTML = `
    <h1 class="page">工作日志</h1>
    <div class="sub">日志不自动覆盖任务状态；“草稿已拟”不等于“已发送”，事实按实际填写。</div>
    <div class="card" style="margin-bottom:14px"><div class="card-b row">
      <select id="lProject"><option value="">全部项目</option>
        ${projects.map(p => `<option value="${esc(p.project_id)}"${f.project === p.project_id ? ' selected' : ''}>${esc(p.project_id)} ${esc(p.name)}</option>`).join('')}</select>
      <div style="flex:1"></div>
      <span class="hint">共 ${logs.length} 条</span>
      <button class="btn primary" id="lNew">＋ 新增日志</button>
    </div></div>
    <div class="card"><table>
      <thead><tr><th>日期</th><th>日志</th><th>项目</th><th>关联任务</th><th>证据</th><th>状态</th><th>下一步</th></tr></thead>
      <tbody>${logs.length ? logs.map(l => `
        <tr><td class="mono">${esc(l.date)}</td>
          <td><b>${esc(l.content)}</b><div class="hint">${esc(l.log_id)}${l.issue ? ' · 问题：' + esc(l.issue) : ''}</div></td>
          <td>${esc(l.project_id)}</td><td>${l.task_id ? esc(l.task_id) : '<span class="tag">无</span>'}</td>
          <td>${l.evidence_id ? '<span class="tag">' + esc(l.evidence_id) + '</span>' : '<span class="tag">待补</span>'}</td>
          <td>${pill(l.status)}</td>
          <td class="hint">${esc(l.next_step || '—')}</td></tr>`).join('')
      : `<tr><td colspan="7"><div class="empty">还没有日志。记录一次真实进展，比写角色名有用。</div></td></tr>`}
      </tbody></table></div>`;
  $('#lProject', view).onchange = e => { S.filters.logs.project = e.target.value; render(); };
  $('#lNew', view).onclick = () => openLog(projects);
};

async function openLog(projects) {
  const tasks = await api('/tasks');
  modal('新增工作日志', `
    <div class="split">
      <div class="field"><label>日期</label><input id="gDate" type="date" value="${localDate()}"></div>
      <div class="field"><label>项目</label><select id="gProject">
        ${projects.map(p => `<option value="${esc(p.project_id)}">${esc(p.project_id)} ${esc(p.name)}</option>`).join('')}</select></div>
    </div>
    <div class="field"><label>关联任务</label><select id="gTask"><option value="">不关联</option>
      ${tasks.map(t => `<option value="${esc(t.task_id)}">${esc(t.task_id)} ${esc(t.title)}（${esc(t.status)}）</option>`).join('')}</select></div>
    <div class="field"><label>工作内容 <span class="req">*</span></label>
      <textarea id="gContent" rows="3" placeholder="写实际做了什么，例如：整理参训需求，已收集 3 项，仍待补 2 项"></textarea></div>
    <div class="split">
      <div class="field"><label>证据 ID</label><input id="gEvidence" placeholder="如 RES02"></div>
      <div class="field"><label>状态</label><select id="gStatus">
        <option>进行中</option><option>已完成</option><option>待确认</option></select></div>
    </div>
    <div class="split">
      <div class="field"><label>问题 / 未解决</label><input id="gIssue" placeholder="可留空"></div>
      <div class="field"><label>下一步</label><input id="gNext" placeholder="可留空"></div>
    </div>
    <div class="notice mut">新增日志不会自动改任务状态；如需改状态，请到任务中心人工确认。</div>
  `, `<button class="btn" data-close>取消</button><button class="btn primary" id="gSave">保存</button>`, true);
  $('#gSave').onclick = async () => {
    const content = $('#gContent').value.trim();
    if (!content) { toast('工作内容必填', 'err'); return; }
    try {
      await api('/logs', {
        method: 'POST', body: {
          date: $('#gDate').value, project_id: $('#gProject').value,
          task_id: $('#gTask').value, content, evidence_id: $('#gEvidence').value.trim(),
          status: $('#gStatus').value, issue: $('#gIssue').value.trim(), next_step: $('#gNext').value.trim()
        }
      });
      closeModal(); toast('日志已保存', 'ok'); render();
    } catch (e) { toast('日志未保存：' + e.message, 'err'); }
  };
}

/* ---------------------------------------------------------------- AI 周报 */
VIEWS.ai = async (view) => {
  const [tasks, logs, resources, kb] = await Promise.all([
    api('/tasks'), api('/logs'), api('/resources'), api('/knowledge?q=')]);
  const sel = [...S.selection];
  const has = (t, id) => S.selection.has(t + '|' + id);

  const group = (title, type, list, labelFn) => `
    <div style="margin-bottom:14px">
      <div class="row" style="margin-bottom:6px"><b style="font-size:13px">${esc(title)}</b>
        <span class="hint">${list.length} 项</span></div>
      <div style="max-height:190px;overflow:auto;border:1px solid var(--line);border-radius:8px;padding:6px 10px">
        ${list.length ? list.map(x => `
          <label class="row" style="gap:8px;padding:4px 0;font-size:12.8px;cursor:pointer">
            <input type="checkbox" data-pick="${type}|${esc(x.id)}" ${has(type, x.id) ? 'checked' : ''}>
            <span>${esc(labelFn(x))}</span></label>`).join('') : '<div class="hint">无</div>'}
      </div>
    </div>`;

  view.innerHTML = `
    <h1 class="page">AI 整理与周报</h1>
    <div class="sub">手动选材 → 生成带包 ID 的任务包 → 交给 WorkBuddy 实际执行 → 导回校验 → 人工采纳。未选材料不会进包。</div>
    <div class="split">
      <section class="card"><div class="card-h"><h3>① 选材</h3><div style="flex:1"></div>
        <button class="btn sm" id="aiClear">清空已选</button></div>
        <div class="card-b">
          ${group('任务（按状态与来源 ID 引用）', 'task', tasks, x => `${x.task_id} · ${x.title}（${x.status}）`)}
          ${group('工作日志', 'log', logs, x => `${x.log_id} · ${x.date} · ${x.content}`)}
          ${group('项目资料', 'resource', resources, x => `${x.resource_id} · ${x.title}`)}
          ${group('知识条目（带版本）', 'knowledge', kb, x => `${x.cite} · ${x.title}`)}
        </div>
      </section>
      <section class="card"><div class="card-h"><h3>② 已选与打包</h3><div style="flex:1"></div>
        <span class="tag">${sel.length} 条</span></div>
        <div class="card-b">
          <div class="field"><label>任务包标题</label><input id="pkTitle" value="队务周报材料包"></div>
          <div class="split">
            <div class="field"><label>起始日期</label><input id="pkStart" type="date" value="2026-10-26"></div>
            <div class="field"><label>结束日期</label><input id="pkEnd" type="date" value="2026-10-30"></div>
          </div>
          <div style="margin-bottom:12px">
            ${sel.length ? sel.map(s => `<span class="chip">${esc(s.split('|')[1])}
              <button data-unpick="${esc(s)}">×</button></span>`).join('') : '<div class="hint">还没有选材。左侧勾选后这里会出现清单。</div>'}
          </div>
          <button class="btn primary" id="pkMake" ${sel.length ? '' : 'disabled'}>生成任务包</button>
          <div class="notice mut" style="margin-top:12px">本工作台不调用模型、不需要 API 密钥；周报由 WorkBuddy 在会话中实际生成后导回。</div>
        </div>
      </section>
    </div>
    <div id="pkResult" style="margin-top:14px"></div>
    <div id="rptList" style="margin-top:14px"></div>`;

  view.querySelectorAll('[data-pick]').forEach(cb => cb.onchange = () => {
    const k = cb.dataset.pick;
    cb.checked ? S.selection.add(k) : S.selection.delete(k);
    render();
  });
  view.querySelectorAll('[data-unpick]').forEach(b => b.onclick = () => {
    S.selection.delete(b.dataset.unpick); render();
  });
  $('#aiClear', view).onclick = () => { S.selection.clear(); render(); };
  $('#pkMake', view).onclick = async () => {
    if (!S.selection.size) return toast('未选择任何材料，不能生成任务包', 'err');
    const items = [...S.selection].map(s => {
      const [type, id] = s.split('|');
      return { type, id };
    });
    try {
      const pack = await api('/packs', {
        method: 'POST', body: {
          title: $('#pkTitle').value.trim() || '队务周报材料包',
          start_date: $('#pkStart').value, end_date: $('#pkEnd').value, items
        }
      });
      S.selection.clear();
      toast('任务包已生成：' + pack.pack_id, 'ok');
      showPack(pack.pack_id);
      render();
    } catch (e) { toast(e.message, 'err'); }
  };

  showPack(null);
  renderReports();
};

async function showPack(packId) {
  const box = $('#pkResult');
  if (!box) return;
  if (!packId) {
    const packs = await api('/packs').catch(() => []);
    if (!packs.length) { box.innerHTML = ''; return; }
    box.innerHTML = `<div class="card"><div class="card-h"><h3>任务包历史</h3></div><div class="card-b">
      ${packs.map(p => `<div class="row" style="padding:4px 0">
        <span class="mono">${esc(p.pack_id)}</span><span>${esc(p.title)}</span>
        <span class="tag">${esc(p.start_date || '')}～${esc(p.end_date || '')}</span>
        <span class="tag${p.status === '已采纳' ? '' : ' demo'}">${esc(p.status)}</span>
        <div style="flex:1"></div><button class="btn sm" data-pack="${esc(p.pack_id)}">查看</button></div>`).join('')}
    </div></div>`;
    box.querySelectorAll('[data-pack]').forEach(b => b.onclick = () => showPack(b.dataset.pack));
    return;
  }
  const p = await api('/packs/' + encodeURIComponent(packId));
  const exp = await api(`/packs/${encodeURIComponent(packId)}/export`);
  box.innerHTML = `
    <div class="card"><div class="card-h"><h3>③ 任务包 ${esc(p.pack_id)}</h3>
      <span class="tag">${esc(p.start_date || '')} ～ ${esc(p.end_date || '')}</span>
      <span class="tag${p.status === '已采纳' ? '' : ' demo'}">${esc(p.status)}</span>
      <div style="flex:1"></div>
      <button class="btn sm" id="pkCopy">复制指令</button>
      <button class="btn sm" id="pkDl">下载 JSON</button></div>
      <div class="card-b">
        <div class="row" style="margin-bottom:8px"><span class="hint">包内 ${p.expanded.length} 条来源，只含本次选中材料</span></div>
        <table><thead><tr><th>类型</th><th>来源 ID</th><th>标题</th></tr></thead><tbody>
          ${p.expanded.map(e => `<tr><td>${esc(e.type)}</td><td class="mono">${esc(e.id)}</td>
            <td>${esc(e.title || '')}${e.missing ? ' <span class="tag demo">待补充</span>' : ''}</td></tr>`).join('')}
        </tbody></table>
        <div class="field" style="margin-top:12px"><label>可复制指令（贴给 WorkBuddy）</label>
          <pre class="io" id="pkInstr">${esc(p.instruction)}</pre></div>
        <div class="field"><label>④ 导回 WorkBuddy 返回的 JSON</label>
          <textarea id="rptJson" rows="5" placeholder='{"pack_id":"${esc(p.pack_id)}","body":"……","citations":[{"id":"KB02@v2","type":"knowledge"},{"id":"K02","type":"task"}]}'></textarea>
          <span class="hint">引用 ID 必须能在本机找到，否则拒绝导入；未知来源不做静默通过。</span></div>
        <button class="btn primary" id="rptImport">校验并导入</button>
      </div>
    </div>`;
  $('#pkCopy').onclick = () => { navigator.clipboard.writeText(p.instruction); toast('指令已复制', 'ok'); };
  $('#pkDl').onclick = () => {
    const blob = new Blob([JSON.stringify(exp, null, 2)], { type: 'application/json' });
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = p.pack_id + '.json';
    a.click();
  };
  $('#rptImport').onclick = async () => {
    let payload;
    try { payload = JSON.parse($('#rptJson').value); }
    catch (e) { return toast('返回内容不是合法 JSON：' + e.message, 'err'); }
    try {
      const r = await api('/reports/import', { method: 'POST', body: payload });
      toast('已导入，状态：' + r.status + '（需人工复核后采纳）', 'ok');
      showPack(packId); renderReports();
    } catch (e) { toast(e.message, 'err'); }
  };
}

async function renderReports() {
  const box = $('#rptList');
  if (!box) return;
  const rs = await api('/reports').catch(() => []);
  if (!rs.length) { box.innerHTML = ''; return; }
  box.innerHTML = `<div class="card"><div class="card-h"><h3>⑤ 周报复核与采纳</h3>
    <div style="flex:1"></div><span class="hint">核对来源后再采纳；未确认不显示已采纳</span></div>
    <div class="card-b">${rs.map(r => `
      <div style="border:1px solid var(--line);border-radius:9px;padding:12px 14px;margin-bottom:10px">
        <div class="row" style="margin-bottom:6px">
          <span class="mono">${esc(r.report_id)}</span>
          <span class="tag">包 ${esc(r.pack_id)}</span>
          <span class="tag${r.status === '已采纳' ? '' : ' demo'}">${esc(r.status)}</span>
          <span class="tag">${esc((r.at || '').slice(0, 16).replace('T', ' '))}</span>
          <div style="flex:1"></div>
          ${r.status === '已采纳' ? '' : `<button class="btn sm" data-rej="${esc(r.report_id)}">退回修改</button>
          <button class="btn sm primary" data-adt="${esc(r.report_id)}">确认并采纳</button>`}
        </div>
        <div class="split">
          <div class="body-text" style="max-height:220px;overflow:auto;font-size:12.6px">${esc(r.body)}</div>
          <div>
            <div class="hint" style="margin-bottom:4px">引用来源 ${r.citations.length} 条</div>
            ${r.citations.map(c => {
              const id = typeof c === 'string' ? c : c.id;
              const t = typeof c === 'string' ? '' : (c.type || '');
              return `<span class="chip">${esc(id)}${t ? '<span class="hint">·' + esc(t) + '</span>' : ''}</span>`;
            }).join('')}
            ${r.adopted_at ? `<div class="notice" style="margin-top:8px">采纳时间：${esc(r.adopted_at)}</div>` : ''}
          </div>
        </div>
      </div>`).join('')}</div></div>`;
  box.querySelectorAll('[data-adt]').forEach(b => b.onclick = async () => {
    try { await api('/reports/' + b.dataset.adt + '/adopt', { method: 'POST', body: { note: '人工核对来源后采纳' } });
      toast('已采纳', 'ok'); renderReports(); showPack(null); } catch (e) { toast(e.message, 'err'); }
  });
  box.querySelectorAll('[data-rej]').forEach(b => b.onclick = async () => {
    try { await api('/reports/' + b.dataset.rej + '/reject', { method: 'POST', body: { note: '退回修改' } });
      toast('已退回', 'ok'); renderReports(); } catch (e) { toast(e.message, 'err'); }
  });
}

/* ---------------------------------------------------------------- 数据导入 */
VIEWS.import = async (view) => {
  const hist = await api('/import/history');
  view.innerHTML = `
    <h1 class="page">数据导入</h1>
    <div class="sub">选择文件 → 字段预览 → 去重与冲突预览 → 确认写入 → 结果明细。空日期不是错误日期，按待确认处理。</div>
    <div class="card" style="margin-bottom:14px"><div class="card-b">
      <div class="row" style="margin-bottom:12px">
        <div class="field" style="margin:0;min-width:180px"><label>导入类型</label>
          <select id="impKind">
            <option value="tasks">任务 CSV（02_任务_含重复与缺失.csv）</option>
            <option value="materials">物资 CSV（01_物资台账_含更新.csv）</option>
            <option value="knowledge">知识索引 CSV（00_知识索引.csv）</option>
          </select></div>
        <div class="field" style="margin:0;flex:1"><label>选择 CSV 文件</label>
          <input type="file" id="impFile" accept=".csv,text/csv"></div>
      </div>
      <div class="row">
        <button class="btn primary" id="impPrev">预览</button>
        <span class="hint">只用工作副本；原始种子文件在 种子数据/ 目录，直接选它即可复现验收。</span>
      </div>
    </div></div>
    <div id="impOut"></div>
    <div class="card" style="margin-top:14px"><div class="card-h"><h3>导入批次历史</h3></div>
      <div class="card-b">${hist.length ? `<table><thead><tr><th>批次</th><th>文件</th><th>类型</th><th>时间</th><th>新增</th><th>更新</th><th>跳过</th><th>待确认/冲突</th><th>拒绝</th></tr></thead><tbody>
        ${hist.map(h => `<tr><td class="mono">${esc(h.batch_id)}</td><td>${esc(h.filename)}</td><td>${esc(h.kind)}</td>
          <td class="mono">${esc((h.at || '').slice(0, 16).replace('T', ' '))}</td>
          <td>${h.accepted}</td><td>${h.updated}</td><td>${h.skipped}</td><td>${h.pending}</td>
          <td>${h.rejected || 0}</td></tr>`).join('')}
        </tbody></table>` : '<div class="empty">还没有导入批次。选一个 CSV 试一次。</div>'}
      </div></div>`;

  let pending = null;
  $('#impPrev', view).onclick = async () => {
    const file = $('#impFile', view).files[0];
    if (!file) return toast('先选择一个 CSV 文件', 'err');
    const text = await file.text();
    try {
      const p = await api('/import/preview', {
        method: 'POST', body: { kind: $('#impKind', view).value, filename: file.name, content: text }
      });
      pending = { kind: $('#impKind', view).value, filename: file.name, content: text, preview: p };
      renderPreview(p);
    } catch (e) { toast(e.message, 'err'); }
  };

  function renderPreview(p) {
    const out = $('#impOut');
    const countText = Object.entries(p.counts).map(([k, v]) => `${k} ${v}`).join(' · ');
    out.innerHTML = `<div class="card"><div class="card-h"><h3>预览：${esc(p.filename)}</h3>
      <span class="tag">${p.rows} 行</span><div style="flex:1"></div>
      <span class="hint">${esc(countText)}</span>
      <button class="btn sm primary" id="impCommit">确认写入</button></div>
      <div class="card-b">
      ${p.missing_cols.length ? `<div class="notice warn" style="margin-bottom:10px">缺少必需列：${esc(p.missing_cols.join('、'))}，本次不会写入。</div>` : ''}
      <table><thead><tr><th>行</th><th>ID</th><th>判定</th><th>说明</th></tr></thead><tbody>
        ${p.preview.map(r => `<tr>
          <td>${r.row}</td><td class="mono">${esc(r.key || '—')}</td>
          <td>${r.action.indexOf('拒绝') === 0
            ? `<span class="pill" style="background:#fde8e8;color:#b42318">${esc(r.action)}</span>`
            : `<span class="pill s-${r.action.indexOf('新增') === 0 ? '已完成' : r.action.indexOf('更新') === 0 ? '进行中' : r.action.indexOf('冲突') === 0 ? '待确认' : '待开始'}">${esc(r.action)}</span>`}</td>
          <td class="hint">${esc(r.reason || '')}</td></tr>`).join('')}
      </tbody></table>
      <div class="notice mut" style="margin-top:10px">只有「新增 / 更新」会写入。冲突、拒绝、跳过、待确认的行一律不动——预览怎么判，提交就怎么写，不会偷着落库。</div>
      </div></div>`;
    const btn = $('#impCommit');
    if (btn) btn.onclick = async () => {
      btn.disabled = true;
      try {
        const r = await api('/import/commit', {
          method: 'POST',
          body: { kind: pending.kind, filename: pending.filename, content: pending.content }
        });
        const t = Object.entries(r.counts).map(([k, v]) => `${k} ${v}`).join(' · ');
        toast('已写入，批次 ' + r.batch_id + '：' + t, 'ok');
        render();
      } catch (e) { btn.disabled = false; toast(e.message, 'err'); }
    };
  }
};

/* ---------------------------------------------------------------- 设置 */
VIEWS.settings = async (view) => {
  const d = await api('/settings');
  const e = d.env;
  view.innerHTML = `
    <h1 class="page">设置与备份</h1>
    <div class="sub">备份覆盖数据库与关联资料；恢复演练在独立目录进行，不会动正在使用的数据。</div>
    <div class="grid g2">
      <section class="card"><div class="card-h"><h3>运行环境</h3></div><div class="card-b">
        <div class="kv">
          <dt>Python</dt><dd class="mono">${esc(e.python)}</dd>
          <dt>业务时区</dt><dd>${esc(e.timezone)}</dd>
          <dt>系统今日</dt><dd class="mono">${esc(e.today)}</dd>
          <dt>数据库</dt><dd class="mono" style="word-break:break-all">${esc(e.db_path)}</dd>
          <dt>数据库大小</dt><dd>${(e.db_size / 1024).toFixed(0)} KB</dd>
          <dt>队员访问地址</dt><dd class="mono" style="word-break:break-all">${(d.lan_urls || []).length
            ? d.lan_urls.map(u => esc(u)).join('<br>') : '仅本机可用（启动时设了 WB_HOST=127.0.0.1）'}</dd>
          <dt>我的身份</dt><dd>${esc(mOf(S.member).name)} <span class="hint">（右上角可切换）</span></dd>
          <dt>资料目录</dt><dd class="mono" style="word-break:break-all">${esc(e.doc_dir)}</dd>
          <dt>备份目录</dt><dd class="mono" style="word-break:break-all">${esc(e.backup_dir)}</dd>
          <dt>种子灌入</dt><dd>${esc(e.seeded_at || '—')}</dd>
          <dt>样例状态</dt><dd>${e.demo_purged ? '<span class="tag demo">已清理，重启不灌回</span>' : '演示数据在位（is_demo=1）'}</dd>
        </div>
      </div></section>
      <section class="card"><div class="card-h"><h3>备份与恢复</h3></div><div class="card-b">
        <div class="row" style="margin-bottom:12px">
          <button class="btn primary" id="bkNow">立即备份（数据库 + 资料）</button>
          <span class="hint">导出 CSV 不算完整备份</span>
        </div>
        ${d.backups.length ? `<table><thead><tr><th>备份</th><th>数据库</th><th>资料</th><th></th></tr></thead><tbody>
          ${d.backups.map(b => `<tr><td class="mono">${esc(b.backup_id)}</td>
            <td>${(b.db_size / 1024).toFixed(0)} KB</td><td>${b.has_docs ? '已包含' : '缺'}</td>
            <td><button class="btn sm" data-drill="${esc(b.backup_id)}">恢复演练</button></td></tr>`).join('')}
        </tbody></table>` : '<div class="empty">还没有备份。点上面按钮做一次。</div>'}
        <div id="drillOut" style="margin-top:12px"></div>
      </div></section>
    </div>
    <section class="card" style="margin-top:14px"><div class="card-h"><h3>分享给队员（同一 Wi-Fi）</h3>
      <span class="tag">${(d.lan_urls || []).length ? '局域网可访问' : '仅本机'}</span></div>
      <div class="card-b">
        ${(d.lan_urls || []).length ? `<div class="row" style="margin-bottom:10px">
            ${d.lan_urls.map(u => `<span class="mono" style="background:var(--gray-soft);padding:3px 9px;border-radius:6px">${esc(u)}</span>`).join('')}
            <button class="btn sm" id="copyLink">复制链接</button>
          </div>`
        : `<div class="notice warn">当前只监听本机。用 <b>启动.command</b> 启动（不要设 WB_HOST）才会打印队员地址。</div>`}
        <div class="row">
          <button class="btn" id="copyInvite">复制邀请文案</button>
          <span class="hint">发到 ♠️ 小组群，队员照做即可，不用装任何东西</span>
        </div>
        <div class="notice mut" style="margin-top:10px">
          资料库里发的那份是<b>文档快照</b>：谁在上面改，都不会改到这台主机上的程序和数据。<br>
          真正的协作只有一种——<b>主机一直开着服务，6 个人用浏览器连同一个地址</b>。
          要改代码的人，改完把文件发回主机合并，别各自留一份库。
        </div>
      </div></section>
    <section class="card" style="margin-top:14px"><div class="card-h"><h3>样例数据与安全操作</h3></div>
      <div class="card-b">
        <div class="notice warn">清理演示数据只删除 is_demo=1 的记录，保留你新建的验收记录；清理后重启不会自动灌回。操作不可撤销，请先备份。</div>
        <div class="row" style="margin-top:10px"><button class="btn danger" id="purge">清理演示数据…</button></div>
      </div></section>
    <section class="card" style="margin-top:14px"><div class="card-h"><h3>最近操作</h3></div>
      <div class="card-b">${d.audit.length ? `<table><thead><tr><th>时间</th><th>动作</th><th>对象</th><th>说明</th></tr></thead><tbody>
        ${d.audit.map(a => `<tr><td class="mono">${esc((a.at || '').slice(0, 16).replace('T', ' '))}</td>
          <td>${esc(a.action)}</td><td class="mono">${esc(a.target)}</td><td class="hint">${esc(a.detail || '')}</td></tr>`).join('')}
      </tbody></table>` : '<div class="hint">暂无操作记录。</div>'}</div></section>`;

  const copyLinkBtn = $('#copyLink', view);
  if (copyLinkBtn) copyLinkBtn.onclick = () => copyText((d.lan_urls || [])[0] || location.origin);
  const inviteBtn = $('#copyInvite', view);
  if (inviteBtn) inviteBtn.onclick = () => copyText(inviteText(d.lan_urls));

  $('#bkNow', view).onclick = async () => {
    try { const r = await api('/backup', { method: 'POST' });
      toast('已备份到 ' + r.backup_id, 'ok'); render(); } catch (err) { toast(err.message, 'err'); }
  };
  view.querySelectorAll('[data-drill]').forEach(b => b.onclick = async () => {
    try {
      const r = await api('/restore', { method: 'POST', body: { backup_id: b.dataset.drill } });
      $('#drillOut').innerHTML = `<div class="notice">恢复演练完成${r.verified ? '并校验通过' : '，但校验未通过'}<br>
        目录：<span class="mono">${esc(r.restored_to)}</span><br>
        行数：${Object.entries(r.row_counts).map(([k, v]) => esc(k) + ' ' + v).join(' · ')} · 资料文件 ${r.doc_files} 个</div>`;
      toast('恢复演练完成', 'ok');
    } catch (err) { toast(err.message, 'err'); }
  });
  $('#purge', view).onclick = () => confirmBox('清理演示数据', `
    <p>将删除所有 <b>is_demo=1</b> 的演示记录（任务、物资、知识、日志、资料索引），
    保留你手工新建的验收记录。</p>
    <div class="notice warn">此操作不可撤销，建议先做一次备份。清理后重启不会再自动灌入样例。</div>`,
    '确认清理', async () => {
      const r = await api('/purge-demo', { method: 'POST' });
      closeModal();
      toast('已清理：' + Object.entries(r.removed).map(([k, v]) => k + ' ' + v).join('，'), 'ok');
      render();
    }, true);
};

/* ---------------------------------------------------------------- 团队群 */
const KIND_CLS = { '讨论': 'k-talk', '进度': 'k-prog', '求助': 'k-help', '决定': 'k-dec', '交接': 'k-hand' };
const READ_KEY = 'wb_team_read_ms';

function mOf(id) {
  const list = (S.team && S.team.members) || [];
  return list.find(m => m.member_id === id) || { name: '（未知成员）', color: '#98a2b3', initials: '?' };
}
const hm = iso => (iso || '').slice(11, 16);

function linkify(text) {
  return esc(text).replace(/#(W\d{2})/g,
    '<a href="javascript:void 0" class="wpref" data-wp="$1">#$1</a>');
}

function paintNavDot(on) {
  const el = $('#navDot');
  if (el) el.classList.toggle('on', !!on);
}

function markRead() {
  localStorage.setItem(READ_KEY, String(Date.now()));
  paintNavDot(false);
}

function checkUnread(t) {
  const at = Date.parse((t && t.stats && t.stats.last_message_at) || '') || 0;
  paintNavDot(at > Number(localStorage.getItem(READ_KEY) || 0) && S.route !== 'team');
}

function memberCard(m) {
  const pct = m.wp_total ? Math.round(m.wp_done / m.wp_total * 100) : 0;
  return `<section class="card mcard" data-member="${esc(m.member_id)}">
    <div class="row">
      <span class="av lg" style="background:${esc(m.color || '#98a2b3')}">${esc(m.initials)}</span>
      <div style="min-width:0">
        <div class="row" style="gap:6px"><b>${esc(m.name)}</b>
          <span class="pres ${m.online ? 'on' : ''}" title="${m.online ? '在线' : '离线'}"></span></div>
        <div class="hint">${esc(m.role || '未填职责')} · ${esc(m.group_key || '-')} 组</div>
      </div>
    </div>
    <div class="bar"><i style="width:${pct}%"></i></div>
    <div class="row hint" style="margin-top:6px">
      <span>工作点 ${m.wp_done}/${m.wp_total}</span>
      <div style="flex:1"></div>
      <span>${m.online ? '在线' : (m.last_seen ? '最后 ' + hm(m.last_seen) : '未上线')}</span>
    </div>
  </section>`;
}

function wpRow(w) {
  return `<div class="wp-row" data-wp="${esc(w.wp_id)}">
    <b class="mono">${esc(w.wp_id)}</b>
    <span class="wp-t">${esc(w.title)}</span>
    <span class="pill s-${esc(w.status)}">${esc(w.status)}</span>
  </div>`;
}

/* 团队面板：成员卡 + 工作点分组，抽成可单独重绘的片段，
   这样 8 秒轮询时只换这两块，不会打断正在打的字。 */
function teamPanelsHtml(t) {
  const cards = t.members.map(memberCard).join('');
  const groups = t.members.map(m => {
    const mine = t.workpoints.filter(w => w.owner_id === m.member_id);
    return `<div class="wp-group">
      <div class="wp-gh"><span class="pres ${m.online ? 'on' : ''}"></span>
        <b>${esc(m.name)}</b><span class="hint">${esc(m.role || '')}</span>
        <div style="flex:1"></div><span class="tag">${mine.filter(w => w.status === '已完成').length}/${mine.length}</span></div>
      ${mine.length ? mine.map(wpRow).join('') : '<div class="hint" style="padding:6px 2px">还没有认领工作点</div>'}
    </div>`;
  }).join('');
  const free = t.workpoints.filter(w => !w.owner_id);
  const list = groups + (free.length ? `<div class="wp-group"><div class="wp-gh"><b>未认领</b>
    <div style="flex:1"></div><span class="tag">${free.length}</span></div>${free.map(wpRow).join('')}</div>` : '');
  return { cards, list };
}

function teamSig(t) {
  if (!t) return '';
  const a = t.members.map(m => [m.member_id, m.name, m.role, m.wp_done, m.wp_total, m.online ? 1 : 0].join('~'));
  const b = t.workpoints.map(w => [w.wp_id, w.owner_id || '', w.status].join('~'));
  return a.join('|') + '#' + b.join('|');
}

function stampTeam(view) {
  const el = view && view.querySelector('#teamStamp');
  if (el) el.textContent = new Date().toLocaleTimeString('zh-CN', { hour12: false });
}

function bindTeamPanels(view) {
  view.querySelectorAll('[data-member]').forEach(el =>
    el.onclick = () => openMember(el.dataset.member));
  view.querySelectorAll('[data-wp]').forEach(el =>
    el.onclick = () => openWorkpoint(el.dataset.wp));
}

function paintTeamPanels(view, t) {
  const p = teamPanelsHtml(t);
  const c = view.querySelector('#teamCards');
  const l = view.querySelector('#wpList');
  if (c) c.innerHTML = p.cards;
  if (l) l.innerHTML = p.list;
  const tag = view.querySelector('#wpDoneTag');
  if (tag) tag.textContent = `已完成 ${t.stats.wp_done}/${t.stats.wp_total}`;
  bindTeamPanels(view);
  stampTeam(view);
}

VIEWS.team = async (view) => {
  const t = await api('/team');
  S.team = t;
  const meId = S.member || (t.members[0] && t.members[0].member_id) || '';
  const me = t.members.find(m => m.member_id === meId) || t.members[0] || { name: '未选身份' };
  const panels = teamPanelsHtml(t);

  view.innerHTML = `
    <h1 class="page">团队群</h1>
    <div class="sub">6 个人连同一台机器上的同一个库：谁改了什么、说了什么，都按身份记名。
      在线状态按最近 5 分钟心跳判断，离线的人也能看到全部消息。</div>

    <div class="row hint" style="margin-bottom:8px">
      <span>工作点与在线状态每 8 秒自动同步 · 更新于 <b class="mono" id="teamStamp">--:--:--</b></span>
      <div style="flex:1"></div>
      <button class="btn sm" id="teamRefresh">立即刷新</button>
    </div>

    <div class="grid g3" id="teamCards" style="margin-bottom:16px">
      ${panels.cards}
    </div>

    <div class="team-split">
      <section class="card chat-card">
        <div class="card-h">
          <h3>群消息</h3><span class="tag" id="msgCount">${t.stats.messages} 条</span>
          <div style="flex:1"></div>
          <select id="msgKindFilter" class="btn sm">
            <option value="">全部类型</option>
            ${t.kinds.map(k => `<option>${esc(k)}</option>`).join('')}
          </select>
        </div>
        <div id="pinnedBox"></div>
        <div class="chat-list" id="chatList"><div class="loading">加载中…</div></div>
        <div class="composer">
          <div class="row" style="margin-bottom:6px">
            <select id="msgKind" class="btn sm" title="消息类型">
              ${t.kinds.map(k => `<option${k === '讨论' ? ' selected' : ''}>${esc(k)}</option>`).join('')}
            </select>
            <input id="msgRef" class="btn sm mono" style="width:130px" placeholder="关联 #W08（可空）">
            <div style="flex:1"></div>
            <span class="hint" id="meHint">以 ${esc(me.name)} 身份发言</span>
          </div>
          <div class="row" style="align-items:flex-end">
            <textarea id="msgText" rows="2" placeholder="结论 + 依据 + 下一步。Enter 发送，Shift+Enter 换行"></textarea>
            <button class="btn primary" id="msgSend" style="height:38px">发送</button>
          </div>
        </div>
      </section>

      <section class="card">
        <div class="card-h"><h3>工作点认领</h3><span class="tag" id="wpDoneTag">已完成 ${t.stats.wp_done}/${t.stats.wp_total}</span></div>
        <div class="hint" style="margin-bottom:8px">点任意工作点可改负责人和状态；改完这里和各自卡片同步。</div>
        <div class="wp-list" id="wpList">${panels.list}</div>
      </section>
    </div>`;

  bindTeamPanels(view);
  stampTeam(view);
  $('#teamRefresh', view).onclick = async () => {
    const n = await api('/team');
    S.team = n;
    paintTeamPanels(view, n);
    toast('已刷新', 'ok');
  };
  $('#msgSend', view).onclick = () => sendMsg(view);
  $('#msgText', view).addEventListener('keydown', e => {
    if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); sendMsg(view); }
  });
  $('#msgKindFilter', view).onchange = () => loadChat(view);

  await loadChat(view);
  if (S.poll) clearInterval(S.poll);
  S.poll = setInterval(() => tickTeam(view), 8000);
};

/* 轮询：聊天每次都拉；团队数据只在签名变化时重绘，避免打断输入。 */
async function tickTeam(view) {
  if (S.route !== 'team') return;
  loadChat(view, true);
  try {
    const n = await api('/team');
    const changed = teamSig(S.team) !== teamSig(n);
    S.team = n;
    if (changed) paintTeamPanels(view, n);
  } catch (e) { /* 网络抖动忽略，下一轮再试 */ }
}

function msgHtml(m) {
  const color = mOf(m.member_id).color || '#98a2b3';
  const mine = m.member_id === S.member;
  return `<div class="msg${mine ? ' mine' : ''}">
    <span class="av" style="background:${esc(color)}">${esc((m.name || '?').slice(0, 1))}</span>
    <div class="bubble">
      <div class="meta">
        <b>${esc(m.name)}</b>
        <span class="kind ${KIND_CLS[m.kind] || 'k-talk'}">${esc(m.kind)}</span>
        <span class="hint mono">${esc(hm(m.at))}</span>
        ${m.ref ? `<span class="tag mono">${esc(m.ref)}</span>` : ''}
        <div style="flex:1"></div>
        <button class="mini" data-pinmsg="${esc(m.msg_id)}" data-pinned="${m.pinned ? 1 : 0}">${m.pinned ? '取消置顶' : '置顶'}</button>
      </div>
      <div class="tx">${linkify(m.text)}</div>
    </div>
  </div>`;
}

function paintPinned(pinned, view) {
  const box = $('#pinnedBox', view);
  if (!box) return;
  box.innerHTML = pinned && pinned.length ? `<div class="pinned">
      <div class="pin-h">已定事项 · ${pinned.length}</div>
      ${pinned.map(m => `<div class="pin-i"><b>${esc(m.name)}</b>
        <span class="hint mono">${esc(hm(m.at))}</span><br>${linkify(m.text)}</div>`).join('')}
    </div>` : '';
}

async function loadChat(view, silent) {
  const box = $('#chatList', view);
  if (!box) return;
  const kind = ($('#msgKindFilter', view) || {}).value || '';
  const atBottom = box.scrollHeight - box.scrollTop - box.clientHeight < 80;
  const d = await api('/team/messages?kind=' + encodeURIComponent(kind));
  box.innerHTML = d.items.length
    ? d.items.map(msgHtml).join('')
    : `<div class="empty">还没有人发言。第一条建议：报一下自己认领的工作点，格式「W08 进行中 / 依据 / 下一步」。</div>`;
  paintPinned(d.pinned, view);
  const c = $('#msgCount', view); if (c) c.textContent = d.count + ' 条';
  box.querySelectorAll('[data-pinmsg]').forEach(b => b.onclick = async () => {
    try {
      await api('/team/messages/' + b.dataset.pinmsg + '/pin', {
        method: 'POST', body: { pinned: b.dataset.pinned !== '1' } });
      await loadChat(view, true);
      toast(b.dataset.pinned === '1' ? '已取消置顶' : '已置顶为结论', 'ok');
    } catch (e) { toast(e.message, 'err'); }
  });
  box.querySelectorAll('.wpref').forEach(a => a.onclick = () => openWorkpoint(a.dataset.wp));
  if (atBottom || !silent) box.scrollTop = box.scrollHeight;
  markRead();
}

async function sendMsg(view) {
  const ta = $('#msgText', view);
  const text = ta.value.trim();
  if (!text) { toast('先说点什么', 'err'); return; }
  if (!S.member) { toast('请先在右上角选择你的身份', 'err'); return; }
  const btn = $('#msgSend', view);
  btn.disabled = true;
  try {
    await api('/team/messages', { method: 'POST', body: {
      text, kind: $('#msgKind', view).value, ref: $('#msgRef', view).value.trim() } });
    ta.value = ''; $('#msgRef', view).value = '';
    await loadChat(view, true);
    await refreshTeam();
  } catch (e) { toast(e.message, 'err'); }
  btn.disabled = false;
}

async function refreshTeam() {
  S.team = await api('/team');
  return S.team;
}

async function openMember(mid) {
  const t = S.team || await refreshTeam();
  const m = t.members.find(x => x.member_id === mid);
  if (!m) return;
  modal('成员资料 · ' + m.member_id, `
    <div class="field"><label>显示姓名</label><input id="mName" value="${esc(m.name)}" maxlength="24"></div>
    <div class="field"><label>职责</label><input id="mRole" value="${esc(m.role || '')}" maxlength="24"></div>
    <div class="hint">改名后，群里历史消息保留当时的署名；重名会导致任务归属统计混在一起。</div>`,
    `<button class="btn" data-close>取消</button><button class="btn primary" id="mSave">保存</button>`);
  $('#mSave').onclick = async () => {
    try {
      await api('/team/members/' + mid, { method: 'PUT', body: {
        name: $('#mName').value.trim(), role: $('#mRole').value.trim() } });
      closeModal(); toast('已更新', 'ok'); render();
    } catch (e) { toast(e.message, 'err'); }
  };
}

async function openWorkpoint(wpId) {
  const [wps, t] = await Promise.all([api('/workpoints'),
    S.team ? Promise.resolve(S.team) : refreshTeam()]);
  const wp = wps.find(w => w.wp_id === wpId);
  if (!wp) { toast('没有这个工作点：' + wpId, 'err'); return; }
  modal('工作点 ' + wp.wp_id, `
    <p style="margin-top:0"><b>${esc(wp.title)}</b></p>
    <div class="split">
      <div class="field"><label>负责人</label><select id="wpOwner">
        <option value="">未认领</option>
        ${t.members.map(m => `<option value="${esc(m.member_id)}"${wp.owner_id === m.member_id ? ' selected' : ''}>${esc(m.name)}（${esc(m.role || '')}）</option>`).join('')}
      </select></div>
      <div class="field"><label>状态</label><select id="wpStatus">
        ${(t.wp_status || []).map(s => `<option${wp.status === s ? ' selected' : ''}>${esc(s)}</option>`).join('')}
      </select></div>
    </div>
    <div class="field"><label>备注 / 卡点</label><textarea id="wpNote" rows="3">${esc(wp.note || '')}</textarea></div>
    <div class="notice mut">变更会记一条操作记录（设置与备份页可查），署名是当前身份：${esc(mOf(S.member).name)}。</div>`,
    `<button class="btn" data-close>取消</button><button class="btn primary" id="wpSave">保存</button>`);
  $('#wpSave').onclick = async () => {
    try {
      await api('/workpoints/' + wp.wp_id, { method: 'PUT', body: {
        owner_id: $('#wpOwner').value, status: $('#wpStatus').value,
        note: $('#wpNote').value.trim() } });
      closeModal(); toast('工作点已更新', 'ok'); render();
    } catch (e) { toast(e.message, 'err'); }
  };
}

/* ---------------------------------------------------------------- 身份与心跳 */
async function initMe() {
  try {
    const t = await api('/team');
    S.team = t;
    if (!S.member || !t.members.some(m => m.member_id === S.member)) {
      S.member = (t.members[0] || {}).member_id || '';
      if (S.member) localStorage.setItem('wb_member', S.member);
    }
    const slot = $('#meSlot');
    slot.innerHTML = `<span class="hint">我是</span>
      <select id="meSel" class="btn sm" title="选择你的身份，发言和操作记录会署这个名">
        ${t.members.map(m => `<option value="${esc(m.member_id)}"${m.member_id === S.member ? ' selected' : ''}>${esc(m.name)}</option>`).join('')}
      </select>
      <span class="tag" id="onlineTag">在线 ${t.stats.online}/${t.stats.members}</span>`;
    $('#meSel').onchange = e => {
      S.member = e.target.value;
      localStorage.setItem('wb_member', S.member);
      toast('身份已切换为 ' + mOf(S.member).name, 'ok');
      checkUnread(S.team);
      if (S.route === 'team') render();
      else { const h = $('#meHint'); if (h) h.textContent = '以 ' + mOf(S.member).name + ' 身份发言'; }
    };
    checkUnread(t);
    beat();
    setInterval(beat, 60000);
    setInterval(async () => {
      try {
        const n = await api('/team');
        const tag = $('#onlineTag');
        if (tag) tag.textContent = `在线 ${n.stats.online}/${n.stats.members}`;
        checkUnread(n);
        // 团队页的重绘交给 tickTeam，这里不抢先改 S.team，否则会吃掉变化信号
        if (S.route !== 'team') S.team = n;
      } catch (e) { /* 网络抖动忽略，下一轮再试 */ }
    }, 30000);
  } catch (e) { /* 团队接口异常不阻塞其他页面 */ }
}

async function beat() {
  if (!S.member) return;
  try { await api('/team/heartbeat', { method: 'POST', body: { member_id: S.member } }); }
  catch (e) { /* 心跳失败静默 */ }
}

function initTop() {
  const d = new Date();
  const wk = '日一二三四五六'[d.getDay()];
  $('#topDate').innerHTML = `<b>${d.getFullYear()}年${d.getMonth() + 1}月${d.getDate()}日</b> 星期${wk}`;
  const slot = $('#simSlot');
  slot.innerHTML = `<select id="simSel" class="btn sm" style="padding:6px 9px">
      <option value="">真实今天（${localDate(d)}）</option>
      <option value="2026-10-30">模拟日期 2026-10-30（历史样例）</option>
    </select>`;
  $('#simSel').onchange = e => {
    S.simDate = e.target.value;
    if (S.route === 'overview') render();
    else { toast(e.target.value ? '模拟日期已设为 ' + e.target.value + '，回到总览查看' : '已切回真实今天', 'ok'); go('#/overview'); }
  };
  $('#btnNewTask').onclick = () => openTask(null);
  $('#globalSearch').addEventListener('keydown', e => {
    if (e.key !== 'Enter') return;
    const q = e.target.value.trim();
    if (!q) return;
    if (S.route === 'knowledge' || S.route === 'knowledgeItem') { S.filters.tasks.kq = q; go('#/knowledge'); render(); }
    else { S.filters.tasks.q = q; S.filters.tasks.status = ''; S.filters.tasks.project = ''; go('#/tasks'); }
  });
}

window.addEventListener('hashchange', render);
initTop();
initMe();
render();
