// Browser renderer. Actual D3 selections, keyed data joins, scales and pointer interaction.
import {select, pointer} from 'd3-selection';
import {scaleLinear, scalePoint} from 'd3-scale';
const rows=JSON.parse(document.querySelector('#dataset').textContent);
const topics=['SwiftWren','HiddenOrca','MellowOtter'];
const JOHN='Agent/person:john_windward';
const queues=rows.filter(r=>r.action==='queue_subordinate_task');
const agents=[...new Set(queues.flatMap(r=>[r.actor,r.target_agent]))].filter(a=>a!==JOHN).sort().concat(JOHN);
const name=s=>s.split(':').at(-1).replaceAll('_',' ').replace(/\b\w/g,c=>c.toUpperCase());
const W=1600,H=1510, left=190, right=1100;
const x=scaleLinear().domain([1,186]).range([left,right]);
const y=scalePoint().domain(agents).range([0,252]);
let selected=null, theme='system', activePanel=null;
const media=matchMedia('(prefers-color-scheme:dark)');
const label=r=>r.topic+' · #'+r.event_id+(r.queue_ordinal?' · 第 '+r.queue_ordinal+' 次委派':'')+' · '+r.action;
const C=()=>theme==='dark'||(theme==='system'&&media.matches)?{bg:'#191919',ink:'#efefef',muted:'#a8b2bd',grid:'#303943',quiet:'#222831',neutral:'#9aa7b5',accent:'#338ced',soft:'#202e40',white:'#191919'}:{bg:'#ffffff',ink:'#1b2938',muted:'#5d6d7e',grid:'#e8edf3',quiet:'#f7f9fc',neutral:'#7c8da0',accent:'#257de0',soft:'#edf4fd',white:'#ffffff'};
const text=(g,xx,yy,t,size=12,fill=C().ink,weight=400,anchor='start')=>g.append('text').attr('x',xx).attr('y',yy).attr('font-size',size).attr('fill',fill).attr('font-weight',weight).attr('text-anchor',anchor).text(t);
const line=(g,x1,y1,x2,y2,stroke=C().grid,width=1)=>g.append('line').attr('x1',x1).attr('y1',y1).attr('x2',x2).attr('y2',y2).attr('stroke',stroke).attr('stroke-width',width);
function bind(g){g.attr('data-row-id',d=>d.__row_id).attr('tabindex',0).attr('role','button').attr('aria-label',label).style('cursor','pointer').on('pointerenter',(ev,r)=>tooltip(ev,r)).on('pointerleave',()=>select('#tip').property('hidden',true)).on('focus',(ev,r)=>tooltip(ev,r)).on('blur',()=>select('#tip').property('hidden',true)).on('click',(ev,r)=>{ev.stopPropagation();show(r)}).on('keydown',(ev,r)=>{if(['Enter',' '].includes(ev.key)){ev.preventDefault();show(r)}});}
function tooltip(ev,r){select('#tip').text(label(r)+' · '+name(r.actor)+(r.target_agent?' → '+name(r.target_agent):'')).property('hidden',false);}
function draw(){
 const c=C(); const root=select('#figure');root.selectAll('*').remove();
 const svg=root.append('svg').attr('xmlns','http://www.w3.org/2000/svg').attr('viewBox',`0 0 ${W} ${H}`).attr('id','main-chart').attr('role','group').attr('aria-labelledby','chart-title chart-desc').attr('font-family','Arial, PingFang SC, Microsoft YaHei, sans-serif');
 svg.append('title').attr('id','chart-title').text('三条委派过程：完整交接与发布末端对照');
 svg.append('desc').attr('id','chart-desc').text('统一19个人员行和1至186委派序号。空心发送、实心接收、细竖线连接一次明确交接，菱形为自委派。上方是John的五次接收。右侧使用独立秒轴。');
 svg.append('rect').attr('width',W).attr('height',H).attr('fill',c.bg);
 const defs=svg.append('defs');defs.append('marker').attr('id','direction-arrow').attr('viewBox','0 0 10 10').attr('refX',8).attr('refY',5).attr('markerWidth',5).attr('markerHeight',5).attr('orient','auto').append('path').attr('d','M0 0L10 5L0 10Z').attr('fill',c.accent);
 text(svg,32,30,'MC2  /  PROCESS COMPARISON',11,c.muted,600);
 text(svg,32,69,'同一指令，三种传播长度；相似的发布末端',29,c.ink,600);
 text(svg,32,99,'D3 版本 · 完整保留 235 次委派，以明确交接为线，以 John 的重复接收为阅读焦点。',14,c.muted);
 // Five equal-sized evidence cards are explicit comparisons, never a flow or temporal scale.
 const visits=queues.filter(r=>r.topic==='SwiftWren'&&r.target_agent===JOHN);
 const after=['随后转交 Owen','随后转交 Owen','下一次是 John 自委派','随后转交 Gabriel','附近出现检查与发布'];
 const cards=svg.append('g').selectAll('g').data(visits,d=>d.event_id).join('g').attr('class','receipt').attr('id',d=>'receipt-'+d.event_id).attr('transform',(d,i)=>`translate(${32+i*308},120)`);
 cards.append('rect').attr('width',292).attr('height',80).attr('rx',6).attr('fill',(d,i)=>i===4?c.soft:c.quiet);
 cards.append('rect').attr('width',3).attr('height',80).attr('rx',1).attr('fill',c.accent);
 cards.each(function(r,i){const g=select(this);text(g,15,24,'JOHN · 第 '+r.queue_ordinal+' 次接收',12,c.muted,500);text(g,15,48,after[i],15,c.ink,600);text(g,15,67,'#'+r.event_id+' · '+(i===3?'发送者也是 John':name(r.actor)+' → John'),11,c.muted)});bind(cards);
 text(svg,32,226,'○ 发送者    ● 接收者    │ 同列细线＝一次明确委派    ◇ 自委派    □ John 接收',12,c.muted);
 text(svg,1115,226,'右侧为独立秒轴，不与委派序号共用尺度',12,c.muted);
 topics.forEach((topic,k)=>{
  const top=255+k*395, base=top+62, q=queues.filter(r=>r.topic===topic), rr=rows.filter(r=>r.topic===topic), post=rr.find(r=>r.action==='saidit_post'), origin=rr.find(r=>r.action==='create_file');
  const tone=k===0?c.accent:c.neutral;
  const panel=svg.append('g').attr('id','panel-'+topic).attr('data-topic',topic);
  line(panel,32,top-14,1568,top-14);
  text(panel,32,top+15,topic,22,c.ink,600);
  text(panel,258,top+14,q.length+' 次委派',16,c.ink,600);
  text(panel,390,top+14,q.filter(r=>r.actor===r.target_agent).length+' 次自委派',12,c.muted);
  text(panel,620,top+14,'共同读取：'+topic+'_further_instructions.md',11,c.muted);
  // Local axis with uniform quantitative ordinal scale, not separately normalized chains.
  const ticks=[1,10,28,39,48,75,100,125,145,165,186];
  panel.selectAll('.x-grid').data(ticks).join('line').attr('class','x-grid').attr('x1',d=>x(d)).attr('x2',d=>x(d)).attr('y1',base-13).attr('y2',base+260).attr('stroke',c.grid);
  panel.selectAll('.x-tick').data(ticks).join('text').attr('class','x-tick').attr('x',d=>x(d)).attr('y',base-22).attr('text-anchor','middle').attr('font-size',10).attr('fill',c.muted).text(d=>d);
  panel.append('rect').attr('x',left-8).attr('y',base+y(JOHN)-8).attr('width',right-left+16).attr('height',16).attr('fill',c.soft);
  panel.selectAll('.person-line').data(agents).join('line').attr('class','person-line').attr('x1',left-8).attr('x2',right+8).attr('y1',d=>base+y(d)).attr('y2',d=>base+y(d)).attr('stroke',c.grid);
  panel.selectAll('.person-label').data(agents).join('text').attr('class','person-label').attr('x',left-15).attr('y',d=>base+y(d)+4).attr('text-anchor','end').attr('font-size',11).attr('font-weight',d=>d===JOHN?700:400).attr('fill',d=>d===JOHN?c.ink:c.muted).text(name);
  // A light end rule, rather than a large gray rectangle dominating short sequences.
  if(q.length<186){line(panel,x(q.length)+8,base-11,x(q.length)+8,base+260,c.neutral);text(panel,x(q.length)+20,base+30,'序列在第 '+q.length+' 次结束',12,c.muted);text(panel,800,base+145,'相同列距 · 未拉伸短序列',12,c.muted);}
  const marks=panel.append('g').selectAll('g').data(q,d=>d.event_id).join('g').attr('id',d=>'delegation-'+d.event_id).attr('class','delegation').attr('transform',d=>`translate(${x(d.queue_ordinal)},${base})`);
  // D3 creates direction-bearing endpoints and faint full handoffs.
  marks.filter(d=>d.actor!==d.target_agent).append('line').attr('class','handoff').attr('y1',d=>y(d.actor)).attr('y2',d=>y(d.target_agent)).attr('stroke',tone).attr('stroke-width',1).attr('opacity',.2);
  marks.filter(d=>d.actor!==d.target_agent).append('circle').attr('cy',d=>y(d.actor)).attr('r',2.7).attr('fill',c.bg).attr('stroke',tone).attr('stroke-width',1.2);
  marks.filter(d=>d.actor!==d.target_agent).append('circle').attr('cy',d=>y(d.target_agent)).attr('r',3.1).attr('fill',d=>d.target_agent===JOHN?c.accent:tone);
  marks.filter(d=>d.actor===d.target_agent).append('path').attr('transform',d=>`translate(0,${y(d.actor)})`).attr('d','M0 -4.5L4.5 0L0 4.5L-4.5 0Z').attr('fill',c.bg).attr('stroke',tone).attr('stroke-width',1.3);
  marks.filter(d=>d.target_agent===JOHN).append('rect').attr('x',-4.5).attr('y',y(JOHN)-5.5).attr('width',9).attr('height',11).attr('rx',1).attr('fill','none').attr('stroke',c.accent).attr('stroke-width',1.5);
  marks.append('rect').attr('x',-2.4).attr('y',d=>Math.min(y(d.actor),y(d.target_agent))-7).attr('width',4.8).attr('height',d=>Math.abs(y(d.actor)-y(d.target_agent))+14).attr('fill','transparent');
  bind(marks);
  const note=k===0?'John 接收序号：28、48、144、145、186；144 → 145 是接收后自委派。':'John 在第 '+q.length+' 次接收；本文件族此前没有匹配的 John 接收记录。';
  text(panel,left,base+286,note,12,c.ink);
  text(panel,left,base+309,((post.when-(origin?.when??q[0].when))/3600).toFixed(1)+' 小时：'+(origin?'创建':'首条观测委派')+'至发布  ·  横轴是委派序号，不是经过时间',12,c.muted);
  // Right detail column; shared semantic location, not false links to matrix endpoint.
  line(panel,1140,top+33,1140,base+320);
  const rx=1170;
  text(panel,rx,top+17,'发布附近 · −2 至 +2 秒',15,c.ink,600);
  text(panel,rx,top+40,post.local_time.slice(0,19).replace('T',' ')+' UTC−07:00',11,c.muted);
  const ex=scaleLinear().domain([-2,2]).range([rx+15,1540]), ey=top+96;
  line(panel,ex(-2),ey,ex(2),ey,c.neutral);
  const ending=[q.at(-1),...rr.filter(r=>r.relative_second>=-1)], captions=['委派','检查','发布','删 MD','删 TXT'];
  const end=panel.append('g').selectAll('g').data(ending,d=>d.event_id).join('g').attr('id',d=>'ending-'+d.event_id).attr('class','ending').attr('transform',d=>`translate(${ex(d.relative_second)},${ey})`);
  end.each(function(r,i){const g=select(this);g.append('rect').attr('x',-16).attr('y',-16).attr('width',32).attr('height',32).attr('fill','transparent');if(i===2)g.append('path').attr('d','M0 -8L8 0L0 8L-8 0Z').attr('fill',tone);else if(i>2)g.append('path').attr('d','M-5 -5L5 5M-5 5L5 -5').attr('stroke',tone).attr('stroke-width',2);else g.append('circle').attr('r',5).attr('fill',tone);text(g,0,-20,(r.relative_second>0?'+':'')+r.relative_second+'s',11,c.muted,400,'middle');text(g,0,30,captions[i],12,c.ink,400,'middle');text(g,0,48,'#'+r.event_id,10,c.muted,400,'middle')});bind(end);
  text(panel,rx,top+170,'末次交接：'+name(q.at(-1).actor)+' → John',12);
  line(panel,rx,top+186,1555,top+186);
  text(panel,rx,top+211,'内容对象：'+topic+'.txt',12,c.ink,600);
  text(panel,rx,top+232,'发布引用该文件；正文不可见。',12,c.muted);
  const source=rr.filter(r=>r.relative_second < -2&&r.action!=='queue_subordinate_task');
  if(source.length){const sg=panel.append('g').selectAll('g').data(source,d=>d.event_id).join('g').attr('id',d=>'origin-'+d.event_id);sg.each(function(r,i){const d=JSON.parse(r.raw_json).details;const yy=top+256+i*20;select(this).append('rect').attr('x',rx-3).attr('y',yy-13).attr('width',390).attr('height',19).attr('fill',c.quiet);text(select(this),rx,yy,(r.action==='create_file'?'创建 ':'读取 ')+d.target+' · #'+r.event_id,10.5,c.ink)});bind(sg)}else text(panel,rx,top+260,'创建与最初读取：未观测到。',12,c.muted);
  text(panel,rx,top+333,k===0?'笔记 → TXT 的转换未证实。':'记录不提供检查通过或批准结果。',11,c.muted);
  text(panel,rx,top+354,'删文件 ≠ 删帖；时间相邻 ≠ 因果。',11,c.muted);
  // A transparent full panel captures nearest-column interaction, no tiny hit targets required.
  const hit=panel.append('rect').attr('class','matrix-hit').attr('x',left-5).attr('y',base-10).attr('width',right-left+10).attr('height',272).attr('fill','transparent').style('cursor','crosshair').attr('tabindex',0).attr('role','group').attr('aria-label',topic+' 委派序列；左右键选择，Enter查看证据');
  const focus=panel.append('g').attr('class','focus-handoff').attr('pointer-events','none').style('display','none');
  let index=0;
  function highlight(r){if(!r){focus.style('display','none');return}activePanel=topic;index=r.queue_ordinal-1;focus.selectAll('*').remove();focus.style('display',null);const xx=x(r.queue_ordinal),ya=base+y(r.actor),yb=base+y(r.target_agent);focus.append('rect').attr('x',xx-6).attr('y',base-10).attr('width',12).attr('height',272).attr('fill',c.accent).attr('opacity',.08);if(ya!==yb)line(focus,xx,ya,xx,yb+(yb>ya?-5:5),c.accent,2).attr('marker-end','url(#direction-arrow)');else focus.append('circle').attr('cx',xx).attr('cy',ya).attr('r',8).attr('fill','none').attr('stroke',c.accent).attr('stroke-width',2);focus.selectAll('.dot').data([ya,yb]).join('circle').attr('class','dot').attr('cx',xx).attr('cy',d=>d).attr('r',4).attr('fill',c.bg).attr('stroke',c.accent).attr('stroke-width',2);tooltip(null,r);}
  hit.on('pointermove',ev=>{const [px]=pointer(ev,svg.node());const ordinal=Math.round(x.invert(px));highlight(q[ordinal-1])}).on('pointerleave',()=>{focus.style('display','none');select('#tip').property('hidden',true)}).on('click',ev=>{const [px]=pointer(ev,svg.node());const r=q[Math.round(x.invert(px))-1];if(r)show(r)}).on('focus',()=>highlight(q[index])).on('blur',()=>{focus.style('display','none');select('#tip').property('hidden',true)}).on('keydown',ev=>{if(ev.key==='ArrowRight'||ev.key==='ArrowLeft'){ev.preventDefault();index=Math.max(0,Math.min(q.length-1,index+(ev.key==='ArrowRight'?1:-1)));highlight(q[index])}else if(ev.key==='Enter'||ev.key===' '){ev.preventDefault();show(q[index])}});
 });
 line(svg,32,1452,1568,1452);text(svg,32,1476,'范围：252 条证据记录，含 235 次委派。精确文件引用、连续端点与时间邻近仅支持记录关联，不证明读取成功或完整因果。',12,c.muted);
 text(svg,32,1496,'技术：D3 selection 3.0.0 + D3 scale 4.0.3 · 本地打包，离线运行 · 每个标记可回到原始记录',11,c.muted);
}
function show(r){selected=r;select('#detail-title').text(label(r));select('#detail-direction').text(name(r.actor)+(r.target_agent?' → '+name(r.target_agent):''));select('#detail-meta').text(r.local_time+' · 原始 events['+r.source_index+'] · '+r.inclusion_basis);select('#raw').text(JSON.stringify(JSON.parse(r.raw_json),null,2)).attr('data-event-id',r.event_id);const next=rows.find(a=>a.topic===r.topic&&r.queue_ordinal>0&&a.queue_ordinal===r.queue_ordinal+1);select('#detail-next').text(next?'下一条匹配委派：'+name(next.actor)+' → '+name(next.target_agent)+'，间隔 '+(next.when-r.when)+' 秒（#'+next.event_id+'）。':'该证据不显示后续匹配委派。');selectAllSelection();}
function selectAllSelection(){select('#figure').selectAll('[data-row-id]').classed('selected',d=>selected&&d.event_id===selected.event_id)}
const tr=select('#tbody').selectAll('tr').data(rows,d=>d.event_id).join('tr');
tr.each(function(r){const g=select(this);g.append('td').text(r.topic);g.append('td').append('button').text('#'+r.event_id).on('click',()=>show(r));g.append('td').text(r.queue_ordinal||'—');g.append('td').text(r.local_time);g.append('td').text(r.action);g.append('td').text(r.source_index)});
select('#theme').on('change',ev=>{theme=ev.target.value;if(theme==='system')delete document.documentElement.dataset.theme;else document.documentElement.dataset.theme=theme;draw();selectAllSelection()});media.addEventListener('change',()=>{if(theme==='system')draw()});
window.__chart={rows,queues,agents,technology:'d3-selection@3.0.0 + d3-scale@4.0.3',show};
draw();
