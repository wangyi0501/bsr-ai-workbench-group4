/* 黑桃组 · 工作台前端 · 视图 logs.js
   函数：renderLogs（view）→ 渲染到 #view
   本文件由对应模块负责人维护，改动只在本文件内，不要动 core.js / router.js
   ---------------------------------------------------------------- */
import { API, esc, nz, tag, toast, stripTime } from '../core.js';

/* ---------- 6. 工作日志 ---------- */
export async function renderLogs(view) {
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
