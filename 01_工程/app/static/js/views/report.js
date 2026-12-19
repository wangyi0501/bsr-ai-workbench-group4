/* 黑桃组 · 工作台前端 · 视图 report.js
   函数：renderReport（view）→ 渲染到 #view
   本文件由对应模块负责人维护，改动只在本文件内，不要动 core.js / router.js
   ---------------------------------------------------------------- */
import { API, esc, nz, tag, toast, stripTime } from '../core.js';

/* ---------- 7. AI 周报（骨架，王文娇接入） ---------- */
export async function renderReport(view) {
  view.innerHTML = `
    <div class="card">
      <div class="card-head"><h2>周报闭环四步</h2><span class="hint">责任人：王文娇（E）</span></div>
      <div class="card-body">
        <table>
          <thead><tr><th style="width:52px">步骤</th><th>动作</th><th>对应表</th><th>完成标准</th></tr></thead>
          <tbody>
            <tr><td class="mono">①</td><td>选材：勾选日志与知识</td><td class="mono">logs.in_weekly</td><td>包内只含所选条目</td></tr>
            <tr><td class="mono">②</td><td>生成任务包（唯一包ID）</td><td class="mono">report_packs</td><td>可导出、带来源 ID</td></tr>
            <tr><td class="mono">③</td><td>交给 WorkBuddy 执行</td><td class="dim">—</td><td>留存指令原文与原始输出</td></tr>
            <tr><td class="mono">④</td><td>导回校验 + 采纳</td><td class="mono">reports</td><td>错来源 ID 被拒收</td></tr>
          </tbody>
        </table>
      </div>
    </div>
    <div class="phase">
      <strong>本区待接入</strong>
      选材勾选、任务包生成、导回校验、采纳状态机由王文娇实现。数据表 <code>report_packs</code> 与
      <code>reports</code> 已在契约 v1.0 中定义，字段勿改。
    </div>`;
}
