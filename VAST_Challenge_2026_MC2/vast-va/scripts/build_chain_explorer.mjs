// Offline UI iteration; preserves the archived analytical snapshot and old pages.
import fs from 'node:fs';
import path from 'node:path';
import {createRequire} from 'node:module';
import {fileURLToPath,pathToFileURL} from 'node:url';
const here=path.dirname(fileURLToPath(import.meta.url));
const root=path.resolve(here,'..');
const [dataFile=path.join(root,'result/posting-department-layers-v5/data.json'),outDir=path.join(root,'result/chain-explorer-ui'),orgFile=path.join(root,'result/posting-department-layers-v5/organization.json')]=process.argv.slice(2);
const local=createRequire(path.join(root,'frontend/package.json'));
const {build}=await import(pathToFileURL(local.resolve('esbuild')));
const bundle=await build({entryPoints:[path.join(here,'chain_explorer.browser.mjs')],bundle:true,write:false,format:'iife',platform:'browser',target:['chrome110'],alias:{'d3-selection':local.resolve('d3-selection'),'d3-scale':local.resolve('d3-scale')}});
const rows=JSON.parse(fs.readFileSync(dataFile,'utf8')),org=JSON.parse(fs.readFileSync(orgFile,'utf8'));
if(rows.length!==252||rows.some(r=>!r.__row_id))throw Error('Expected the preserved 252-row chart snapshot');
const json=v=>JSON.stringify(v).replaceAll('<','\\u003c');
const css=fs.readFileSync(path.join(here,'chain_explorer.css'),'utf8');
const html=`<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>MC2 传递链图</title><style>${css}</style></head><body>
<header class="app-header"><div class="identity"><svg viewBox="0 0 34 34" fill="none" aria-hidden="true"><path d="M6 8h22M6 17h22M6 26h22" stroke="currentColor" opacity=".25"/><path d="m9 8 16 9-16 9" stroke="currentColor" stroke-width="1.7"/><circle cx="9" cy="8" r="3" fill="currentColor"/><circle cx="25" cy="17" r="3" fill="currentColor"/><circle cx="9" cy="26" r="3" fill="currentColor"/></svg><div><h1>传递链图</h1><span>VAST Challenge 2026 / MC2</span></div></div><p class="header-context">文件主题 <span>／</span> 人员 <span>／</span> 部门</p><div class="header-actions"><button id="focus-mode" aria-pressed="false">专注图表</button><label class="theme-label">外观<select id="theme" aria-label="外观"><option value="system">跟随系统</option><option value="light">浅色</option><option value="dark">深色</option></select></label></div></header>
<div class="workspace">
<details class="filters" id="filter-panel" open><summary class="mobile-filter-summary">筛选与时间窗口<span>三条链路 / 部门 / 时间</span></summary><div class="filter-content"><div class="sidebar-heading"><h2>链路对照</h2><span>3 个文件主题</span></div><div id="chain-controls"></div><p class="micro">线色与线型区分链路。点色表示部门。</p>
<section class="filter-section"><h2>时间窗口</h2><label class="field">发布前后 5 秒<select id="post-focus"><option value="">选择发布事件</option><option>SwiftWren</option><option>HiddenOrca</option><option>MellowOtter</option></select></label><details class="time-detail"><summary>自定义时间窗口</summary><label class="field">开始<input type="datetime-local" step="1" id="start"></label><label class="field">结束<input type="datetime-local" step="1" id="end"></label><button id="apply" class="primary">应用窗口</button><p>所有输入均为 UTC−07:00。</p></details><button id="reset" class="reset-button">恢复完整时间</button><p id="error" role="alert"></p></section>
<section class="filter-section"><h2>部门与连线</h2><label class="field">聚焦部门<select id="department-focus"><option value="">全部部门</option></select></label><label class="check"><input type="checkbox" id="cross-only">仅显示跨部门连线</label><label class="check"><input type="checkbox" id="monochrome">黑白 / 线型模式</label><label class="field depth-field">层间距 <output id="depth-value">52</output><input id="depth" type="range" min="20" max="60" step="1" value="52"></label></section>
<details class="reading-guide"><summary>如何读这张图</summary><p>横向是真实时间，纵向是人员。同部门人员连续排列；分层视图增加部门偏移，不代表时间差或组织等级。</p><p>● 行为　◆ 发布　× 删除文件。每条记录只有一个行为点，不额外绘制接收点。</p><p>线连接显式端点匹配的相邻记录，不是完整因果链，也不是传输耗时。组织归属是快照。</p><p>空间分层借鉴用户提供的 AAVA 图，但这里的层是部门，不是原图的功能阶段。</p></details><div class="source-note">252 条行为 · 19 人 · 6 部门<br>本地证据快照，未修改原始记录。</div>
</div></details>
<main class="chart-main"><div class="chart-heading"><div><h2>三条文件主题的传递轨迹</h2><p id="range-label"></p></div><label class="view-control">视角<select id="view" aria-label="视角"><option value="layers">部门分层</option><option value="flat">平面展开</option></select></label></div>
<div class="chart-toolbar"><div id="department-legend" aria-label="部门点色图例"></div><div class="zoom-controls"><button id="zoom-out" aria-label="缩小时间范围的显示比例">−</button><button id="zoom-in" aria-label="放大时间范围的显示比例">＋</button></div></div>
<div class="plot-surface"><div class="plot-caption"><span id="view-note">分层表示部门；平面展开可核对时间。</span><span>● 行为　◆ 发布　× 删除文件</span></div><div id="figure" aria-label="传递链图，左右方向键逐条选择行为"></div><div class="plot-footer"><span id="visible-count"></span><span id="link-count"></span></div></div>
<p class="selection-notice" id="selection-notice" role="status"></p>
<div class="below-chart"><p>多日总览会重叠秒级行为。选择“发布前后 5 秒”查看局部，点选行为核验原始证据。</p><span>时间顺序 ≠ 因果关系</span></div>
<details class="event-table"><summary>行为证据表 <span id="table-count"></span></summary><div class="table-wrap"><table><thead><tr><th>链路</th><th>事件</th><th>时间 UTC−07:00</th><th>行为者</th><th>部门</th><th>委派目标</th><th>行为</th></tr></thead><tbody id="tbody"></tbody></table></div></details>
</main>
<aside class="evidence" id="evidence" aria-label="行为证据" hidden><div class="evidence-header"><h2>行为证据</h2><button id="close-evidence" aria-label="关闭行为证据">关闭</button></div><h3 id="detail-title">选择行为点查看证据</h3><p id="detail-direction"></p><p id="detail-meta"></p><details class="provenance"><summary>组织来源与衔接依据</summary><p id="detail-org"></p><p id="detail-next"></p></details><div class="raw-heading"><h3>原始记录</h3><span>JSON · 未改写</span></div><pre id="raw" tabindex="0"></pre><p class="evidence-note">引用不等于正文。委派不证明执行成功，未记录的内容不补写。</p></aside>
</div><div id="tip" hidden role="status"></div><script id="dataset" type="application/json">${json(rows)}</script><script id="organization" type="application/json">${json(org)}</script><script>window.__chainExplorer=true;${bundle.outputFiles[0].text.replaceAll('</script','<\\/script')}</script></body></html>`;
fs.mkdirSync(outDir,{recursive:true});
fs.writeFileSync(path.join(outDir,'index.html'),html);
fs.copyFileSync(dataFile,path.join(outDir,'data.json'));fs.copyFileSync(orgFile,path.join(outDir,'organization.json'));
console.log(JSON.stringify({outDir,records:rows.length,htmlBytes:Buffer.byteLength(html)}));
