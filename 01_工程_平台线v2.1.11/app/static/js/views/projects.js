/* 黑桃组 · 工作台前端 · 视图 projects.js
   函数：renderProjects（view）→ 渲染到 #view
   本文件由对应模块负责人维护，改动只在本文件内，不要动 core.js / router.js
   ---------------------------------------------------------------- */
import { API, esc, nz, tag, toast, stripTime } from '../core.js';

/* 本地时间 → 后端同款格式（2026-11-02T13:50:00+08:00） */
function localIso() {
  const d = new Date(), p = n => String(n).padStart(2, '0');
  const off = -d.getTimezoneOffset(), s = off >= 0 ? '+' : '-';
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}` +
         `T${p(d.getHours())}:${p(d.getMinutes())}:${p(d.getSeconds())}+${p(Math.abs(off) / 60 | 0)}:${p(Math.abs(off) % 60)}`;
}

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
    const archived = String(p.archived_at || '') !== '';      // FR-401：归档即逻辑停用
    return `
    <div class="card${archived ? ' archived' : ''}">
      <div class="card-head">
        <h2>${esc(p.project_id)} · ${esc(p.name)}${archived ? '　<span class="tag tag-已归档">已归档 · 只读</span>' : ''}</h2>
        <span class="hint">
          ${ts.length} 个任务 · 已完成 ${done}
          <button class="btn btn-sm ${archived ? 'btn-primary' : ''} arc-btn"
                  data-pid="${esc(p.project_id)}" data-archived="${archived ? 1 : 0}">
            ${archived ? '恢复项目' : '归档'}
          </button>
        </span>
      </div>
      <div class="card-body">
        <div class="note" style="margin-bottom:12px">
          目标：${nz(p.goal)}　｜　${nz(p.start_date)} → ${nz(p.due_date)}　｜　${tag(p.status)}
          ${archived ? `　｜　<span class="dim">归档于 ${esc(stripTime(p.archived_at))}，其下任务 / 日志 / 资料 / 知识只读，写入会被拒绝</span>` : ''}
        </div>
        ${ts.length ? `<table>
          <thead><tr><th>任务ID</th><th>标题</th><th>负责人</th><th>截止</th><th>状态</th></tr></thead>
          <tbody>${ts.map(t => `<tr${archived ? ' class="dim-row"' : ''}>
            <td class="mono">${esc(t.task_id)}</td><td>${esc(t.title)}</td>
            <td>${nz(t.owner)}</td><td class="num">${nz(t.due_date)}</td><td>${tag(t.status)}</td>
          </tr>`).join('')}</tbody></table>` : `<div class="empty">该项目暂无任务</div>`}
      </div>
    </div>`;
  }).join('');

  /* 归档 / 恢复：走同一条 upsert 通道，只动 archived_at 一个字段
     —— 服务端守卫允许 projects 只写 archived_at，其余字段归档后拒写 */
  view.querySelectorAll('.arc-btn').forEach(btn => {
    btn.onclick = async () => {
      const pid = btn.dataset.pid;
      const toArchive = btn.dataset.archived !== '1';
      const verb = toArchive ? '归档' : '恢复';
      if (!confirm(`确定要${verb}项目 ${pid} 吗？` +
          (toArchive ? '\n归档后该项目下任务/日志/资料/知识只读，可随时恢复。'
                     : '\n恢复后项目及其数据恢复正常读写。'))) return;
      btn.disabled = true;
      try {
        await API.post('/upsert', {
          table: 'projects',
          row: { project_id: pid, archived_at: toArchive ? localIso() : '' },
          changed_by: '界面操作'
        });
        toast(`项目 ${pid} 已${verb}`);
        renderProjects(view);                                   // 原地重渲染
      } catch (e) {
        toast(e.message, true);
        btn.disabled = false;
      }
    };
  });
}
