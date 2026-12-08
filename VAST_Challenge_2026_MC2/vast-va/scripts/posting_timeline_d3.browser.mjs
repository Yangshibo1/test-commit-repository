// D3 timeline: shared real-time axis, one Agent per row, three stable chain colors.
import {select,pointer} from 'd3-selection';
import {scaleLinear,scalePoint} from 'd3-scale';
const rows=JSON.parse(document.querySelector('#dataset').textContent).sort((a,b)=>a.when-b.when||a.event_id-b.event_id);
const topics=['SwiftWren','HiddenOrca','MellowOtter'],john='Agent/person:john_windward';
const agents=[...new Set(rows.flatMap(r=>[r.actor,r.target_agent]).filter(Boolean))].filter(a=>a!==john).sort().concat(john);
const W=1600,H=1010,plot={l:190,r:1540,t:235,b:835};
const min=Math.min(...rows.map(r=>r.when)),max=Math.max(...rows.map(r=>r.when));
const full=[Math.floor((min-25200)/86400)*86400+25200,Math.ceil((max-25200)/86400)*86400+25200];
let domain=[...full],theme='system',selected=null,enabled=new Set(topics),active=null,keyboardIndex=0;
const local=t=>new Date((t-25200)*1000).toISOString().slice(0,19).replace('T',' ');
const name=s=>s.split(':').at(-1).replaceAll('_',' ').replace(/\b\w/g,c=>c.toUpperCase());
const x=scaleLinear().range([plot.l,plot.r]),y=scalePoint().domain(agents).range([plot.t,plot.b]);
const media=matchMedia('(prefers-color-scheme:dark)');
function colors(){const dark=theme==='dark'||(theme==='system'&&media.matches);return dark?{bg:'#191919',ink:'#efefef',muted:'#a8b2bd',grid:'#303943',soft:'#222831',neutral:'#8b99a8',palette:['#338ced','#e76624','#00a888']}:{bg:'#ffffff',ink:'#1b2938',muted:'#5d6d7e',grid:'#e8edf3',soft:'#f7f9fc',neutral:'#8493a5',palette:['#257de0','#f47230','#00b894']};}
const chainColor=t=>colors().palette[topics.indexOf(t)];
const text=(g,xx,yy,t,size=12,fill=colors().ink,weight=400,anchor='start')=>g.append('text').attr('x',xx).attr('y',yy).attr('font-size',size).attr('fill',fill).attr('font-weight',weight).attr('text-anchor',anchor).text(t);
const line=(g,x1,y1,x2,y2,stroke=colors().grid,w=1)=>g.append('line').attr('x1',x1).attr('x2',x2).attr('y1',y1).attr('y2',y2).attr('stroke',stroke).attr('stroke-width',w);
const visible=()=>rows.filter(r=>enabled.has(r.topic)&&r.when>=domain[0]&&r.when<=domain[1]);
const label=r=>r.topic+' · #'+r.event_id+' · '+local(r.when)+' · '+r.action;
function tip(r){select('#tip').text(label(r)+' · '+name(r.actor)+(r.target_agent?' → '+name(r.target_agent):'')).property('hidden',false);}
function show(r){selected=r;select('#detail-title').text(label(r));select('#detail-direction').text(name(r.actor)+(r.target_agent?' → '+name(r.target_agent):''));select('#detail-meta').text('UTC−07:00 · events['+r.source_index+'] · '+r.inclusion_basis);select('#raw').text(JSON.stringify(JSON.parse(r.raw_json),null,2)).attr('data-event-id',r.event_id);const next=rows.find(a=>a.topic===r.topic&&r.queue_ordinal>0&&a.queue_ordinal===r.queue_ordinal+1);select('#detail-next').text(next?'下一次匹配委派：'+local(next.when)+'，'+name(next.actor)+' → '+name(next.target_agent)+'；相隔 '+(next.when-r.when)+' 秒。':'正文和检查结果未记录；删除文件并非删除帖子。');highlight(r);}
function bind(g){g.attr('data-row-id',d=>d.__row_id).attr('tabindex',0).attr('role','button').attr('aria-label',label).style('cursor','pointer').on('pointerenter',(e,r)=>{tip(r);highlight(r)}).on('pointerleave',()=>{select('#tip').property('hidden',true);highlight(selected)}).on('focus',(e,r)=>{tip(r);highlight(r)}).on('blur',()=>select('#tip').property('hidden',true)).on('click',(e,r)=>{e.stopPropagation();show(r)}).on('keydown',(e,r)=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();show(r)}});}
function highlight(r){const g=select('#selection-layer');g.selectAll('*').remove();if(!r||r.when<domain[0]||r.when>domain[1]||!enabled.has(r.topic))return;const xx=x(r.when),yy=y(r.actor),c=chainColor(r.topic);line(g,xx,plot.t-14,xx,plot.b+14,colors().neutral).attr('stroke-dasharray','3 4');g.append('circle').attr('cx',xx).attr('cy',yy).attr('r',8).attr('fill',colors().bg).attr('stroke',c).attr('stroke-width',2.5);if(r.target_agent){const ty=y(r.target_agent);if(ty!==yy){line(g,xx,yy,xx,ty+(ty>yy?-6:6),c,2.5).attr('marker-end','url(#arrow-'+topics.indexOf(r.topic)+')');g.append('circle').attr('cx',xx).attr('cy',ty).attr('r',5).attr('fill',colors().bg).attr('stroke',c).attr('stroke-width',2);}else g.append('path').attr('d',`M${xx} ${yy}c22 -20 22 20 0 0`).attr('fill','none').attr('stroke',c).attr('stroke-width',2);} }
function updateInputs(){select('#start').property('value',local(domain[0]).replace(' ','T'));select('#end').property('value',local(domain[1]).replace(' ','T'));select('#window-label').text(local(domain[0])+' — '+local(domain[1])+' · UTC−07:00');}
function draw(){
 x.domain(domain);const c=colors();select('#figure').selectAll('*').remove();
 const svg=select('#figure').append('svg').attr('id','main-chart').attr('xmlns','http://www.w3.org/2000/svg').attr('viewBox',`0 0 ${W} ${H}`).attr('font-family','Arial, PingFang SC, Microsoft YaHei, sans-serif').attr('role','group').attr('aria-labelledby','chart-title chart-desc');
 svg.append('title').attr('id','chart-title').text('三条传递链路：真实时间与人员');svg.append('desc').attr('id','chart-desc').text('横轴为挑战本地时间，纵轴为人员Agent。三种颜色表示三个文件族；实心点为记录动作，空心端点为明确委派接收者。实线表示明确委派，点状水平线仅连接接收端点与该Agent下一次匹配动作，不证明任务成功执行。');
 svg.append('rect').attr('width',W).attr('height',H).attr('fill',c.bg);
 const defs=svg.append('defs');defs.append('clipPath').attr('id','plot-clip').append('rect').attr('x',plot.l-8).attr('y',plot.t-15).attr('width',plot.r-plot.l+16).attr('height',plot.b-plot.t+30);
 topics.forEach((t,i)=>defs.append('marker').attr('id','arrow-'+i).attr('viewBox','0 0 10 10').attr('refX',8).attr('refY',5).attr('markerWidth',4).attr('markerHeight',4).attr('orient','auto').append('path').attr('d','M0 0L10 5L0 10Z').attr('fill',c.palette[i]));
 text(svg,32,28,'MC2 / TIME × AGENT',11,c.muted,600);text(svg,32,66,'三条传递链路，放回同一条真实时间轴',29,c.ink,600);
 text(svg,32,96,'每个实心点是一条行为记录；同色线展示该文件族的明确委派与记录衔接。横向距离忠实表示时间。',14,c.muted);
 const legend=svg.append('g').selectAll('g').data(topics).join('g').attr('transform',(t,i)=>`translate(${32+i*400},124)`);
 legend.append('line').attr('x2',36).attr('y1',7).attr('y2',7).attr('stroke',chainColor).attr('stroke-width',2);
 legend.append('circle').attr('cx',18).attr('cy',7).attr('r',4).attr('fill',chainColor);
 legend.each(function(t){const g=select(this),q=rows.filter(r=>r.topic===t&&r.queue_ordinal>0);text(g,48,12,t+' · '+q.length+' 次委派',14,c.ink,600);});
 text(svg,32,167,'● 记录动作    ○ 委派接收端点（不是新增行为）    ◆ 发布    × 删文件',12,c.muted);
 text(svg,32,189,'实线箭头：记录中的明确交接；点状水平线：同一 Agent 的下一条匹配动作，间隔不是传输耗时。',12,c.muted);
 const dy=domain[1]-domain[0],step=dy>4*86400?86400:dy>86400?21600:dy>14400?3600:dy>3600?900:dy>600?120:dy>120?30:dy>25?5:1;
 const ticks=[];for(let t=Math.ceil((domain[0]-25200)/step)*step+25200;t<=domain[1];t+=step)ticks.push(t);
 svg.append('rect').attr('x',plot.l-9).attr('y',y(john)-12).attr('width',plot.r-plot.l+18).attr('height',24).attr('fill',c.soft);
 svg.selectAll('.row-rule').data(agents).join('line').attr('class','row-rule').attr('x1',plot.l).attr('x2',plot.r).attr('y1',y).attr('y2',y).attr('stroke',c.grid);
 svg.selectAll('.person-label').data(agents).join('text').attr('class','person-label').attr('x',plot.l-16).attr('y',a=>y(a)+4).attr('text-anchor','end').attr('font-size',12).attr('fill',a=>a===john?c.ink:c.muted).attr('font-weight',a=>a===john?700:400).text(name);
 svg.selectAll('.time-grid').data(ticks).join('line').attr('class','time-grid').attr('x1',x).attr('x2',x).attr('y1',plot.t-12).attr('y2',plot.b+15).attr('stroke',c.grid);
 svg.selectAll('.time-tick').data(ticks).join('text').attr('class','time-tick').attr('x',x).attr('y',plot.b+40).attr('text-anchor','middle').attr('font-size',11).attr('fill',c.muted).text(t=>dy>4*86400?local(t).slice(5,10):dy>86400?local(t).slice(5,16):local(t).slice(11));
 text(svg,plot.r,plot.b+67,'真实时间 · UTC−07:00',12,c.muted,400,'end');
 // Each transfer remains at its recorded timestamp. Horizontal waiting segments never invent reception times.
 const area=svg.append('g').attr('clip-path','url(#plot-clip)');
 for(const topic of topics){if(!enabled.has(topic))continue;const rr=rows.filter(r=>r.topic===topic),q=rr.filter(r=>r.queue_ordinal>0),col=chainColor(topic);
  const links=[];for(let i=0;i<rr.length-1;i++){const a=rr[i],b=rr[i+1],endpoint=a.target_agent||a.actor;if(endpoint===b.actor)links.push({a,b,actor:endpoint});}
  area.append('g').selectAll('line').data(links).join('line').attr('class','continuation').attr('x1',d=>x(d.a.when)).attr('x2',d=>x(d.b.when)).attr('y1',d=>y(d.actor)).attr('y2',d=>y(d.actor)).attr('stroke',col).attr('stroke-width',1.5).attr('stroke-dasharray','2 3').attr('opacity',.65);
  const edges=area.append('g').selectAll('g').data(q,d=>d.event_id).join('g').attr('class','transfer').attr('id',d=>'transfer-'+d.event_id);
  edges.filter(d=>d.actor!==d.target_agent).append('line').attr('x1',d=>x(d.when)).attr('x2',d=>x(d.when)).attr('y1',d=>y(d.actor)).attr('y2',d=>y(d.target_agent)+(y(d.target_agent)>y(d.actor)?-5:5)).attr('stroke',col).attr('stroke-width',1.25).attr('opacity',.65).attr('marker-end','url(#arrow-'+topics.indexOf(topic)+')');
  edges.filter(d=>d.actor===d.target_agent).append('path').attr('d',d=>`M${x(d.when)} ${y(d.actor)}c14 -16 14 16 0 0`).attr('fill','none').attr('stroke',col).attr('stroke-width',1.5);
  edges.append('circle').attr('cx',d=>x(d.when)).attr('cy',d=>y(d.target_agent)).attr('r',3.4).attr('fill',c.bg).attr('stroke',col).attr('stroke-width',1.5);
  bind(edges);
  const marks=area.append('g').selectAll('g').data(rr.filter(r=>r.when>=domain[0]&&r.when<=domain[1]),d=>d.event_id).join('g').attr('class','action').attr('id',d=>'action-'+d.event_id).attr('transform',d=>`translate(${x(d.when)},${y(d.actor)})`);
  marks.append('rect').attr('x',-9).attr('y',-10).attr('width',18).attr('height',20).attr('fill','transparent');
  marks.each(function(r){const g=select(this);if(r.action==='saidit_post')g.append('path').attr('d','M0 -8L8 0L0 8L-8 0Z').attr('fill',col).attr('stroke',c.bg).attr('stroke-width',1.5);else if(r.action==='delete_file')g.append('path').attr('d','M-5 -5L5 5M-5 5L5 -5').attr('stroke',col).attr('stroke-width',2);else g.append('circle').attr('r',4).attr('fill',col).attr('stroke',c.bg).attr('stroke-width',1.2)});bind(marks);
  // Direct labels stay in neutral text; a chain-colored mark carries identity.
  const post=rr.find(r=>r.action==='saidit_post');if(post.when>=domain[0]&&post.when<=domain[1]){const anchor=x(post.when)>1350?'end':'start',xx=x(post.when)+(anchor==='end'?-10:10),offset=topic==='HiddenOrca'?-27:topic==='MellowOtter'?31:-27;text(svg,xx,y(john)+offset,topic+' 发布',12,c.ink,600,anchor);}
 }
 svg.append('g').attr('id','selection-layer').attr('clip-path','url(#plot-clip)').attr('pointer-events','none');
 text(svg,32,940,'阅读提示：全程跨约 9 天，秒级动作在总览中会重叠；使用上方时间窗口或“发布 ±5 秒”放大，不挪动真实时间。',13,c.muted);
 text(svg,32,965,'图中人员均指 Agent；没有独立接收行为记录的空心端点，不能被当成一次读取成功或新增行为。',12,c.muted);
 text(svg,32,987,'范围：252 条冻结证据记录。文件名匹配与相邻记录不证明完整因果；正文与检查结果未知。',12,c.muted);
 // Nearest-point hit testing on the plot, preserving exact coordinates and all coincident records.
 svg.on('pointermove',ev=>{if(ev.target.closest('[data-row-id]'))return;const [px,py]=pointer(ev,svg.node());if(px<plot.l||px>plot.r||py<plot.t-15||py>plot.b+15){select('#tip').property('hidden',true);return;}const candidates=visible().map(r=>({r,d:Math.hypot(x(r.when)-px,y(r.actor)-py)})).sort((a,b)=>a.d-b.d);active=candidates[0]?.d<24?candidates[0].r:null;if(active){tip(active);highlight(active);}else{select('#tip').property('hidden',true);highlight(selected)}}).on('click',ev=>{if(!ev.target.closest('[data-row-id]')&&active)show(active)});
 select('#visible-count').text(visible().length+' / '+rows.length+' 条行为记录在当前窗口内');updateInputs();table();highlight(selected);
}
function table(){const tr=select('#tbody').selectAll('tr').data(visible(),r=>r.event_id).join('tr');tr.selectAll('*').remove();tr.each(function(r){const g=select(this);g.append('td').text(r.topic);g.append('td').append('button').text('#'+r.event_id).on('click',()=>show(r));g.append('td').text(local(r.when));g.append('td').text(name(r.actor));g.append('td').text(r.target_agent?name(r.target_agent):'—');g.append('td').text(r.action)});}
select('#theme').on('change',ev=>{theme=ev.target.value;if(theme==='system')delete document.documentElement.dataset.theme;else document.documentElement.dataset.theme=theme;draw()});media.addEventListener('change',()=>{if(theme==='system')draw()});
select('#apply').on('click',()=>{const a=Date.parse(select('#start').property('value')+'-07:00')/1000,b=Date.parse(select('#end').property('value')+'-07:00')/1000;if(!Number.isFinite(a)||!Number.isFinite(b)||b<=a){select('#error').text('结束时间必须晚于开始时间。');return}select('#error').text('');domain=[a,b];draw()});
select('#reset').on('click',()=>{domain=[...full];draw()});
select('#zoom-in').on('click',()=>{const mid=(domain[0]+domain[1])/2,span=(domain[1]-domain[0])/4;domain=[mid-span,mid+span];draw()});
select('#zoom-out').on('click',()=>{const mid=(domain[0]+domain[1])/2,span=domain[1]-domain[0];domain=[mid-span,mid+span];draw()});
for(const dir of [-1,1])select(dir<0?'#pan-left':'#pan-right').on('click',()=>{const dt=(domain[1]-domain[0])*dir*.6;domain=domain.map(t=>t+dt);draw()});
select('#post-focus').on('change',ev=>{if(!ev.target.value)return;const r=rows.find(a=>a.topic===ev.target.value&&a.action==='saidit_post');domain=[r.when-5,r.when+5];draw()});
select('#chain-controls').selectAll('label').data(topics).join('label').each(function(t){const g=select(this);g.append('input').attr('type','checkbox').attr('checked',true).attr('value',t).on('change',ev=>{if(ev.target.checked)enabled.add(t);else enabled.delete(t);draw()});g.append('span').text(t)});
select('#figure').attr('tabindex',0).on('keydown',ev=>{if(ev.target!==select('#figure').node())return;const v=visible();if(!v.length)return;if(ev.key==='ArrowRight'||ev.key==='ArrowLeft'){ev.preventDefault();keyboardIndex=Math.max(0,Math.min(v.length-1,keyboardIndex+(ev.key==='ArrowRight'?1:-1)));show(v[keyboardIndex])}else if(ev.key==='Enter'){ev.preventDefault();show(v[keyboardIndex])}});
window.__chart={rows,agents,x,y,getDomain:()=>domain,show,technology:'D3 real-time agent timeline',getEnabled:()=>[...enabled]};
draw();
