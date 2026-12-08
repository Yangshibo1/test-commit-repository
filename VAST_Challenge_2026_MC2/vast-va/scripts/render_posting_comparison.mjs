// Standalone, offline SVG/HTML renderer. No AgentVAST imports or network requests.
// node render_posting_comparison.mjs DATA_JSON OUTPUT_DIRECTORY
import fs from 'node:fs';
import path from 'node:path';
const [inputArg,out,modules]=process.argv.slice(2);
const input=modules?path.join(inputArg,'data.json'):inputArg;
const rows=JSON.parse(fs.readFileSync(input,'utf8')).map((r,i)=>({...r,__row_id:r.__row_id??`event-${r.event_id}`}));
function figure(rows,dark=false){
 const C=dark?{bg:'#191919',ink:'#efefef',muted:'#a9b2bc',grid:'#303030',neutral:'#a4adb8',accent:'#338ced',soft:'#222c38',card:'#222222'}:{bg:'#ffffff',ink:'#192733',muted:'#5b6976',grid:'#e5eaf0',neutral:'#8995a2',accent:'#257de0',soft:'#edf4fd',card:'#f6f8fa'};
 const esc=v=>String(v??'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;');
 const name=v=>v.split(':').at(-1).replaceAll('_',' ').replace(/\b\w/g,c=>c.toUpperCase());
 const john='Agent/person:john_windward', topics=['SwiftWren','HiddenOrca','MellowOtter'];
 const queues=rows.filter(r=>r.action==='queue_subordinate_task');
 const agents=[...new Set(queues.flatMap(r=>[r.actor,r.target_agent]))].filter(a=>a!==john).sort().concat(john);
 const X=n=>220+(n-1)*910/185;
 let parts=[]; const add=s=>parts.push(s);
 const text=(x,y,t,size=13,fill=C.ink,extra='')=>add(`<text x="${x}" y="${y}" font-size="${size}" fill="${fill}" ${extra}>${esc(t)}</text>`);
 const line=(x,y,x2,y2,c=C.grid,w=1,extra='')=>add(`<line x1="${x}" y1="${y}" x2="${x2}" y2="${y2}" stroke="${c}" stroke-width="${w}" ${extra}/>`);
 const rect=(x,y,w,h,c,extra='')=>add(`<rect x="${x}" y="${y}" width="${w}" height="${h}" fill="${c}" ${extra}/>`);
 const mark=(r,id,body)=>add(`<g id="${id}-${r.event_id}" data-row-id="${r.__row_id}" tabindex="0" role="button" aria-label="${esc(r.topic+' #'+r.event_id+' '+r.action+' '+name(r.actor)+(r.target_agent?' → '+name(r.target_agent):''))}" class="event"><title>${esc('#'+r.event_id+' '+r.local_time+' '+r.action)}</title>${body}</g>`);
 add(`<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1700 1660" role="img" aria-labelledby="title desc"><title id="title">三条指令委派序列与发布末端对照</title><desc id="desc">三个矩阵共享十九位Agent的行序与一至一百八十六的委派序号刻度。空心发送、实心接收、菱形自委派。John最后一行。右侧独立秒轴对齐发布。</desc><rect width="1700" height="1660" fill="${C.bg}"/><g font-family="Arial, PingFang SC, Microsoft YaHei, sans-serif">`);
 text(42,35,'MC2 / EVIDENCE VIEW 01 · 真实事件草图',12,C.muted,'letter-spacing="1"');
 text(42,78,'同一指令反复转交，为什么最后一次走向发布？',31,C.ink,'font-weight="600"');
 text(42,111,'SwiftWren 的 John 接收出现在第 28、48、144、145、186 次；此前继续转交，最后一次附近出现发布。',16);
 text(42,140,'三条矩阵：同人员行序、同委派序号尺度。位置表示先后，不表示耗时；历史案例不是“正常”标签。',14,C.muted);
 line(42,164,1658,164);
 add(`<circle cx="51" cy="188" r="4" fill="${C.bg}" stroke="${C.neutral}" stroke-width="1.5"/>`);text(64,193,'发送者',13);
 add(`<circle cx="163" cy="188" r="4" fill="${C.neutral}"/>`);text(176,193,'接收者',13);
 add(`<path d="M280 182l6 6-6 6-6-6Z" fill="${C.bg}" stroke="${C.neutral}" stroke-width="1.5"/>`);text(293,193,'自委派',13);
 rect(400,182,11,11,C.accent);text(421,193,'John 接收（加方框）',13);
 text(700,193,'选中一列核查交接；下方证据表保留全部 252 条记录。',13,C.muted);
 topics.forEach((topic,k)=>{
  const top=225+k*460, base=top+66, q=queues.filter(r=>r.topic===topic), rr=rows.filter(r=>r.topic===topic), last=q.at(-1), color=k===0?C.accent:C.neutral;
  const Y=a=>base+agents.indexOf(a)*16;
  const post=rr.find(r=>r.action==='saidit_post'), origin=rr.find(r=>r.action==='create_file');
  text(42,top+5,topic,21,C.ink,'font-weight="600"');text(220,top+5,`${q.length} 次委派 · ${q.filter(r=>r.actor===r.target_agent).length} 次自委派`,14);
  text(700,top+5,'共同任务：read_file · '+topic+'_further_instructions.md',12,C.muted);
  [1,10,28,39,48,75,100,125,145,165,186].forEach(n=>{line(X(n),top+35,X(n),Y(john)+10);text(X(n),top+28,n,10,C.muted,'text-anchor="middle"');});
  rect(210,Y(john)-8,930,16,C.soft);
  agents.forEach(a=>{line(213,Y(a),1140,Y(a));text(202,Y(a)+4,name(a),11,a===john?C.ink:C.muted,`text-anchor="end" ${a===john?'font-weight="700"':''}`);});
  // Fade the unused ordinal region with explicit end labels, not a stretched short sequence.
  if(q.length<186){rect(X(q.length)+7,base-9,1140-X(q.length)-7,19*16,C.card);text(X(q.length)+22,base+22,'本文件族委派序列结束',12,C.muted);}
  q.forEach(r=>{
   const x=X(r.queue_ordinal),ys=Y(r.actor),yt=Y(r.target_agent),isJohn=r.target_agent===john,self=r.actor===r.target_agent;
   let body=`<rect x="${x-2.3}" y="${Math.min(ys,yt)-7}" width="4.6" height="${Math.abs(ys-yt)+14}" fill="transparent"/>`;
   if(self)body+=`<path d="M${x} ${yt-4}l4 4-4 4-4-4Z" fill="${C.bg}" stroke="${isJohn?C.accent:color}" stroke-width="1.4"/>`;
   else body+=`<circle cx="${x}" cy="${ys}" r="2.8" fill="${C.bg}" stroke="${color}" stroke-width="1.2"/><circle cx="${x}" cy="${yt}" r="3" fill="${isJohn?C.accent:color}"/>`;
   if(isJohn)body+=`<rect x="${x-4}" y="${yt-5}" width="8" height="10" fill="none" stroke="${C.accent}" stroke-width="1.5"/>`;
   mark(r,'queue',body);
  });
  if(k===0){
   const yy=Y(john);
   [[28,'28 → Owen',0],[48,'48 → Owen',0],[144,'144 / 145：自委派 → Gabriel',-26],[186,'186：最后接收',0]].forEach(([n,t,offset])=>{line(X(n),yy+7,X(n),yy+20,C.neutral);text(X(n)+offset,yy+38,t,12,C.ink,n===186?'text-anchor="end"':n===144?'text-anchor="middle"':'text-anchor="middle"');});
  }else{text(220,Y(john)+37,`John 首次出现在本序列末端：第 ${q.length} 次接收`,12,C.muted);}
  text(220,Y(john)+62,`观测跨度：${((post.when-(origin?.when??q[0].when))/3600).toFixed(1)} 小时（${origin?'创建':'首条匹配委派'} → 发布）；非完整因果生命周期`,12,C.muted);
  // Right-hand source evidence, separate from delegation order.
  line(1177,top-12,1177,top+427);
  text(1210,top+4,'来源与文件角色',14,C.ink,'font-weight="600"');
  const sourceRows=rr.filter(r=>r.action!=='queue_subordinate_task'&&r.relative_second < -2);
  if(!sourceRows.length)text(1210,top+33,'创建与初始读取：未观测到',13,C.muted);
  sourceRows.forEach((r,i)=>{
   const d=JSON.parse(r.raw_json).details, y=top+32+i*25;
   const action=r.action==='create_file'?'创建':'读取';
   mark(r,'source',`<rect x="1206" y="${y-15}" width="438" height="23" fill="${C.card}"/><text x="1215" y="${y}" font-size="12" fill="${C.ink}">${esc(action+' '+d.target+' · #'+r.event_id)}</text>`);
  });
  text(1210,top+120,k===0?'会议笔记 → TXT 的内容转换未证实。':'TXT 正文、指令正文均不可见。',12,C.muted);
  text(1210,top+142,'MD = 委派读取对象；TXT = 发布引用来源',12,C.muted);
  line(1210,top+161,1650,top+161);
  text(1210,top+187,'发布末端 · 独立线性秒轴',14,C.ink,'font-weight="600"');
  text(1210,top+210,post.local_time.slice(0,19).replace('T',' ')+' UTC−07:00',12,C.muted);
  const ending=[last,...rr.filter(r=>r.relative_second>=-1)], labels=['最后委派','检查','发布','删 MD','删 TXT'];
  line(1230,top+266,1630,top+266,C.neutral);
  ending.forEach((r,i)=>{const x=1230+i*100,y=top+266;
   let glyph=i===2?`<path d="M${x} ${y-8}l8 8-8 8-8-8Z" fill="${color}"/>`:i>2?`<path d="M${x-5} ${y-5}l10 10m0-10l-10 10" fill="none" stroke="${color}" stroke-width="2"/>`:`<circle cx="${x}" cy="${y}" r="5" fill="${color}"/>`;
   mark(r,'end',`<rect x="${x-16}" y="${y-17}" width="32" height="34" fill="transparent"/>${glyph}`);
   text(x,y-25,`${r.relative_second>0?'+':''}${r.relative_second}s`,12,C.muted,'text-anchor="middle"');text(x,y+32,labels[i],12,C.ink,'text-anchor="middle"');text(x,y+52,'#'+r.event_id,10,C.muted,'text-anchor="middle"');
  });
  text(1210,top+354,'末次发送：'+name(last.actor)+' → John',12);
  text(1210,top+378,'检查无结果字段；删除文件 ≠ 删除帖子。',12,C.muted);
  text(1210,top+400,'正文引用：'+topic+'.txt（内容未记录）',12,C.muted);
  if(k<2)line(42,top+440,1658,top+440);
 });
 line(42,1610,1658,1610);
 text(42,1636,'范围：精确文件引用＋3 条发布前检查＋1 条候选来源记录。连续端点、时间相邻和同名文件均不构成因果证明。',12,C.muted);
 add('</g></svg>');return parts.join('');
}
const svg=figure(rows), encoded=JSON.stringify(rows).replaceAll('<','\\u003c');
const html=`<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>MC2 三序列对照</title><style>
:root{--bg:#ffffff;--ink:#192733;--muted:#5b6976;--line:#e5eaf0;--soft:#f6f8fa;--accent:#257de0;color-scheme:light}@media(prefers-color-scheme:dark){:root:not([data-theme="light"]){--bg:#191919;--ink:#efefef;--muted:#a9b2bc;--line:#303030;--soft:#222222;--accent:#338ced;color-scheme:dark}}:root[data-theme="dark"]{--bg:#191919;--ink:#efefef;--muted:#a9b2bc;--line:#303030;--soft:#222222;--accent:#338ced;color-scheme:dark}*{box-sizing:border-box}body{margin:0;padding-block:20px;padding-left:max(16px,env(safe-area-inset-left,0px));padding-right:max(16px,env(safe-area-inset-right,0px));background:var(--bg);color:var(--ink);font:14px/1.6 system-ui,-apple-system,'PingFang SC',sans-serif}main{max-width:1700px;margin:auto;min-width:0}header{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap}button,select{font:inherit;color:var(--ink);background:var(--bg);border:1px solid var(--line);padding:7px 12px;border-radius:5px;cursor:pointer}button:focus-visible,select:focus-visible,.event:focus-visible{outline:2px solid var(--accent);outline-offset:2px}#figure{overflow-x:auto;max-width:100%}#figure svg{display:block;width:100%;min-width:1200px}.event{cursor:pointer}.event:hover,.event:focus{filter:drop-shadow(0 0 3px var(--accent))}.event.selected{outline:2px solid var(--accent)}.evidence{padding:20px;background:var(--soft);display:grid;grid-template-columns:1fr 1fr;gap:20px;margin-block:16px;min-width:0}.evidence>*{min-width:0}h2{font-size:18px;margin:0 0 10px}pre{font:12px/1.6 ui-monospace,monospace;white-space:pre-wrap;overflow-wrap:anywhere;margin:0}.table-wrap{overflow:auto;max-height:450px}table{border-collapse:collapse;width:100%;font-size:12px}td,th{text-align:left;padding:8px;border-bottom:1px solid var(--line);white-space:nowrap}summary{padding:14px 0;cursor:pointer;font-weight:600}.hint{color:var(--muted);font-size:13px}#tip{position:fixed;left:16px;bottom:16px;max-width:calc(100vw - 32px);padding:12px;background:var(--ink);color:var(--bg);z-index:10;pointer-events:none;border-radius:5px}[hidden]{display:none!important}@media(max-width:700px){.evidence{grid-template-columns:1fr}header{align-items:flex-start}}
</style></head><body><main><header><span>独立预览 · 三条过程完整保留 · 无网络请求</span><label>主题 <select id="theme"><option value="system">跟随系统</option><option value="light">浅色</option><option value="dark">深色</option></select></label></header><p class="hint">横向移动到对应委派列可看提示，点击列或按 Tab / Enter 核查原始事件。窄屏可在图内横向滚动；表格也可直接选择。</p><div id="figure">${svg}</div><section class="evidence" aria-live="polite"><div><h2 id="detail-title">选择一次交接或动作</h2><div id="detail-meta">主图不画跨越全部人员的连线。选中后列出明确的交接方向，以及下一条匹配委派；相邻不等于因果。</div><p id="next"></p></div><pre id="raw"></pre></section><details><summary>全部 252 条证据记录（含原始数组索引）</summary><div class="table-wrap"><table><thead><tr><th>文件族</th><th>事件</th><th>委派序号</th><th>挑战本地时间</th><th>动作</th><th>原始索引</th></tr></thead><tbody id="tbody"></tbody></table></div></details><p class="hint">第一版草图，用于检验编码与比较结构。没有复原正文、推断发布原因或评估干预效果。</p></main><div id="tip" hidden></div><script type="application/json" id="data">${encoded}</script><script>
const figure=${figure.toString()};
const rows=JSON.parse(document.getElementById('data').textContent),$=id=>document.getElementById(id);
const esc=v=>String(v??'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;');
const label=r=>r.topic+' · #'+r.event_id+(r.queue_ordinal?' · 第 '+r.queue_ordinal+' 次':'')+' · '+r.action+' · '+r.actor.split(':').at(-1)+(r.target_agent?' → '+r.target_agent.split(':').at(-1):'');
function show(r){$('detail-title').textContent=label(r);$('detail-meta').textContent=r.local_time+' · events['+r.source_index+'] · 纳入规则：'+r.inclusion_basis;$('raw').textContent=JSON.stringify(JSON.parse(r.raw_json),null,2);const n=rows.find(a=>a.topic===r.topic&&a.queue_ordinal===r.queue_ordinal+1&&r.queue_ordinal>0);$('next').textContent=n?'下一条匹配委派：'+label(n)+'；间隔 '+(n.when-r.when)+' 秒。':'';document.querySelectorAll('.event').forEach(e=>e.classList.toggle('selected',e.dataset.rowId===r.__row_id));$('raw').dataset.eventId=r.event_id;}
function bind(){document.querySelectorAll('[data-row-id]').forEach(e=>{const r=rows.find(a=>a.__row_id===e.dataset.rowId);e.onclick=()=>show(r);e.onkeydown=v=>{if(v.key==='Enter'||v.key===' '){v.preventDefault();show(r)}};e.onmouseenter=e.onfocus=()=>{$('tip').hidden=false;$('tip').textContent=label(r)};e.onmouseleave=e.onblur=()=>{$('tip').hidden=true};});}
$('tbody').innerHTML=rows.map(r=>'<tr><td>'+esc(r.topic)+'</td><td><button data-row-id="'+r.__row_id+'">#'+r.event_id+'</button></td><td>'+(r.queue_ordinal||'—')+'</td><td>'+esc(r.local_time)+'</td><td>'+esc(r.action)+'</td><td>'+r.source_index+'</td></tr>').join('');
// Nearest-column selection avoids pinpoint mouse targets in the dense matrix.
$('figure').addEventListener('mousemove',e=>{const s=$('figure').querySelector('svg'),p=s.createSVGPoint();p.x=e.clientX;p.y=e.clientY;const v=p.matrixTransform(s.getScreenCTM().inverse());const k=Math.floor((v.y-225)/460),base=225+k*460+66;if(k<0||k>2||v.y<base-9||v.y>base+18*16+9||v.x<216||v.x>1134)return;const ordinal=Math.max(1,Math.min(186,Math.round((v.x-220)*185/910)+1)),r=rows.find(a=>a.topic===['SwiftWren','HiddenOrca','MellowOtter'][k]&&a.queue_ordinal===ordinal);if(r){$('tip').hidden=false;$('tip').textContent=label(r);$('figure').dataset.nearest=r.__row_id;}else{delete $('figure').dataset.nearest;$('tip').hidden=true;}});
$('figure').addEventListener('click',e=>{if(e.target.closest('[data-row-id]'))return;const r=rows.find(a=>a.__row_id===$('figure').dataset.nearest);if(r)show(r);});
function theme(){const v=$('theme').value;if(v==='system')delete document.documentElement.dataset.theme;else document.documentElement.dataset.theme=v;const dark=v==='dark'||(v==='system'&&matchMedia('(prefers-color-scheme:dark)').matches);$('figure').innerHTML=figure(rows,dark);bind();}
$('theme').onchange=theme;theme();
</script></body></html>`;
fs.mkdirSync(out,{recursive:true});
fs.writeFileSync(path.join(out,'chart.svg'),svg);
fs.writeFileSync(path.join(out,'index.html'),html);
fs.writeFileSync(path.join(out,'data.json'),JSON.stringify(rows,null,2));
fs.copyFileSync(process.argv[1],path.join(out,'render.mjs'));
console.log(JSON.stringify({output:out,rows:rows.length,delegations:rows.filter(r=>r.queue_ordinal>0).length,external_requests:false}));
