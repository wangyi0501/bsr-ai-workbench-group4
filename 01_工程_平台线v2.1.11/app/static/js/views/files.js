/* 黑桃组 · 工作台前端 · 视图 files.js
   函数：renderFiles（view）→ 渲染到 #view        v2.0 新增（FR-402/404）
   功能逻辑：傅钰（A）；视觉重构归王爱红（C）——只要求保住
   export 签名与 core.js 导入两条约定，HTML/样式可整体重写。
   ---------------------------------------------------------------- */
import { API, esc, nz, tag, toast, stripTime } from '../core.js';

const kb = b => !b && b !== 0 ? '' : b < 1024 ? b + ' B'
  : b < 1048576 ? (b / 1024).toFixed(1) + ' KB' : (b / 1048576).toFixed(1) + ' MB';

const fileIcon = ext => ({
  pdf: '📕', doc: '📄', docx: '📄', xls: '📊', xlsx: '📊',
  ppt: '📽', pptx: '📽', png: '🖼', jpg: '🖼', jpeg: '🖼',
  gif: '🖼', webp: '🖼', zip: '🗜', rar: '🗜', '7z': '🗜'
}[ext] || '📎');

export async function renderFiles(view) {
  const [d, projs] = await Promise.all([
    API.get('/files'),
    API.get('/list', { table: 'projects' })
  ]);
  const { active, trash, quota } = d;
  const pm = Object.fromEntries(projs.map(p => [p.project_id, p.name]));
  const pct = quota.max_total ? Math.min(100, Math.round(quota.used_bytes / quota.max_total * 100)) : 0;

  view.innerHTML = `
    <div class="card">
      <div class="card-head">
        <h2>上传文件</h2>
        <span class="hint">白名单 ${quota.allowed_exts.length} 类扩展名 · 单文件 ≤ ${kb(quota.max_file)} · 全库 ≤ ${kb(quota.max_total)}</span>
      </div>
      <div class="card-body">
        <div class="field" style="margin-bottom:10px">
          <label>选择文件（可多选）</label>
          <input id="f-up" type="file" multiple
                 accept=".${quota.allowed_exts.join(',.')}">
        </div>
        <div class="grid grid-2" style="margin-bottom:10px">
          <div class="field">
            <label>归属项目（可选）</label>
            <select id="f-proj">
              <option value="">不归属（通用）</option>
              ${projs.map(p => `<option value="${esc(p.project_id)}">${esc(p.project_id)} · ${esc(p.name)}</option>`).join('')}
            </select>
          </div>
          <div class="field">
            <label>备注（写清这是什么，验收时有用）</label>
            <input id="f-note" placeholder="例：P02 盘点现场照片">
          </div>
        </div>
        <button class="btn btn-primary" id="f-go">上传</button>
        <div class="note" style="margin-top:10px">
          全库已用 <b>${kb(quota.used_bytes)}</b> / ${kb(quota.max_total)}（${pct}%）
          ${pct >= 80 ? '　<span class="unknown">⚠ 配额即将用尽，请清理回收站</span>' : ''}
        </div>
      </div>
    </div>

    <div class="card">
      <div class="card-head"><h2>文件列表</h2><span class="hint">${active.length} 个在用文件</span></div>
      <div class="card-body flush">
        ${active.length ? `<table>
          <thead><tr><th style="width:40px"></th><th>文件名</th><th>归属项目</th><th>大小</th>
            <th>上传人</th><th>上传时间</th><th style="width:110px">操作</th></tr></thead>
          <tbody>${active.map(f => `<tr>
            <td>${fileIcon(f.ext)}</td>
            <td>${esc(f.name)}${f.note ? `<div class="dim" style="font-size:12px">${esc(f.note)}</div>` : ''}</td>
            <td class="dim">${f.project_id ? esc(pm[f.project_id] || f.project_id) : '—'}</td>
            <td class="num">${kb(f.size)}</td>
            <td>${nz(f.uploaded_by)}</td>
            <td class="mono dim">${esc(stripTime(f.uploaded_at))}</td>
            <td>
              <a class="btn btn-sm" href="/api/files/${esc(f.file_id)}/download">下载</a>
              <button class="btn btn-sm btn-danger" onclick="doFileDel('${esc(f.file_id)}')">删除</button>
            </td>
          </tr>`).join('')}</tbody></table>`
        : '<div class="empty">还没有文件，先在上方上传。</div>'}
      </div>
    </div>

    <div class="card">
      <div class="card-head"><h2>回收站</h2><span class="hint">FR-404 · 删除先进这里，可恢复</span></div>
      <div class="card-body flush">
        ${trash.length ? `<table>
          <thead><tr><th style="width:40px"></th><th>文件名</th><th>大小</th><th>删除人</th>
            <th>删除时间</th><th style="width:150px">操作</th></tr></thead>
          <tbody>${trash.map(f => `<tr class="dim-row">
            <td>${fileIcon(f.ext)}</td>
            <td>${esc(f.name)}</td>
            <td class="num">${kb(f.size)}</td>
            <td>${nz(f.deleted_by)}</td>
            <td class="mono dim">${esc(stripTime(f.deleted_at))}</td>
            <td>
              <button class="btn btn-sm btn-primary" onclick="doFileRestore('${esc(f.file_id)}')">恢复</button>
              <button class="btn btn-sm btn-danger" onclick="doFilePurge('${esc(f.file_id)}','${esc(f.name)}')">彻底删除</button>
            </td>
          </tr>`).join('')}</tbody></table>
        <div class="note" style="padding:10px 14px">
          彻底删除会同时删掉盘上字节与元数据，<b>不可恢复</b>；普通删除只是标记，数据完好。
        </div>`
        : '<div class="empty">回收站是空的。</div>'}
      </div>
    </div>`;

  /* ---------- 上传：base64 走 JSON，多文件逐个传 ---------- */
  document.getElementById('f-go').onclick = async () => {
    const inputs = document.getElementById('f-up').files;
    if (!inputs.length) return toast('先选择文件', true);
    const proj = document.getElementById('f-proj').value;
    const note = document.getElementById('f-note').value || '';
    const go = document.getElementById('f-go');
    go.disabled = true;
    let okN = 0;
    for (const file of inputs) {
      try {
        const b64 = await new Promise((res, rej) => {
          const r = new FileReader();
          r.onload = () => res(String(r.result).split(',')[1] || '');
          r.onerror = () => rej(new Error('读取失败'));
          r.readAsDataURL(file);
        });
        await API.post('/files/upload', { name: file.name, data_b64: b64,
                                          project_id: proj, note });
        okN++;
      } catch (e) {
        toast(`「${file.name}」上传失败：${e.message}`, true);
      }
    }
    go.disabled = false;
    if (okN) toast(`已上传 ${okN}/${inputs.length} 个文件`);
    if (okN) renderFiles(view);
  };
}

/* ---------- 回收站三动作（inline onclick → window） ---------- */
async function doFileDel(fid) {
  if (!confirm(`删除文件 ${fid}？会进回收站，可随时恢复。`)) return;
  try { await API.post('/files/delete', { file_id: fid }); toast('已进回收站'); renderFiles(document.getElementById('view')); }
  catch (e) { toast(e.message, true); }
}
async function doFileRestore(fid) {
  try { await API.post('/files/restore', { file_id: fid }); toast('已恢复'); renderFiles(document.getElementById('view')); }
  catch (e) { toast(e.message, true); }
}
async function doFilePurge(fid, name) {
  if (!confirm(`⚠ 彻底删除「${name}」？盘上文件与记录都会消失，不可恢复！`)) return;
  try { await API.post('/files/purge', { file_id: fid }); toast('已彻底删除'); renderFiles(document.getElementById('view')); }
  catch (e) { toast(e.message, true); }
}
Object.assign(window, { doFileDel, doFileRestore, doFilePurge });
