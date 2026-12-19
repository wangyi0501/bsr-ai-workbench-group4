/* 黑桃组 · 工作台前端 · 视图 settings.js
   函数：renderSettings（view）→ 渲染到 #view
   本文件由对应模块负责人维护，改动只在本文件内，不要动 core.js / router.js
   ---------------------------------------------------------------- */
import { API, esc, nz, tag, toast, stripTime } from '../core.js';

/* ---------- 9. 设置与备份（傅钰自做，直接可用） ---------- */
export async function renderSettings(view) {
  const [meta, st, backups, ping, mods] = await Promise.all([
    API.get('/list', { table: 'app_meta' }),
    API.get('/settings'),
    API.get('/backups'),
    API.get('/ping').catch(() => ({ lan: [], port: '' })),
    API.get('/modules').catch(() => [])
  ]);
  const lan = (ping.lan || []).filter(Boolean);

  view.innerHTML = `
    <div class="card">
      <div class="card-head"><h2>模块管理</h2><span class="hint">FR-301/302 · 启停只藏入口，数据完好</span></div>
      <div class="card-body flush">
        ${mods.length ? `<table>
          <thead><tr><th style="width:60px">序号</th><th>模块</th><th>标识</th><th style="width:90px">状态</th><th style="width:120px">操作</th></tr></thead>
          <tbody>${mods.map(m => `<tr>
            <td class="num dim">${String(m.nav_no).padStart(2, '0')}</td>
            <td>${esc(m.name)}</td>
            <td class="mono dim">${esc(m.module_key)}</td>
            <td>${m.enabled == 1 ? '<span class="tag tag-已完成">启用</span>' : '<span class="tag tag-待确认">停用</span>'}</td>
            <td><button class="btn btn-sm ${m.enabled == 1 ? 'btn-danger' : 'btn-primary'}"
                        onclick="doToggleModule('${esc(m.module_key)}', ${m.enabled == 1})">
                  ${m.enabled == 1 ? '停用' : '启用'}</button></td>
          </tr>`).join('')}</tbody></table>
        <div class="note" style="padding:10px 14px">
          停用后侧栏不再显示该模块，直接输地址也会被拦在提示页；数据一行不删，重新启用即恢复。
          启停动作走统一写入通道，审计留痕可查。
        </div>` : '<div class="empty">模块注册表为空：请先运行 python scripts/migrate_v2.0.py</div>'}
      </div>
    </div>

    <div class="card">
      <div class="card-head"><h2>运行位置</h2><span class="hint">换电脑 / 交给评委时要能指到这里</span></div>
      <div class="card-body flush">
        <table>
          <tbody>
            <tr><th style="width:130px">数据库</th><td class="mono">${esc(st.db_path)}</td></tr>
            <tr><th>资料卷宗</th><td class="mono">${esc(st.doc_dir)}　<span class="dim">（${st.doc_files.length} 份）</span></td></tr>
            <tr><th>备份目录</th><td class="mono">${esc(st.backup_dir)}</td></tr>
            <tr><th>恢复演练</th><td class="mono">${esc(st.drill_dir)}</td></tr>
            <tr><th>队员访问</th><td class="mono">${lan.length
              ? lan.map(u => `<code>${esc(u)}</code>`).join(' ')
              : '<span class="unknown">未检测到局域网地址，请确认已连 Wi-Fi</span>'}</td></tr>
          </tbody>
        </table>
      </div>
    </div>

    <div class="grid grid-2">
      <div class="card">
        <div class="card-head"><h2>立即备份</h2><span class="hint">U06 第①步</span></div>
        <div class="card-body">
          <div class="note" style="margin-bottom:12px">
            在 <code>data/backups/BAK-日期-时间/</code> 下生成一个目录，内含
            <code>workbench.db</code>、<code>资料/</code>、<code>manifest.json</code>。<br>
            <b>数据库和资料一起走</b>——只备库不算完成「数据库与资料备份」。
          </div>
          <div class="field" style="margin-bottom:10px">
            <label>备注（写清为什么备份，验收时有用）</label>
            <input id="bk-note" placeholder="例：九区打通后冻结前备份" />
          </div>
          <button class="btn btn-primary" onclick="doBackup()">立即备份</button>
        </div>
      </div>

      <div class="card">
        <div class="card-head"><h2>恢复核对</h2><span class="hint">在当前库上跑六项基准</span></div>
        <div class="card-body">
          <div class="note" style="margin-bottom:12px">
            六项行数基准 + M03 / K02 两项抽查。核对不通过的，验收表里不得写「通过」。
          </div>
          <button class="btn" onclick="doVerify()">执行恢复核对</button>
          <div id="verify-out" style="margin-top:12px"></div>
        </div>
      </div>
    </div>

    <div class="card">
      <div class="card-head"><h2>备份列表与隔离恢复演练</h2><span class="hint">U06 第②③④步</span></div>
      <div class="card-body flush">
        ${backups.length ? `<table>
          <thead><tr><th>备份 ID</th><th>时间</th><th>数据库</th><th>资料</th><th>备注</th><th>操作</th></tr></thead>
          <tbody>${backups.map(b => `<tr>
            <td class="mono">${esc(b.backup_id)}</td>
            <td class="dim">${esc(stripTime(b.created_at || ''))}</td>
            <td class="num">${b.db_bytes ? (b.db_bytes / 1024).toFixed(0) + ' KB' : '—'}</td>
            <td class="num">${b.doc_count ?? '—'} 份</td>
            <td class="dim">${esc(b.note || '')}</td>
            <td><button class="btn btn-sm" onclick="doDrill('${esc(b.backup_id)}')">恢复演练</button></td>
          </tr>`).join('')}</tbody></table>
          <div class="note" style="padding:10px 14px">
            演练会把备份<b>复制</b>到 <code>data/restore_drill/&lt;备份ID&gt;/</code> 并逐表对账，
            <b>不动正在使用的库</b>。「隔离」二字指的就是这个独立目录。
          </div>`
          : '<div class="empty">还没有备份。先点「立即备份」。</div>'}
      </div>
      <div id="drill-out"></div>
    </div>

    <div class="card">
      <div class="card-head"><h2>清理演示数据</h2><span class="hint">U11 · 需二次确认</span></div>
      <div class="card-body">
        <div class="note" style="margin-bottom:12px">
          只删 <code>is_demo=1</code> 的样例记录，<b>保留你后来新建的验收记录</b>。
          被验收记录引用的样例项目会自动留下，避免产生孤儿数据。<br>
          清理后重启不会再灌样例。清理前请先备份——<b>清理会连队务知识一起删，知识库用例要在这个动作之前测完</b>。
        </div>
        <div class="field" style="margin-bottom:10px">
          <label>确认口令：输入 <code>CLEAN-DEMO</code></label>
          <input id="clean-confirm" placeholder="CLEAN-DEMO" />
        </div>
        <button class="btn btn-danger" onclick="doClean()">清理演示数据</button>
        <div id="clean-out" style="margin-top:12px"></div>
      </div>
    </div>

    <div class="card">
      <div class="card-head"><h2>系统元数据</h2><span class="hint">app_meta · 只有傅钰可改</span></div>
      <div class="card-body flush">
        <table>
          <thead><tr><th>键</th><th>值</th><th>说明</th></tr></thead>
          <tbody>${meta.map(m => `<tr>
            <td class="mono">${esc(m.key)}</td>
            <td class="mono">${m.value === '' ? '<span class="dim">（空）</span>' : esc(m.value)}</td>
            <td class="dim">${({
              schema_version: '契约版本',
              init_done: '样例数据是否已初始化（一次性开关，之后永不再灌）',
              sample_seeded: '样例是否由 seed 灌入',
              sample_cleared: '样例数据是否已清理',
              sample_cleared_at: '清理样例的时间',
              sample_cleared_by: '执行清理的人',
              seeded_at: '首次建库时间',
              active_namespace: '数据空间标识',
              last_backup_at: '最近一次备份时间',
              system_date_override: '模拟日期（界面须明确标注「模拟日期」）'
            })[m.key] || ''}</td>
          </tr>`).join('')}</tbody>
        </table>
      </div>
    </div>

    <div class="phase">
      <strong>U06 的四步证据链</strong>
      ① 点「立即备份」，截下 manifest 与目录路径　② 改两条数据制造差异
      ③ 点该备份行的「恢复演练」，截下演练目录与逐表对账
      ④ 结果全绿才写「通过」；主库全程不被覆盖。
    </div>`;
}

