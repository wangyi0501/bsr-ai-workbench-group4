/* 黑桃组 · 工作台前端 · 视图 projects.js
   函数：renderProjects（view）→ 渲染到 #view
   本文件由对应模块负责人维护，改动只在本文件内，不要动 core.js / router.js
   ---------------------------------------------------------------- */
import { API, esc, nz, tag, toast, stripTime } from '../core.js';

/* ---------- 3. 项目管理 ---------- */
export async function renderProjects(view) {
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
