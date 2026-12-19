/* 黑桃组 · 工作台前端 · 公共内核 core.js
   维护：傅钰（A）｜全体只读引用，不要各自复制粘贴一份
   提供：API / esc / nz / tag / toast / stripTime / Realtime
   ---------------------------------------------------------------- */
const TOKEN_KEY = 'wb_token';     // 与 login.html 约定一致：只存令牌，不存身份

/** 所有 API 请求自动附带令牌（有就带，没有就不带） */
const authHeaders = () => {
  const t = localStorage.getItem(TOKEN_KEY);
  return t ? { Authorization: 'Bearer ' + t } : {};
};

const API = {
  async get(path, params) {
    const q = params ? '?' + new URLSearchParams(params) : '';
    const r = await fetch('/api' + path + q, { headers: authHeaders() });
    const j = await r.json();
    if (!j.ok) throw new Error(j.error || '接口错误');
    return j.data;
  },
  async post(path, body) {
    const r = await fetch('/api' + path, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', ...authHeaders() },
      body: JSON.stringify(body || {})
    });
    const j = await r.json();
    if (!j.ok) throw new Error(j.error || '接口错误');
    return j.data;
  }
};

/* ---------- 工具 ---------- */
const esc = s => String(s ?? '').replace(/[&<>"']/g, c =>
  ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

/** 空值统一显示「待确认」——契约规则 3，不许空字符串、不许 1970 */
const nz = (v, cls = '') => {
  if (v === null || v === undefined || String(v).trim() === '') {
    return `<span class="unknown ${cls}">待确认</span>`;
  }
  return esc(v);
};

const tag = v => v ? `<span class="tag tag-${esc(v)}">${esc(v)}</span>` : `<span class="unknown">待确认</span>`;

const toast = (msg, isErr) => {
  const el = document.getElementById('toast');
  el.textContent = msg;
  el.className = 'toast show' + (isErr ? ' err' : '');
  clearTimeout(el._t);
  el._t = setTimeout(() => (el.className = 'toast'), 2600);
};

const stripTime = ts => ts ? String(ts).replace('T', ' ').slice(0, 16) : '';

/* ---------- 统一入口 · 页面版本自检（v2.1.11）----------
   场景：白天开着的标签页，晚上服务端已经发到新版本；用户点按钮却照着旧页面调接口，
   报错看着像「服务坏了」。这里拿页面自带的构建号（<meta name="app-build">）跟
   /api/ping 的 VERSION 比对，不一致就在顶部挂一条黄条，提示 Ctrl+F5。
   注意：只提示，不自动刷新 —— 用户可能正在填表，别把输入冲掉。 */
export function checkPageBuild(serverVersion) {
  const build = document.querySelector('meta[name="app-build"]')?.content || '';
  if (!build || !serverVersion || build === serverVersion) return;
  if (document.getElementById('stale-build-banner')) return;
  const bar = document.createElement('div');
  bar.id = 'stale-build-banner';
  bar.innerHTML = `当前页面是旧版（${esc(build)}），服务端已更新到 <b>${esc(serverVersion)}</b>。
    请按 <b>Ctrl + F5</b> 强制刷新一次，否则部分按钮会报「接口不存在」。`;
  bar.addEventListener('click', () => bar.remove());
  document.body.prepend(bar);
}

/* ---------- 实时推送（SSE 客户端）----------
   流程：带令牌领一次性票据 → EventSource 开流 → 收到 change 事件后
   ① toast 提醒 ② 派发 window 自定义事件 'wb:remote'。
   各功能页想自动刷新，监听它即可：
     window.addEventListener('wb:remote', e => { if (e.detail.table === 'tasks') load(); });
   票据是一次性的，断线重连必须重新领票，所以这里手动管理重连（指数退避，上限 30 秒）。 */
const Realtime = {
  es: null, timer: null, delay: 2000, mine: null,

  async start() {
    if (this.es) { this.es.close(); this.es = null; }
    clearTimeout(this.timer);
    try {
      const d = await API.post('/events/ticket');          // 没登录会抛错 → 走 catch 定时重试
      const es = new EventSource('/api/events?ticket=' + encodeURIComponent(d.ticket));
      es.addEventListener('hello', ev => {
        const m = JSON.parse(ev.data);
        this.mine = m.sn;                                  // 记下自己的 SN，自己的操作不提醒自己
        this.delay = 2000;                                 // 连上即重置退避
      });
      es.addEventListener('change', ev => {
        const m = JSON.parse(ev.data);
        if (m.by && m.by === this.mine) return;
        window.dispatchEvent(new CustomEvent('wb:remote', { detail: m }));
        toast('【实时】' + (m.by || '有人') + ' 更新了 ' +
              (m.table || (m.kind === 'backup' ? '备份' : '数据')));
      });
      es.onerror = () => {
        es.close();                                        // 票据已烧掉，必须重新领票
        this.timer = setTimeout(() => this.start(), this.delay);
        this.delay = Math.min(this.delay * 2, 30000);
      };
      this.es = es;
    } catch (e) {
      this.timer = setTimeout(() => this.start(), this.delay);
      this.delay = Math.min(this.delay * 2, 30000);
    }
  },

  stop() {
    if (this.es) this.es.close();
    clearTimeout(this.timer);
  }
};

export { API, esc, nz, tag, toast, stripTime, Realtime };
