/* 黑桃组 · 工作台前端 · 视图 importer.js
   函数：renderImporter（view）→ 渲染到 #view
   本文件由对应模块负责人维护，改动只在本文件内，不要动 core.js / router.js
   ---------------------------------------------------------------- */
import { API, esc, nz, tag, toast, stripTime } from '../core.js';

/* ---------- 8. 数据导入（骨架，王丹接入） ---------- */
export async function renderImporter(view) {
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
