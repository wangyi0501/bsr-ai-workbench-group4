/* 黑桃组 · 工作台前端 · 视图 dashboard.js
   函数：renderDashboard（view）→ 渲染到 #view
   本文件由对应模块负责人维护，改动只在本文件内，不要动 core.js / router.js
   ---------------------------------------------------------------- */
import { API, esc, nz, tag, toast, stripTime } from '../core.js';

/* ---------- 1. 工作总览 ---------- */
export async function renderDashboard(view) {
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
