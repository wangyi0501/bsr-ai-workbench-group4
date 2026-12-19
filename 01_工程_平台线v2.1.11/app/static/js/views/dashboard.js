/* 黑桃组 · 工作台前端 · 视图 dashboard.js
   函数：renderDashboard（view）→ 渲染到 #view
   本文件由对应模块负责人维护，改动只在本文件内，不要动 core.js / router.js
   ---------------------------------------------------------------- */
import { API, esc, nz, tag, toast, stripTime } from '../core.js';

/* ---------- 1. 工作总览 ---------- */
export async function renderDashboard(view) {
  const [d, taskList, projectList, msgs] = await Promise.all([
    API.get('/overview'),
    API.get('/list', { table: 'tasks' }),
    API.get('/list', { table: 'projects' }),
    // C 岗 MSG009 补：总览顶部「团队消息」卡（消息通道 v2.1.6 上线后一直没有展示位）
    API.get('/team/messages', { limit: 5 }).catch(() => [])
  ]);
  const msgList = Array.isArray(msgs) ? msgs : (msgs && msgs.data) || [];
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

  // DEF-E05：工作进展面板（旧平台有此栏目，v2 重建时遗漏）——按项目统计任务完成度
  const tasksOf = pid => taskList.filter(t => (t.project_id || '') === pid);
  const prog = (ts, total) => {
    const done = ts.filter(t => t.status === '已完成').length;
    const doing = ts.filter(t => t.status === '进行中').length;
    const pct = total ? Math.round(done / total * 100) : 0;
    return { done, doing, pct };
  };
  const progressCard = p => {
    const ts = tasksOf(p.project_id);
    const { done, doing, pct } = prog(ts, ts.length);
    const archived = p.archived_at ? ' <span class="tag tag-已归档">已归档</span>' : '';
    return `<div class="card-body" style="border-top:1px solid var(--line)">
      <div style="display:flex;justify-content:space-between;align-items:baseline;margin-bottom:8px">
        <strong style="font-size:13.5px">${esc(p.project_id)} · ${esc(p.name)}${archived}</strong>
        <span style="font-size:12px;color:var(--text-3)">完成率 ${pct}%</span>
      </div>
      <div style="height:8px;background:#eef0f3;border-radius:4px;overflow:hidden;margin-bottom:7px">
        <span style="display:block;height:100%;width:${pct}%;background:var(--ok)"></span></div>
      <div style="font-size:12.5px;color:var(--text-2)">
        任务 ${ts.length} 条 ｜ 已完成 ${done} ｜ 进行中 ${doing} ｜ 待启动 ${ts.length - done - doing}
      </div>
    </div>`;
  };
  const unassigned = taskList.filter(t => !t.project_id || !projectList.some(p => p.project_id === t.project_id));
  const unassignedHtml = unassigned.length ? `
    <div class="card-body" style="border-top:1px solid var(--line)">
      <div style="display:flex;justify-content:space-between;align-items:baseline;margin-bottom:8px">
        <strong style="font-size:13.5px">未挂项目</strong>
        <span style="font-size:12px;color:var(--text-3)">完成率 —</span>
      </div>
      <div style="font-size:12.5px;color:var(--text-2)">任务 ${unassigned.length} 条，请到「任务中心」补 project_id</div>
    </div>` : '';

  // C 岗补丁 r3：团队消息卡（最新 5 条，新→旧，按 kind 配色）
  const kindColor = k => ({ '公告': 'var(--brand)', '交接': 'var(--ok)',
                            '通报': '#d08a1a', '讨论': '#4a7ab5' }[k] || 'var(--text-3)');
  const msgCard = msgList.length ? `
    <div class="card">
      <div class="card-head"><h2>团队消息</h2>
        <span class="hint">最新 ${msgList.length} 条 · 全组同源</span></div>
      <div class="card-body" style="padding-top:6px">
        ${msgList.map(m => `
          <div style="display:flex;gap:9px;padding:8px 0;border-top:1px solid var(--line)">
            <span style="flex:none;font-size:11.5px;line-height:18px;padding:0 7px;border-radius:9px;
                  color:#fff;background:${kindColor(m.kind)}">${esc(m.kind || '消息')}</span>
            <div style="min-width:0">
              <div style="font-size:12.5px;color:var(--text-2);margin-bottom:3px">
                ${esc(m.from_name || '—')} · ${esc(m.created_at ? stripTime(m.created_at) : '时间未记录')}</div>
              <div style="font-size:13px;line-height:1.55;white-space:pre-wrap">${esc((m.text || '').slice(0, 160))}${(m.text || '').length > 160 ? '…' : ''}</div>
            </div>
          </div>`).join('')}
      </div>
    </div>` : '';

  view.innerHTML = `
    ${msgCard}

    <div class="grid grid-4" style="margin-bottom:18px">
      ${[
        ['项目', d.projects, `${projectList.filter(p => !p.archived_at).length} 个在办`],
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
      <div class="card-head"><h2>工作进展</h2><span class="hint">按项目 · 实时同源</span></div>
      ${projectList.map(progressCard).join('') || '<div class="card-body"><div class="empty">暂无项目</div></div>'}
      ${unassignedHtml}
    </div>

    <div class="card">
      <div class="card-head"><h2>数据一致性</h2><span class="hint">六项核对基准</span></div>
      <div class="card-body">
        <div class="note">
          项目 ${d.projects} ｜ 任务 ${d.tasks} ｜ 日志 ${d.logs} ｜ 资料 ${d.resources} ｜
          知识版本 ${d.kb_versions} ｜ 物资 ${d.materials}<br>
          这三处数字来自同一张表，改动任务后总览与项目详情会同时变化。
          <a href="#/settings" style="color:var(--brand)">去设置页做恢复核对 →</a>
        </div>
      </div>
    </div>`;
}
