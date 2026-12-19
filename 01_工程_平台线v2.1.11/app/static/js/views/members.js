/* 黑桃组 · 工作台前端 · 视图 members.js
   函数：renderMembers（view）→ 渲染到 #view
   本文件由对应模块负责人维护，改动只在本文件内，不要动 core.js / router.js

   11. 账号管理（v2.1.9 新增）
   · 上表：名册全量（members），支持按姓名/编号/单位/电话检索，按搜救岗位与在队状态筛选
   · 档案字段对齐旧平台 .116「账号管理」口径：性别 / 学历 / 单位 / 电话 / 搜救岗位 /
     职能 / 能力 / 证件 / 入队日期 / 状态，两边可互导
   · 写入口：/api/upsert（审计留痕，updated_at 由服务端推进，不手填时间戳）
   · 账号（口令/登录）仍在 auth 的 team_members 表，本页不开号、不改口令——避免误把
     名册当成账号批量开权限
   ---------------------------------------------------------------- */
import { API, esc, nz, toast, stripTime } from '../core.js';

const POSTS = ['搜救组长', '破拆作业', '绳索技术', '水域救援', '医疗急救',
               '通信保障', '后勤保障', '驾驶员', '信息员'];
const FUNCS = ['现场指挥', '技术操作', '信息支撑', '后勤保障'];
const EDUS = ['高中', '中专', '大专', '本科', '硕士'];
const STAT = ['在队', '请假', '离队'];
const ROLES = ['队务', '培训', '后勤', '医疗', '通信', '驾驶', '文秘'];
const INTENTS = ['知识检索', '表格分析', '任务整理', '物资管理', '日志记录', '报告生成'];
const DEVICES = ['自带电脑', '手机可用', '待配发', '待确认'];

let ROWS = [];          // 名册全量
let ACCOUNTS = [];      // 已开号（team_members，只读）
let Q = '', FP = '', FS = '';
let EDIT = null;        // 正在编辑的 member_id

/* ---------- 11. 账号管理 ---------- */
export async function renderMembers(view) {
  const [rows, accounts] = await Promise.all([
    API.get('/list', { table: 'members' }),
    API.get('/members').catch(() => [])
  ]);
  ROWS = rows || [];
  ACCOUNTS = accounts || [];
  paint(view);
}

function matched() {
  const q = Q.trim().toLowerCase();
  return ROWS.filter(r => {
    if (FP && r.post !== FP) return false;
    if (FS && (r.status || '在队') !== FS) return false;
    if (!q) return true;
    return [r.member_id, r.name_code, r.unit, r.phone, r.post, r.cert, r.ability]
      .some(v => String(v || '').toLowerCase().includes(q));
  });
}