async function doBackup() {
  try {
    const note = (document.getElementById('bk-note') || {}).value || '';
    toast('正在备份…');
    const m = await API.post('/backup', { operator: '傅钰', note, version: 'v0.9' });
    toast('已备份 ' + m.backup_id);
    renderSettings(document.getElementById('view'));
  } catch (e) { toast('备份失败：' + e.message, true); }
}

async function doDrill(backupId) {
  const out = document.getElementById('drill-out');
  out.innerHTML = '<div class="loading">正在复制并核对…</div>';
  try {
    const d = await API.post('/drill', { backup_id: backupId, operator: '傅钰' });
    const bad = d.row_checks.filter(r => !r.通过).length + d.verify.filter(r => !r.通过).length;
    out.innerHTML = `
      <div class="card-body flush">
        <div class="note" style="margin:0 0 8px">
          演练目录：<code>${esc(d.drill_dir)}</code><br>
          主库未被改动：<code>${esc(d.main_db_untouched)}</code>　
          资料：${d.doc_count} 份（备份记录 ${d.doc_expect ?? '—'}）
        </div>
        <table>
          <thead><tr><th>表</th><th>副本行数</th><th>备份记录</th><th>判定</th></tr></thead>
          <tbody>${d.row_checks.map(r => `<tr>
            <td class="mono">${esc(r.表)}</td>
            <td class="num">${r.副本行数}</td>
            <td class="dim num">${r.备份记录}</td>
            <td>${r.通过 ? '<span class="tag tag-已完成">一致</span>' : '<span class="tag tag-待检">不一致</span>'}</td>
          </tr>`).join('')}</tbody>
        </table>
        <table style="margin-top:10px">
          <thead><tr><th>核对项</th><th>实际</th><th>基准</th><th>判定</th></tr></thead>
          <tbody>${d.verify.map(r => `<tr>
            <td>${esc(r.项)}</td>
            <td class="num">${esc(r.实际)}</td>
            <td class="dim">${esc(r.基准)}</td>
            <td>${r.通过 ? '<span class="tag tag-已完成">通过</span>' : '<span class="tag tag-待检">不符</span>'}</td>
          </tr>`).join('')}</tbody>
        </table>
        <div class="note" style="margin-top:8px">
          ${bad === 0 ? '演练全部一致，可写入 U06 证据。' : `有 ${bad} 项不一致，不得写「通过」。`}
        </div>
      </div>`;
    toast(bad === 0 ? '隔离演练通过' : '存在不一致', bad !== 0);
  } catch (e) {
    out.innerHTML = `<div class="phase"><strong>演练失败</strong>${esc(e.message)}</div>`;
    toast('演练失败', true);
  }
}

