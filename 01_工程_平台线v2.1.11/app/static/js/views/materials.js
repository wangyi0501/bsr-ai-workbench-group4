/* 黑桃组 · 工作台前端 · 视图 materials.js
   函数：renderMaterials（view）→ 渲染到 #view
   本文件由对应模块负责人维护，改动只在本文件内，不要动 core.js / router.js
   ---------------------------------------------------------------- */
import { API, esc, nz, tag, toast, stripTime } from '../core.js';

/* ---------- 5. 物资台账 ---------- */
export async function renderMaterials(view) {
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