function paint(view) {
  const total = ROWS.length;
  // 名册用 V 编号、登录账号用 M 编号，两套编号不交叉，所以这里按账号总数展示，
  // 不做「名册里有几个已开号」的交集统计（会恒为 0，误导人）。
  const opened = ACCOUNTS.length;
  const onDuty = ROWS.filter(r => (r.status || '在队') === '在队').length;
  const missing = ROWS.filter(r => !String(r.phone || '').trim()).length;

  view.innerHTML = `
    <div class="grid grid-4" style="margin-bottom:18px">
      <div class="metric"><div class="k">名册总数</div><div class="v">${total}</div>
        <div class="sub">members 表（业务对象，非参赛名单）</div></div>
      <div class="metric"><div class="k">登录账号</div><div class="v">${opened}</div>
        <div class="sub">team_members（M 编号，独立维护）</div></div>
      <div class="metric"><div class="k">在队</div><div class="v">${onDuty}</div>
        <div class="sub">另有 请假 / 离队 可筛</div></div>
      <div class="metric"><div class="k">档案待补</div>
        <div class="v" style="color:${missing ? 'var(--danger)' : 'inherit'}">${missing}</div>
        <div class="sub">无联系电话的条目</div></div>
    </div>

    <div class="card">
      <div class="card-head">
        <h2>账号管理 · 队员档案</h2>
        <span class="hint">口径对齐旧平台 .116 · 编辑即留审计</span>
      </div>
      <div class="card-body">
        <div class="grid grid-3" style="gap:12px">
          <div class="field"><label>检索（姓名 / 编号 / 单位 / 电话）</label>
            <input id="mem-q" placeholder="例：V013 或 绳索 或 138" oninput="memSearch(this.value)"></div>
          <div class="field"><label>搜救岗位</label>
            <select onchange="memFilter('post', this.value)">
              <option value="">全部岗位</option>
              ${POSTS.map(p => `<option value="${esc(p)}">${esc(p)}</option>`).join('')}
            </select></div>
          <div class="field"><label>在队状态</label>
            <select onchange="memFilter('status', this.value)">
              <option value="">全部状态</option>
              ${STAT.map(s => `<option value="${esc(s)}">${esc(s)}</option>`).join('')}
            </select></div>
        </div>
      </div>
      <div class="card-body flush" style="border-top:1px solid var(--line)">
        <table>
          <thead><tr>
            <th style="width:74px">编号</th><th>姓名</th><th style="width:52px">性别</th>
            <th>搜救岗位</th><th>队务角色</th><th>单位</th>
            <th style="width:120px">联系电话</th><th style="width:64px">学历</th>
            <th>证件</th><th style="width:76px">状态</th><th style="width:70px">操作</th>
          </tr></thead>
          <tbody id="mem-body"></tbody>
        </table>
        <div id="mem-empty"></div>
      </div>
      <div class="note" style="padding:10px 14px">
        本页<strong>只维护档案</strong>：新增成员、停用、重置口令、删除账号属于登录账号范畴（<code>team_members</code> + <code>auth.py</code>），
        不在这里做，避免把名册误当账号批权限。档案改完立即入库，<code>updated_at</code> 由服务端推进。
      </div>
    </div>

    <div id="mem-edit"></div>`;

  paintBody(view);
}

function paintBody(view) {
  const list = matched();
  const body = view.querySelector('#mem-body');
  const empty = view.querySelector('#mem-empty');
  if (!body) return;
  body.innerHTML = list.map(r => `<tr>
      <td class="mono">${esc(r.member_id)}</td>
      <td><strong>${esc(r.name_code)}</strong>${r.is_demo == 1 ? ' <span class="tag tag-历史">演示</span>' : ''}</td>
      <td class="dim">${nz(r.gender)}</td>
      <td>${nz(r.post)}</td>
      <td class="dim">${nz(r.duty_role)}</td>
      <td class="dim">${nz(r.unit)}</td>
      <td class="mono">${nz(r.phone)}</td>
      <td class="dim">${nz(r.education)}</td>
      <td class="dim">${nz(r.cert)}</td>
      <td>${r.status === '在队' ? '<span class="tag tag-已完成">在队</span>'
        : r.status === '请假' ? '<span class="tag tag-待确认">请假</span>'
        : r.status === '离队' ? '<span class="tag tag-已归档">离队</span>' : nz(r.status)}</td>
      <td><button class="btn btn-sm" onclick="memEdit('${esc(r.member_id)}')">编辑</button></td>
    </tr>`).join('');
  empty.innerHTML = list.length ? '' : `<div class="empty">没有匹配的队员：换个关键词，或清空筛选（共 ${ROWS.length} 条）</div>`;
}

