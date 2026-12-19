/* 黑桃组 · 工作台前端 · 视图 tasks.js
   函数：renderTasks（view）→ 渲染到 #view
   本文件由对应模块负责人维护，改动只在本文件内，不要动 core.js / router.js
   ---------------------------------------------------------------- */
import { API, esc, nz, tag, toast, stripTime } from '../core.js';

/* ---------- 2. 任务中心 ---------- */
export async function renderTasks(view) {
  const [rows, projs] = await Promise.all([
    API.get('/list', { table: 'tasks' }),
    API.get('/list', { table: 'projects' })
  ]);
  const pm = Object.fromEntries(projs.map(p => [p.project_id, p.name]));
  /* FR-401：归档项目的任务行降透明度并加标识，提醒「此处只读」 */
  const archived = new Set(projs.filter(p => String(p.archived_at || '') !== '').map(p => p.project_id));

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
          <tbody>${rows.map(r => `<tr${archived.has(r.project_id) ? ' class="dim-row"' : ''}>
            <td class="mono">${esc(r.task_id)}</td>
            <td>${esc(r.title)}</td>
            <td class="dim">${esc(pm[r.project_id] || r.project_id || '')}${archived.has(r.project_id) ? '　<span class="tag tag-已归档">已归档</span>' : ''}</td>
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
