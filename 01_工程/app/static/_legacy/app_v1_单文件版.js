/* 黑桃组 · 救援机构 AI 工作台 · 前端路由与视图
   契约 v1.0 ｜ 骨架：傅钰（A）
   各模块负责人替换自己的 render 函数即可，路由与数据接口不要动。
   ---------------------------------------------------------------- */

const API = {
  async get(path, params) {
    const q = params ? '?' + new URLSearchParams(params) : '';
    const r = await fetch('/api' + path + q);
    const j = await r.json();
    if (!j.ok) throw new Error(j.error || '接口错误');
    return j.data;
  },
  async post(path, body) {
    const r = await fetch('/api' + path, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body || {})
    });
    const j = await r.json();
    if (!j.ok) throw new Error(j.error || '接口错误');
    return j.data;
  }
};

/* ---------- 工具 ---------- */
const esc = s => String(s ?? '').replace(/[&<>"']/g, c =>
  ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

/** 空值统一显示「待确认」——契约规则 3，不许空字符串、不许 1970 */
const nz = (v, cls = '') => {
  if (v === null || v === undefined || String(v).trim() === '') {
    return `<span class="unknown ${cls}">待确认</span>`;
  }
  return esc(v);
};

const tag = v => v ? `<span class="tag tag-${esc(v)}">${esc(v)}</span>` : `<span class="unknown">待确认</span>`;

const toast = (msg, isErr) => {
  const el = document.getElementById('toast');
  el.textContent = msg;
  el.className = 'toast show' + (isErr ? ' err' : '');
  clearTimeout(el._t);
  el._t = setTimeout(() => (el.className = 'toast'), 2600);
};

const stripTime = ts => ts ? String(ts).replace('T', ' ').slice(0, 16) : '';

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

/* ---------- 1. 工作总览 ---------- */
async function renderDashboard(view) {
  const d = await API.get('/overview');
  const st = d.tasks_by_status || {};
  const pr = d.tasks_by_priority || {};
  const row = (label, n, total, color) => {
    const pct = total ? Math.round(n / total * 100) : 0;
    return `<div style="display:flex;align-items:center;gap:10px;margin-bottom:9px">
      <span style="width:64px;font-size:12.5px;color:var(--text-2)">${label}</span>
      <span style="flex:1;height:7px;background:#eef0f3;border-radius:4px;overflow:hidden">
        <span style="display:block;height:100%;width:${pct}%;background:${color}"></span></span>
      <span style="width:56px;text-align:right;font-size:12.5px;font-variant-numeric:tabular-nums">${n} / ${total}</span>
    </div>`;
  };

  view.innerHTML = `
    <div class="grid grid-4" style="margin-bottom:18px">
      ${[
        ['项目', d.projects, 'P01 / P02'],
        ['任务', d.tasks, `已完成 ${st['已完成'] || 0} 条`],
        ['物资', d.materials, `待检 ${d.materials_pending} 项`],
        ['知识版本', d.kb_versions, `${d.kb_ids} 个逻辑 ID`]
      ].map(([k, v, sub]) => `
        <div class="metric"><div class="k">${k}</div>
          <div class="v">${v}</div><div class="sub">${sub}</div></div>`).join('')}
    </div>

    <div class="grid grid-2">
      <div class="card">
        <div class="card-head"><h2>任务状态分布</h2><span class="hint">共 ${d.tasks} 条</span></div>
        <div class="card-body">
          ${row('已完成', st['已完成'] || 0, d.tasks, 'var(--ok)')}
          ${row('进行中', st['进行中'] || 0, d.tasks, 'var(--brand)')}
          ${row('待确认', st['待确认'] || 0, d.tasks, '#d08a1a')}
          ${row('待开始', st['待开始'] || 0, d.tasks, '#98a1af')}
        </div>
      </div>
      <div class="card">
        <div class="card-head"><h2>任务优先级</h2><span class="hint">高优先先做</span></div>
        <div class="card-body">
          ${row('高', pr['高'] || 0, d.tasks, '#c0392b')}
          ${row('中', pr['中'] || 0, d.tasks, '#d08a1a')}
          ${row('低', pr['低'] || 0, d.tasks, '#98a1af')}
          <div class="note" style="margin-top:6px">
            日志 ${d.logs} 条 · 资料 ${d.resources} 条 · 队员名册 ${d.members} 人
          </div>
        </div>
      </div>
    </div>

    <div class="card">
      <div class="card-head"><h2>数据一致性</h2><span class="hint">六项核对基准</span></div>
      <div class="card-body">
        <div class="note">
          项目 2 ｜ 任务 8 ｜ 日志 6 ｜ 资料 4 ｜ 知识版本 7 ｜ 物资 10<br>
          这三处数字来自同一张表，改动任务后总览与项目详情会同时变化。
          <a href="#/settings" style="color:var(--brand)">去设置页做恢复核对 →</a>
        </div>
      </div>
    </div>`;
}

/* ---------- 2. 任务中心 ---------- */
async function renderTasks(view) {
  const [rows, projs] = await Promise.all([
    API.get('/list', { table: 'tasks' }),
    API.get('/list', { table: 'projects' })
  ]);
  const pm = Object.fromEntries(projs.map(p => [p.project_id, p.name]));

  view.innerHTML = `
    <div class="card">
      <div class="card-head">
        <h2>任务列表</h2>
        <span class="hint">${rows.length} 条 · 按源数据 updated_at 倒序 ｜ 增删改交互由王爱红（C）接入</span>
      </div>
      <div class="card-body flush">
        ${rows.length ? `<table>
          <thead><tr>
            <th>任务ID</th><th>标题</th><th>所属项目</th><th>负责人</th>
            <th>截止日期</th><th>优先级</th><th>状态</th><th>源数据时间</th>
          </tr></thead>
          <tbody>${rows.map(r => `<tr>
            <td class="mono">${esc(r.task_id)}</td>
            <td>${esc(r.title)}</td>
            <td class="dim">${esc(pm[r.project_id] || r.project_id || '')}</td>
            <td>${nz(r.owner)}</td>
            <td class="num">${nz(r.due_date)}</td>
            <td>${tag(r.priority)}</td>
            <td>${tag(r.status)}</td>
            <td class="mono dim">${esc(stripTime(r.updated_at))}</td>
          </tr>`).join('')}</tbody>
        </table>` : `<div class="empty">暂无任务</div>`}
      </div>
    </div>
    <div class="note">
      K05「确认教室设备」的负责人与截止日期均为空，界面显示「待确认」——这是预期行为，
      数据库里存的是 <code>NULL</code>，不是空字符串，导出 CSV 时这两格仍为空。
    </div>`;
}

/* ---------- 3. 项目管理 ---------- */
async function renderProjects(view) {
  const [projs, tasks] = await Promise.all([
    API.get('/list', { table: 'projects' }),
    API.get('/list', { table: 'tasks' })
  ]);
  const cnt = pid => tasks.filter(t => t.project_id === pid);

  view.innerHTML = projs.map(p => {
    const ts = cnt(p.project_id);
    const done = ts.filter(t => t.status === '已完成').length;
    return `
    <div class="card">
      <div class="card-head">
        <h2>${esc(p.project_id)} · ${esc(p.name)}</h2>
        <span class="hint">${ts.length} 个任务 · 已完成 ${done}</span>
      </div>
      <div class="card-body">
        <div class="note" style="margin-bottom:12px">
          目标：${nz(p.goal)}　｜　${nz(p.start_date)} → ${nz(p.due_date)}　｜　${tag(p.status)}
        </div>
        ${ts.length ? `<table>
          <thead><tr><th>任务ID</th><th>标题</th><th>负责人</th><th>截止</th><th>状态</th></tr></thead>
          <tbody>${ts.map(t => `<tr>
            <td class="mono">${esc(t.task_id)}</td><td>${esc(t.title)}</td>
            <td>${nz(t.owner)}</td><td class="num">${nz(t.due_date)}</td><td>${tag(t.status)}</td>
          </tr>`).join('')}</tbody></table>` : `<div class="empty">该项目暂无任务</div>`}
      </div>
    </div>`;
  }).join('');
}

/* ---------- 4. 知识库 ---------- */
async function renderKB(view) {
  const rows = await API.get('/list', { table: 'knowledge' });
  const team = rows.filter(r => r.doc_type === '队务知识');
  const pro = rows.filter(r => r.doc_type === '专业资料');
  const groups = {};
  team.forEach(r => (groups[r.knowledge_id] = groups[r.knowledge_id] || []).push(r));

  view.innerHTML = `
    <div class="card">
      <div class="card-head">
        <h2>队务知识</h2>
        <span class="hint">${team.length} 个版本 / ${Object.keys(groups).length} 个逻辑 ID ｜ 检索由李海峰（B）接入</span>
      </div>
      <div class="card-body flush">
        <table>
          <thead><tr><th>知识ID</th><th>版本</th><th>标题</th><th>分类</th><th>版本状态</th><th>更新日期</th><th>正文</th></tr></thead>
          <tbody>${team.map(r => `<tr>
            <td class="mono">${esc(r.knowledge_id)}</td>
            <td class="mono">${esc(r.version)}</td>
            <td>${esc(r.title)}</td>
            <td class="dim">${esc(r.category || '')}</td>
            <td>${tag(r.version_status)}</td>
            <td class="num dim">${esc(r.update_date || '')}</td>
            <td class="dim">${r.body ? Math.round(r.body.length / 100) / 10 + 'k 字' : '未入库'}</td>
          </tr>`).join('')}</tbody>
        </table>
      </div>
    </div>

    <div class="card">
      <div class="card-head">
        <h2>专业资料</h2>
        <span class="hint">${pro.length} 份原件 · 索引卡片，正文不入库</span>
      </div>
      <div class="card-body flush">
        <table>
          <thead><tr><th>资料ID</th><th>标题</th><th>语言</th><th>页数</th><th>文件名</th></tr></thead>
          <tbody>${pro.map(r => `<tr>
            <td class="mono">${esc(r.knowledge_id)}@${esc(r.version)}</td>
            <td>${esc(r.title)}</td>
            <td class="dim">${esc(r.lang || '')}</td>
            <td class="num">${nz(r.pages)}</td>
            <td class="mono dim">${esc(r.file_name || '')}</td>
          </tr>`).join('')}</tbody>
        </table>
      </div>
    </div>

    <div class="note">
      KB02「物资借还登记」有 v1（历史）与 v2（当前有效）两个版本，主键是
      <code>(knowledge_id, version)</code> 复合键。检索「先登记」应只命中 v2 正文且返回片段——
      这是 KB-T02 的判定标准。
    </div>`;
}

/* ---------- 5. 物资台账 ---------- */
async function renderMaterials(view) {
  const rows = await API.get('/list', { table: 'materials' });
  const pending = rows.filter(r => r.status === '待检');

  view.innerHTML = `
    <div class="grid grid-4" style="margin-bottom:18px">
      <div class="metric"><div class="k">物资 ID</div><div class="v">${rows.length}</div><div class="sub">原始 11 行去重后</div></div>
      <div class="metric"><div class="k">待检</div><div class="v" style="color:var(--danger)">${pending.length}</div>
        <div class="sub">${pending.map(p => p.material_id).join(' / ') || '—'}</div></div>
      <div class="metric"><div class="k">责任人未知</div><div class="v">${rows.filter(r => !r.owner).length}</div>
        <div class="sub">显示「待确认」</div></div>
      <div class="metric"><div class="k">库位</div><div class="v">${new Set(rows.map(r => r.location).filter(Boolean)).size}</div>
        <div class="sub">A/B/C/D/E 区</div></div>
    </div>

    <div class="card">
      <div class="card-head">
        <h2>物资台账</h2>
        <span class="hint">导入去重与变更留痕由王丹（D）接入</span>
      </div>
      <div class="card-body flush">
        <table>
          <thead><tr><th>ID</th><th>名称</th><th>类别</th><th>数量</th><th>单位</th>
            <th>状态</th><th>库位</th><th>责任人</th><th>盘点日期</th><th>源数据时间</th></tr></thead>
          <tbody>${rows.map(r => `<tr>
            <td class="mono">${esc(r.material_id)}</td>
            <td>${esc(r.name)}</td>
            <td class="dim">${esc(r.category || '')}</td>
            <td class="num" style="text-align:right">${r.qty}</td>
            <td class="dim">${esc(r.unit)}</td>
            <td>${tag(r.status)}</td>
            <td class="mono dim">${esc(r.location || '')}</td>
            <td>${nz(r.owner)}</td>
            <td class="num dim">${esc(r.check_date || '')}</td>
            <td class="mono dim">${esc(stripTime(r.updated_at))}</td>
          </tr>`).join('')}</tbody>
        </table>
      </div>
    </div>

    <div class="note">
      M03「对讲机」在源数据里出现两次（5 台 / 6 台），按 <code>updated_at</code> 取最新 →
      <strong>6 台</strong>。数量与单位成对存储，<strong>不做跨单位求和</strong>。
      M07「绳包」责任人未知、状态待检，<strong>不得显示为可借用</strong>。
    </div>`;
}

/* ---------- 6. 工作日志 ---------- */
async function renderLogs(view) {
  const [rows, projs] = await Promise.all([
    API.get('/list', { table: 'logs' }),
    API.get('/list', { table: 'projects' })
  ]);
  const pm = Object.fromEntries(projs.map(p => [p.project_id, p.name]));

  view.innerHTML = `
    <div class="card">
      <div class="card-head">
        <h2>工作日志</h2>
        <span class="hint">${rows.length} 条 · 周报选材窗口 2026-10-26 至 2026-10-30 ｜ 勾选与周报联动由王文娇（E）接入</span>
      </div>
      <div class="card-body flush">
        <table>
          <thead><tr><th>日志ID</th><th>日期</th><th>所属项目</th><th>关联任务</th>
            <th>工作内容</th><th>证据ID</th><th>状态</th><th>入周报</th></tr></thead>
          <tbody>${rows.map(r => `<tr>
            <td class="mono">${esc(r.log_id)}</td>
            <td class="num">${esc(r.log_date)}</td>
            <td class="dim">${esc(pm[r.project_id] || '')}</td>
            <td class="mono dim">${esc(r.task_id || '')}</td>
            <td>${esc(r.content)}</td>
            <td class="mono">${esc(r.evidence_id || '')}</td>
            <td>${tag(r.status)}</td>
            <td class="dim">${r.in_weekly ? '✓' : '—'}</td>
          </tr>`).join('')}</tbody>
        </table>
      </div>
    </div>
    <div class="note">
      日志说「已完成」不等于任务真的完成——任务状态只看 <code>tasks.status</code>。
      周报引用日志时按 ID 关联，不按标题推断。
    </div>`;
}

/* ---------- 7. AI 周报（骨架，王文娇接入） ---------- */
async function renderReport(view) {
  view.innerHTML = `
    <div class="card">
      <div class="card-head"><h2>周报闭环四步</h2><span class="hint">责任人：王文娇（E）</span></div>
      <div class="card-body">
        <table>
          <thead><tr><th style="width:52px">步骤</th><th>动作</th><th>对应表</th><th>完成标准</th></tr></thead>
          <tbody>
            <tr><td class="mono">①</td><td>选材：勾选日志与知识</td><td class="mono">logs.in_weekly</td><td>包内只含所选条目</td></tr>
            <tr><td class="mono">②</td><td>生成任务包（唯一包ID）</td><td class="mono">report_packs</td><td>可导出、带来源 ID</td></tr>
            <tr><td class="mono">③</td><td>交给 WorkBuddy 执行</td><td class="dim">—</td><td>留存指令原文与原始输出</td></tr>
            <tr><td class="mono">④</td><td>导回校验 + 采纳</td><td class="mono">reports</td><td>错来源 ID 被拒收</td></tr>
          </tbody>
        </table>
      </div>
    </div>
    <div class="phase">
      <strong>本区待接入</strong>
      选材勾选、任务包生成、导回校验、采纳状态机由王文娇实现。数据表 <code>report_packs</code> 与
      <code>reports</code> 已在契约 v1.0 中定义，字段勿改。
    </div>`;
}

/* ---------- 8. 数据导入（骨架，王丹接入） ---------- */
async function renderImporter(view) {
  const batches = await API.get('/list', { table: 'import_batches' });
  view.innerHTML = `
    <div class="card">
      <div class="card-head"><h2>导入批次</h2><span class="hint">${batches.length} 批 ｜ 导入器由王丹（D）接入</span></div>
      <div class="card-body flush">
        ${batches.length ? `<table>
          <thead><tr><th>批次ID</th><th>时间</th><th>文件</th><th>目标表</th>
            <th>读取</th><th>新增</th><th>更新</th><th>跳过</th><th>冲突</th><th>操作人</th></tr></thead>
          <tbody>${batches.map(b => `<tr>
            <td class="mono">${esc(b.batch_id)}</td>
            <td class="num dim">${esc(stripTime(b.imported_at))}</td>
            <td class="mono">${esc(b.file_name)}</td>
            <td class="mono dim">${esc(b.target_table)}</td>
            <td class="num">${b.rows_total}</td><td class="num">${b.rows_inserted}</td>
            <td class="num">${b.rows_updated}</td><td class="num">${b.rows_skipped}</td>
            <td class="num">${b.rows_conflict}</td><td class="dim">${esc(b.operator || '')}</td>
          </tr>`).join('')}</tbody></table>` : `<div class="empty">暂无导入记录</div>`}
      </div>
    </div>
    <div class="phase">
      <strong>本区待接入</strong>
      导入必须三步：<b>预览 → 提示重复与冲突 → 接受/跳过留记录</b>，不许一按就进库。
      第二次导入同一文件，成功导入行数必须为 0。
    </div>`;
}

/* ---------- 9. 设置与备份（傅钰自做，直接可用） ---------- */
async function renderSettings(view) {
  const [meta, st, backups, ping] = await Promise.all([
    API.get('/list', { table: 'app_meta' }),
    API.get('/settings'),
    API.get('/backups'),
    API.get('/ping').catch(() => ({ lan: [], port: '' }))
  ]);
  const lan = (ping.lan || []).filter(Boolean);

  view.innerHTML = `
    <div class="card">
      <div class="card-head"><h2>运行位置</h2><span class="hint">换电脑 / 交给评委时要能指到这里</span></div>
      <div class="card-body flush">
        <table>
          <tbody>
            <tr><th style="width:130px">数据库</th><td class="mono">${esc(st.db_path)}</td></tr>
            <tr><th>资料卷宗</th><td class="mono">${esc(st.doc_dir)}　<span class="dim">（${st.doc_files.length} 份）</span></td></tr>
            <tr><th>备份目录</th><td class="mono">${esc(st.backup_dir)}</td></tr>
            <tr><th>恢复演练</th><td class="mono">${esc(st.drill_dir)}</td></tr>
            <tr><th>队员访问</th><td class="mono">${lan.length
              ? lan.map(u => `<code>${esc(u)}</code>`).join(' ')
              : '<span class="unknown">未检测到局域网地址，请确认已连 Wi-Fi</span>'}</td></tr>
          </tbody>
        </table>
      </div>
    </div>

    <div class="grid grid-2">
      <div class="card">
        <div class="card-head"><h2>立即备份</h2><span class="hint">U06 第①步</span></div>
        <div class="card-body">
          <div class="note" style="margin-bottom:12px">
            在 <code>data/backups/BAK-日期-时间/</code> 下生成一个目录，内含
            <code>workbench.db</code>、<code>资料/</code>、<code>manifest.json</code>。<br>
            <b>数据库和资料一起走</b>——只备库不算完成「数据库与资料备份」。
          </div>
          <div class="field" style="margin-bottom:10px">
            <label>备注（写清为什么备份，验收时有用）</label>
            <input id="bk-note" placeholder="例：九区打通后冻结前备份" />
          </div>
          <button class="btn btn-primary" onclick="doBackup()">立即备份</button>
        </div>
      </div>

      <div class="card">
        <div class="card-head"><h2>恢复核对</h2><span class="hint">在当前库上跑六项基准</span></div>
        <div class="card-body">
          <div class="note" style="margin-bottom:12px">
            六项行数基准 + M03 / K02 两项抽查。核对不通过的，验收表里不得写「通过」。
          </div>
          <button class="btn" onclick="doVerify()">执行恢复核对</button>
          <div id="verify-out" style="margin-top:12px"></div>
        </div>
      </div>
    </div>

    <div class="card">
      <div class="card-head"><h2>备份列表与隔离恢复演练</h2><span class="hint">U06 第②③④步</span></div>
      <div class="card-body flush">
        ${backups.length ? `<table>
          <thead><tr><th>备份 ID</th><th>时间</th><th>数据库</th><th>资料</th><th>备注</th><th>操作</th></tr></thead>
          <tbody>${backups.map(b => `<tr>
            <td class="mono">${esc(b.backup_id)}</td>
            <td class="dim">${esc(stripTime(b.created_at || ''))}</td>
            <td class="num">${b.db_bytes ? (b.db_bytes / 1024).toFixed(0) + ' KB' : '—'}</td>
            <td class="num">${b.doc_count ?? '—'} 份</td>
            <td class="dim">${esc(b.note || '')}</td>
            <td><button class="btn btn-sm" onclick="doDrill('${esc(b.backup_id)}')">恢复演练</button></td>
          </tr>`).join('')}</tbody></table>
          <div class="note" style="padding:10px 14px">
            演练会把备份<b>复制</b>到 <code>data/restore_drill/&lt;备份ID&gt;/</code> 并逐表对账，
            <b>不动正在使用的库</b>。「隔离」二字指的就是这个独立目录。
          </div>`
          : '<div class="empty">还没有备份。先点「立即备份」。</div>'}
      </div>
      <div id="drill-out"></div>
    </div>

    <div class="card">
      <div class="card-head"><h2>清理演示数据</h2><span class="hint">U11 · 需二次确认</span></div>
      <div class="card-body">
        <div class="note" style="margin-bottom:12px">
          只删 <code>is_demo=1</code> 的样例记录，<b>保留你后来新建的验收记录</b>。
          被验收记录引用的样例项目会自动留下，避免产生孤儿数据。<br>
          清理后重启不会再灌样例。清理前请先备份——<b>清理会连队务知识一起删，知识库用例要在这个动作之前测完</b>。
        </div>
        <div class="field" style="margin-bottom:10px">
          <label>确认口令：输入 <code>CLEAN-DEMO</code></label>
          <input id="clean-confirm" placeholder="CLEAN-DEMO" />
        </div>
        <button class="btn btn-danger" onclick="doClean()">清理演示数据</button>
        <div id="clean-out" style="margin-top:12px"></div>
      </div>
    </div>

    <div class="card">
      <div class="card-head"><h2>系统元数据</h2><span class="hint">app_meta · 只有傅钰可改</span></div>
      <div class="card-body flush">
        <table>
          <thead><tr><th>键</th><th>值</th><th>说明</th></tr></thead>
          <tbody>${meta.map(m => `<tr>
            <td class="mono">${esc(m.key)}</td>
            <td class="mono">${m.value === '' ? '<span class="dim">（空）</span>' : esc(m.value)}</td>
            <td class="dim">${({
              schema_version: '契约版本',
              init_done: '样例数据是否已初始化（一次性开关，之后永不再灌）',
              sample_seeded: '样例是否由 seed 灌入',
              sample_cleared: '样例数据是否已清理',
              sample_cleared_at: '清理样例的时间',
              sample_cleared_by: '执行清理的人',
              seeded_at: '首次建库时间',
              active_namespace: '数据空间标识',
              last_backup_at: '最近一次备份时间',
              system_date_override: '模拟日期（界面须明确标注「模拟日期」）'
            })[m.key] || ''}</td>
          </tr>`).join('')}</tbody>
        </table>
      </div>
    </div>

    <div class="phase">
      <strong>U06 的四步证据链</strong>
      ① 点「立即备份」，截下 manifest 与目录路径　② 改两条数据制造差异
      ③ 点该备份行的「恢复演练」，截下演练目录与逐表对账
      ④ 结果全绿才写「通过」；主库全程不被覆盖。
    </div>`;
}

async function doBackup() {
  try {
    const note = (document.getElementById('bk-note') || {}).value || '';
    toast('正在备份…');
    const m = await API.post('/backup', { operator: '傅钰', note, version: 'v0.9' });
    toast('已备份 ' + m.backup_id);
    renderSettings(document.getElementById('view'));
  } catch (e) { toast('备份失败：' + e.message, true); }
}

async function doDrill(backupId) {
  const out = document.getElementById('drill-out');
  out.innerHTML = '<div class="loading">正在复制并核对…</div>';
  try {
    const d = await API.post('/drill', { backup_id: backupId, operator: '傅钰' });
    const bad = d.row_checks.filter(r => !r.通过).length + d.verify.filter(r => !r.通过).length;
    out.innerHTML = `
      <div class="card-body flush">
        <div class="note" style="margin:0 0 8px">
          演练目录：<code>${esc(d.drill_dir)}</code><br>
          主库未被改动：<code>${esc(d.main_db_untouched)}</code>　
          资料：${d.doc_count} 份（备份记录 ${d.doc_expect ?? '—'}）
        </div>
        <table>
          <thead><tr><th>表</th><th>副本行数</th><th>备份记录</th><th>判定</th></tr></thead>
          <tbody>${d.row_checks.map(r => `<tr>
            <td class="mono">${esc(r.表)}</td>
            <td class="num">${r.副本行数}</td>
            <td class="dim num">${r.备份记录}</td>
            <td>${r.通过 ? '<span class="tag tag-已完成">一致</span>' : '<span class="tag tag-待检">不一致</span>'}</td>
          </tr>`).join('')}</tbody>
        </table>
        <table style="margin-top:10px">
          <thead><tr><th>核对项</th><th>实际</th><th>基准</th><th>判定</th></tr></thead>
          <tbody>${d.verify.map(r => `<tr>
            <td>${esc(r.项)}</td>
            <td class="num">${esc(r.实际)}</td>
            <td class="dim">${esc(r.基准)}</td>
            <td>${r.通过 ? '<span class="tag tag-已完成">通过</span>' : '<span class="tag tag-待检">不符</span>'}</td>
          </tr>`).join('')}</tbody>
        </table>
        <div class="note" style="margin-top:8px">
          ${bad === 0 ? '演练全部一致，可写入 U06 证据。' : `有 ${bad} 项不一致，不得写「通过」。`}
        </div>
      </div>`;
    toast(bad === 0 ? '隔离演练通过' : '存在不一致', bad !== 0);
  } catch (e) {
    out.innerHTML = `<div class="phase"><strong>演练失败</strong>${esc(e.message)}</div>`;
    toast('演练失败', true);
  }
}

async function doClean() {
  const out = document.getElementById('clean-out');
  const confirm = (document.getElementById('clean-confirm') || {}).value || '';
  try {
    const r = await API.post('/clean_demo', { confirm, operator: '傅钰' });
    out.innerHTML = `
      <table>
        <thead><tr><th>表</th><th>删除样例</th><th>保留</th></tr></thead>
        <tbody>${Object.keys(r.deleted).map(t => `<tr>
          <td class="mono">${esc(t)}</td>
          <td class="num">${r.deleted[t]}</td>
          <td class="num">${r.kept[t]}</td>
        </tr>`).join('')}</tbody>
      </table>
      <div class="note" style="margin-top:8px">
        ${r.protected_projects && r.protected_projects.length
          ? `受保护的项目（被你的验收记录引用）：${r.protected_projects.join('、')}`
          : '没有被引用的样例项目需要保护。'}
      </div>`;
    toast('清理完成');
  } catch (e) {
    out.innerHTML = `<div class="note">${esc(e.message)}</div>`;
    toast('清理失败', true);
  }
}

async function doVerify() {
  const out = document.getElementById('verify-out');
  try {
    const rows = await API.get('/verify');
    const allOk = rows.every(r => r.通过);
    out.innerHTML = `
      <table>
        <thead><tr><th>核对项</th><th>实际</th><th>基准</th><th>判定</th></tr></thead>
        <tbody>${rows.map(r => `<tr>
          <td>${esc(r.项)}</td>
          <td class="num">${esc(r.实际)}</td>
          <td class="dim">${esc(r.基准)}</td>
          <td>${r.通过 ? '<span class="tag tag-已完成">通过</span>' : '<span class="tag tag-待检">不符</span>'}</td>
        </tr>`).join('')}</tbody>
      </table>
      <div class="note" style="margin-top:8px">
        ${allOk ? '全部通过，可写入验收证据。' : '存在不符项，不得写「通过」。'}
      </div>`;
    toast(allOk ? '核对全部通过' : '存在不符项', !allOk);
  } catch (e) { out.textContent = '核对失败：' + e.message; toast('核对失败', true); }
}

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
  window.addEventListener('hashchange', route);
  route();
}

boot();