function panel(view, r) {
  const f = (label, id, val, opts) => opts
    ? `<div class="field"><label>${esc(label)}</label>
         <select id="${id}">${opts.map(o => `<option value="${esc(o)}"${o === val ? ' selected' : ''}>${esc(o)}</option>`).join('')}</select></div>`
    : `<div class="field"><label>${esc(label)}</label>
         <input id="${id}" value="${esc(val || '')}"></div>`;

  view.querySelector('#mem-edit').innerHTML = `
    <div class="card" style="margin-top:18px">
      <div class="card-head">
        <h2>编辑档案 · ${esc(r.member_id)} ${esc(r.name_code)}</h2>
        <span class="hint">改完点保存，立即入库存审计</span>
      </div>
      <div class="card-body">
        <div class="grid grid-3" style="gap:12px">
          ${f('姓名', 'm-name', r.name_code)}
          ${f('性别', 'm-gender', r.gender, ['男', '女'])}
          ${f('学历', 'm-edu', r.education, EDUS)}
          ${f('所属单位', 'm-unit', r.unit)}
          ${f('联系电话', 'm-phone', r.phone)}
          ${f('搜救岗位', 'm-post', r.post, POSTS)}
          ${f('职能', 'm-func', r.function_tag, FUNCS)}
          ${f('队务角色', 'm-role', r.duty_role, ROLES)}
          ${f('培训意向', 'm-intent', r.training_intent, INTENTS)}
          ${f('设备准备', 'm-device', r.device_ready, DEVICES)}
          ${f('证件 / 资质', 'm-cert', r.cert)}
          ${f('入队日期', 'm-joined', r.joined_at)}
          ${f('在队状态', 'm-status', r.status || '在队', STAT)}
          ${f('能力标签（顿号分隔）', 'm-ability', r.ability)}
          ${f('备注', 'm-remark', r.remark)}
        </div>
        <div style="display:flex;gap:10px;margin-top:14px">
          <button class="btn btn-primary" onclick="memSave('${esc(r.member_id)}')">保存档案</button>
          <button class="btn" onclick="memCancel()">取消</button>
          <span class="hint" style="align-self:center">
            名册档案更新于 ${esc(stripTime(r.updated_at) || '—')}</span>
        </div>
      </div>
    </div>`;
  view.querySelector('#mem-edit').scrollIntoView({ behavior: 'smooth', block: 'nearest' });
}

/* ---------- 交互（挂到 window，供内联事件调用） ---------- */
function curView() { return document.getElementById('view'); }

function memSearch(v) { Q = v || ''; paintBody(curView()); }

function memFilter(which, v) {
  if (which === 'post') FP = v || ''; else FS = v || '';
  paintBody(curView());
}

function memEdit(id) {
  const r = ROWS.find(x => x.member_id === id);
  if (!r) return;
  EDIT = id;
  panel(curView(), r);
}

function memCancel() {
  EDIT = null;
  const box = curView().querySelector('#mem-edit');
  if (box) box.innerHTML = '';
}

async function memSave(id) {
  const v = curView();
  const get = (sel) => { const el = v.querySelector(sel); return el ? el.value.trim() : ''; };
  const patch = {
    member_id: id,
    name_code: get('#m-name'),
    gender: get('#m-gender'),
    education: get('#m-edu'),
    unit: get('#m-unit'),
    phone: get('#m-phone'),
    post: get('#m-post'),
    function_tag: get('#m-func'),
    duty_role: get('#m-role'),
    training_intent: get('#m-intent'),
    device_ready: get('#m-device'),
    cert: get('#m-cert'),
    joined_at: get('#m-joined'),
    status: get('#m-status'),
    ability: get('#m-ability'),
    remark: get('#m-remark')
  };
  if (!patch.name_code) { toast('姓名不能为空', true); return; }
  if (patch.phone && !/^1\d{10}$/.test(patch.phone)) {
    toast('联系电话要 11 位手机号，或留空表示「待确认」', true); return;
  }
  if (patch.joined_at && !/^\d{4}-\d{2}-\d{2}$/.test(patch.joined_at)) {
    toast('入队日期用 YYYY-MM-DD', true); return;
  }
  try {
    await API.post('/upsert', { table: 'members', row: patch });
    toast('档案已保存');
    EDIT = null;
    await renderMembers(v);
  } catch (e) {
    toast('保存失败：' + e.message, true);
  }
}

Object.assign(window, { memSearch, memFilter, memEdit, memCancel, memSave });