async function doClean() {
  const out = document.getElementById('clean-out');
  const confirm = (document.getElementById('clean-confirm') || {}).value || '';
  try {
    const r = await API.post('/clean_demo', { confirm, operator: '傅钰' });
    out.innerHTML = `
      <table>
        <thead><tr><th>表</th><th>删除样例</th><th>保留</th></tr></thead>
        <tbody>${Object.keys(r.deleted).map(t => `<tr>
          <td class="mono">${esc(t)}</td>
          <td class="num">${r.deleted[t]}</td>
          <td class="num">${r.kept[t]}</td>
        </tr>`).join('')}</tbody>
      </table>
      <div class="note" style="margin-top:8px">
        ${r.protected_projects && r.protected_projects.length
          ? `受保护的项目（被你的验收记录引用）：${r.protected_projects.join('、')}`
          : '没有被引用的样例项目需要保护。'}
      </div>`;
    toast('清理完成');
  } catch (e) {
    out.innerHTML = `<div class="note">${esc(e.message)}</div>`;
    toast('清理失败', true);
  }
}

async function doVerify() {
  const out = document.getElementById('verify-out');
  try {
    const rows = await API.get('/verify');
    const allOk = rows.every(r => r.通过);
    out.innerHTML = `
      <table>
        <thead><tr><th>核对项</th><th>实际</th><th>基准</th><th>判定</th></tr></thead>
        <tbody>${rows.map(r => `<tr>
          <td>${esc(r.项)}</td>
          <td class="num">${esc(r.实际)}</td>
          <td class="dim">${esc(r.基准)}</td>
          <td>${r.通过 ? '<span class="tag tag-已完成">通过</span>' : '<span class="tag tag-待检">不符</span>'}</td>
        </tr>`).join('')}</tbody>
      </table>
      <div class="note" style="margin-top:8px">
        ${allOk ? '全部通过，可写入验收证据。' : '存在不符项，不得写「通过」。'}
      </div>`;
    toast(allOk ? '核对全部通过' : '存在不符项', !allOk);
  } catch (e) { out.textContent = '核对失败：' + e.message; toast('核对失败', true); }
}


async function doToggleModule(key, curEnabled) {
  const verb = curEnabled ? '停用' : '启用';
  if (!confirm(`确定要${verb}模块「${key}」吗？` +
      (curEnabled ? '\n停用只隐藏入口，数据不删，可随时启用。' : ''))) return;
  try {
    await API.post('/upsert', { table: 'modules',
      row: { module_key: key, enabled: curEnabled ? 0 : 1 }, changed_by: '界面操作' });
    toast(`模块 ${key} 已${verb}`);
    renderSettings(document.getElementById('view'));
  } catch (e) { toast(`${verb}失败：` + e.message, true); }
}

/* 设置页的按钮走 inline onclick，必须挂到 window 上 */
Object.assign(window, { doBackup, doDrill, doClean, doVerify, doToggleModule });
