/* 黑桃组 · 工作台前端 · 视图 kb.js
   函数：renderKB（view）→ 渲染到 #view
   本文件由对应模块负责人维护，改动只在本文件内，不要动 core.js / router.js
   ----------------------------------------------------------------
   v1.1（傅钰 20:45）：补上知识检索。
     · 原版本此处写「检索由李海峰（B）接入」，产品轨没有检索 —— 验收 KB-T01~T06
       共 7 张截图全压在检索上，产品里是空的等于验收无法复现。
     · 现按 8765 已验收的口径实现，HTTP 走 /api/knowledge/search：
         history=0 默认只回「当前有效」（10 条口径）
         history=1 命中后展开同 ID 全部版本（11 条口径，KB-T06 期望 2 条）
       命中返回片段与命中位置，不吐整篇正文。
   ---------------------------------------------------------------- */
import { API, esc, nz, tag } from '../core.js';

/* ---------- 4. 知识库 ---------- */
export async function renderKB(view) {
  const rows = await API.get('/list', { table: 'knowledge' });
  const team = rows.filter(r => r.doc_type === '队务知识');
  const pro = rows.filter(r => r.doc_type === '专业资料');
  const groups = {};
  team.forEach(r => (groups[r.knowledge_id] = groups[r.knowledge_id] || []).push(r));

  view.innerHTML = `
    <div class="card">
      <div class="card-head">
        <h2>检索</h2>
        <span class="hint">命中标题或正文，返回片段；「包含历史版本」会展开同一知识 ID 的全部版本</span>
      </div>
      <div class="card-body">
        <div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap">
          <input id="kbQ" type="text" placeholder="试试：先登记" style="flex:1;min-width:220px;padding:8px 10px">
          <label style="display:flex;gap:6px;align-items:center;white-space:nowrap">
            <input id="kbHist" type="checkbox"> 包含历史版本
          </label>
          <button id="kbGo" class="btn primary">检索</button>
        </div>
        <div id="kbMeta" class="hint" style="margin-top:10px"></div>
        <div id="kbRes"></div>
      </div>
    </div>

    <div class="card">
      <div class="card-head">
        <h2>队务知识</h2>
        <span class="hint">${team.length} 个版本 / ${Object.keys(groups).length} 个逻辑 ID</span>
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
      <code>(knowledge_id, version)</code> 复合键。检索「先登记」默认只命中 v2 正文并返回片段
      （KB-T02）；勾「包含历史版本」应命中 2 条，v2 + v1 并列（KB-T06）。
    </div>`;

  const q = view.querySelector('#kbQ');
  const hist = view.querySelector('#kbHist');
  const meta = view.querySelector('#kbMeta');
  const res = view.querySelector('#kbRes');
  const btn = view.querySelector('#kbGo');

  async function run() {
    const kw = (q.value || '').trim();
    if (!kw) {
      meta.textContent = '请输入关键词';
      res.innerHTML = '';
      return;
    }
    meta.textContent = '检索中…';
    res.innerHTML = '';
    let d;
    try {
      d = await API.get('/knowledge/search', { q: kw, history: hist.checked ? 1 : 0 });
    } catch (e) {
      meta.textContent = '检索失败：' + (e && e.message ? e.message : e);
      return;
    }
    const list = Array.isArray(d) ? d : (d && d.data) || [];
    const nMatched = list.filter(x => x.matched).length;
    meta.textContent = `「${kw}」命中 ${nMatched} 条`
      + (hist.checked ? `，含历史版本共 ${list.length} 行` : '');

    if (!list.length) {
      res.innerHTML = `<div class="note" style="margin-top:10px">没有命中。换一个词试试，或勾选「包含历史版本」。</div>`;
      return;
    }
    res.innerHTML = `
      <table style="margin-top:10px">
        <thead><tr><th>知识ID@版本</th><th>标题</th><th>命中位置</th><th>片段</th></tr></thead>
        <tbody>${list.map(x => `<tr${x.matched ? '' : ' style="opacity:.62"'}>
          <td class="mono">${esc(x.knowledge_id)}@${esc(x.version)}</td>
          <td>${esc(x.title)}${x.matched ? '' : ' <span class="dim">（同 ID 其他版本）</span>'}</td>
          <td class="dim">${esc(x.hit_in || '')}</td>
          <td class="dim">${esc(x.snippet || '')}</td>
        </tr>`).join('')}</tbody>
      </table>`;
  }

  btn.addEventListener('click', run);
  q.addEventListener('keydown', e => { if (e.key === 'Enter') run(); });
  hist.addEventListener('change', () => { if ((q.value || '').trim()) run(); });
  q.focus();
}
