// Department-layer adaptation of the user-supplied AAVA figure; oblique 3D projection in SVG, not functional-stage reconstruction.
import {select,pointer} from 'd3-selection';
import {scaleLinear,scalePoint} from 'd3-scale';
const rows=JSON.parse(document.querySelector('#dataset').textContent).sort((a,b)=>a.when-b.when||a.event_id-b.event_id);
const org=JSON.parse(document.querySelector('#organization').textContent),departments=org.departments;
const topics=['SwiftWren','HiddenOrca','MellowOtter'];
const affiliation=a=>org.people[a];
const rank=new Map(departments.map((d,i)=>[d.key,i]));
const agents=[...new Set(rows.flatMap(r=>[r.actor,r.target_agent]).filter(Boolean))].sort((a,b)=>rank.get(affiliation(a).department_key)-rank.get(affiliation(b).department_key)||affiliation(a).name.localeCompare(affiliation(b).name,'en'));
const groups=departments.map((d,i)=>({...d,index:i,members:agents.filter(a=>affiliation(a).department_key===d.key)}));
// The offline explorer reuses the exact data/edge engine; archived layout remains the default.
const explorer=window.__chainExplorer===true;
const polished=window.__departmentPolish===true;
const compact=explorer||polished;
const W=1840,H=compact?1060:1330,box=compact?{l:polished?260:320,r:1450,t:180,b:900}:{l:320,r:1450,t:440,b:1090};
const x=scaleLinear().range([box.l,box.r]),y=scalePoint().domain(agents).range([box.t,box.b]);
const min=Math.min(...rows.map(r=>r.when)),max=Math.max(...rows.map(r=>r.when));
const full=[Math.floor((min-25200)/86400)*86400+25200,Math.ceil((max-25200)/86400)*86400+25200];
let domain=[...full],depth=52,mode='layers',theme='system',monochrome=false,selected=null,focusedDepartment='',crossOnly=false,enabled=new Set(topics);
const media=matchMedia('(prefers-color-scheme: dark)');
const local=t=>new Date((t-25200)*1000).toISOString().slice(0,19).replace('T',' ');
function colors(){const dark=theme==='dark'||(theme==='system'&&media.matches);return dark?{dark,bg:'#191919',ink:'#efefef',muted:'#a8b2bd',grid:'#303943',edge:'#718293',soft:'#222831',palette:['#338ced','#e76624','#00a888']}:{dark,bg:'#ffffff',ink:'#1b2938',muted:'#5d6d7e',grid:'#e8edf3',edge:'#8493a5',soft:'#f7f9fc',palette:['#257de0','#f47230','#00b894']};}
const chainColor=t=>monochrome?colors().ink:colors().palette[topics.indexOf(t)];
const dash=t=>['','9 4','2 4'][topics.indexOf(t)];
const deptColor=a=>{const d=departments[rank.get(affiliation(a).department_key)];return monochrome?colors().ink:colors().dark?d.dark:d.light;};
const shift=i=>mode==='flat'?[0,0]:[i*depth,-i*depth*.32];
const project=(time,actor)=>{const [dx,dy]=shift(rank.get(affiliation(actor).department_key));return [x(time)+dx,y(actor)+dy];};
const visible=()=>rows.filter(r=>enabled.has(r.topic)&&r.when>=domain[0]&&r.when<=domain[1]);
const paths=[];
for(const topic of topics){const rr=rows.filter(r=>r.topic===topic);for(let i=0;i<rr.length-1;i++){const a=rr[i],b=rr[i+1];let kind;if(a.target_agent===b.actor)kind='delegation';else if(!a.target_agent&&a.actor===b.actor)kind='sequence';if(kind)paths.push({a,b,topic,kind,cross:affiliation(a.actor).department_key!==affiliation(b.actor).department_key});}}
const shownLinks=()=>paths.filter(p=>enabled.has(p.topic)&&(!crossOnly||p.cross)&&p.b.when>=domain[0]&&p.a.when<=domain[1]);
const clippedEndpoints=p=>{
 const a=project(p.a.when,p.a.actor),b=project(p.b.when,p.b.actor),dt=p.b.when-p.a.when;
 if(!dt)return [a,b];
 const lo=Math.max(0,(domain[0]-p.a.when)/dt),hi=Math.min(1,(domain[1]-p.a.when)/dt);
 const lerp=t=>[a[0]+(b[0]-a[0])*t,a[1]+(b[1]-a[1])*t];return [lerp(lo),lerp(hi)];
};
const incident=p=>!focusedDepartment||[p.a.actor,p.b.actor].some(a=>affiliation(a).department_key===focusedDepartment);
const label=r=>`${r.topic} · #${r.event_id} · ${local(r.when)} · ${affiliation(r.actor).name} · ${affiliation(r.actor).department} · ${r.action}`;
const text=(g,xx,yy,s,size=12,ink=colors().ink,weight=400,anchor='start')=>g.append('text').attr('x',xx).attr('y',yy).attr('font-size',size).attr('fill',ink).attr('font-weight',weight).attr('text-anchor',anchor).text(s);
const line=(g,a,b,stroke=colors().grid,width=1)=>g.append('line').attr('x1',a[0]).attr('y1',a[1]).attr('x2',b[0]).attr('y2',b[1]).attr('stroke',stroke).attr('stroke-width',width);
function tip(r){select('#tip').text(label(r)+(r.target_agent?' → '+affiliation(r.target_agent).name:'')).property('hidden',false);}
function show(r){selected=r;select('#detail-title').text(`${r.topic} · #${r.event_id} · ${r.action}`);select('#detail-direction').text(affiliation(r.actor).name+(r.target_agent?' → '+affiliation(r.target_agent).name:''));select('#detail-meta').text(`${local(r.when)} UTC−07:00 · ${affiliation(r.actor).company} / ${affiliation(r.actor).department} · events[${r.source_index}] · ${r.inclusion_basis}`);select('#detail-org').text(affiliation(r.actor).source_ref);select('#raw').text(JSON.stringify(JSON.parse(r.raw_json),null,2)).attr('data-event-id',r.event_id);const p=paths.find(p=>p.a.event_id===r.event_id);select('#detail-next').text(p?`下一条端点匹配记录 #${p.b.event_id} · ${p.cross?'跨部门':'同部门'} · 相隔 ${p.b.when-r.when} 秒；不是已测得的传输耗时。`:'没有可连接的下一条匹配行为；原始委派目标仍保留。');highlight(r);if(explorer){select('#evidence').property('hidden',false);updateExplorerSelection();}}
function updateExplorerSelection(){
 const present=selected&&visible().includes(selected);
 select('#selection-notice').text(!visible().length?'当前没有行为点。请勾选至少一条链路，或恢复完整时间。':selected?(present?`已选择 #${selected.event_id} · ${affiliation(selected.actor).name}`:`已选记录 #${selected.event_id} 不在当前筛选范围，证据面板已关闭。`):'');
 if(selected&&!present)select('#evidence').property('hidden',true);
 select('#tbody').selectAll('tr').attr('aria-selected',r=>r===selected?'true':'false');
}
function updateExplorerLegend(){
 const c=colors();
 const legend=select('#department-legend').selectAll('span.department-key').data(groups).join('span').attr('class','department-key');
 legend.selectAll('*').remove();
 legend.append('i').style('--dept',d=>monochrome?c.ink:c.dark?d.dark:d.light);
 legend.append('span').text(d=>d.label);
 select('#chain-controls').selectAll('label').attr('class','chain-option').each(function(t){
  const g=select(this);g.selectAll('span,svg').remove();
  g.append('svg').attr('viewBox','0 0 32 12').attr('aria-hidden','true').append('line').attr('x1',0).attr('x2',32).attr('y1',6).attr('y2',6).attr('stroke',chainColor(t)).attr('stroke-width',2).attr('stroke-dasharray',dash(t));
  const detail=g.append('span');detail.append('strong').text(t);detail.append('small').text(`${rows.filter(r=>r.topic===t).length} 条行为`);
 });
 select('#range-label').text(`${local(domain[0])} — ${local(domain[1])} / UTC−07:00`);
 select('#view-note').text(mode==='flat'?'平面视图：所有人员共享同一屏幕时间轴。':'分层表示部门；平面展开可核对时间。');
 select('#depth').property('disabled',mode==='flat');
 select('#table-count').text(`${visible().length} 条记录`);
}
function highlight(r){const g=select('#selection-layer');g.selectAll('*').remove();if(!r||!visible().includes(r))return;const c=colors(),[px,py]=project(r.when,r.actor),[dx,dy]=shift(rank.get(affiliation(r.actor).department_key));line(g,[px,box.t+dy-12],[px,box.b+dy+12],c.edge).attr('stroke-dasharray','3 4');line(g,[x(r.when),box.b+48],[x(r.when)+dx,box.b+48+dy],c.edge);for(const p of shownLinks().filter(p=>p.a.event_id===r.event_id||p.b.event_id===r.event_id)){const [a,b]=clippedEndpoints(p);line(g,a,b,chainColor(p.topic),3).attr('stroke-dasharray',dash(p.topic));}g.append('circle').attr('cx',px).attr('cy',py).attr('r',9).attr('fill','none').attr('stroke',c.ink).attr('stroke-width',2);}
function bind(marks){marks.attr('data-row-id',r=>r.__row_id).attr('tabindex',0).attr('role','button').attr('aria-label',label).style('cursor','pointer').on('pointerenter',(e,r)=>{tip(r);highlight(r);}).on('pointerleave',()=>{select('#tip').property('hidden',true);highlight(selected);}).on('focus',(e,r)=>{tip(r);highlight(r);}).on('blur',()=>select('#tip').property('hidden',true)).on('click',(e,r)=>{e.stopPropagation();show(r);}).on('keydown',(e,r)=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();show(r);}});}
function draw(){
 x.domain(domain);const c=colors();select('#figure').selectAll('*').remove();
 const svg=select('#figure').append('svg').attr('id','main-chart').attr('xmlns','http://www.w3.org/2000/svg').attr('viewBox',`0 0 ${W} ${H}`).attr('font-family','Arial, PingFang SC, Microsoft YaHei, sans-serif').attr('role','group').attr('aria-labelledby','chart-title chart-desc');
 svg.append('title').attr('id','chart-title').text('部门分层：追踪跨部门传递');svg.append('desc').attr('id','chart-desc').text('时间、组织参与者与部门的斜投影。每部门一个平面，跨部门连线跨越平面。与 AAVA 的功能阶段层不同；无虚构接收点。可切换平面视图。');
 svg.append('rect').attr('width',W).attr('height',H).attr('fill',c.bg);
 const defs=svg.append('defs');topics.forEach((t,i)=>defs.append('marker').attr('id','arrow-'+i).attr('viewBox','0 0 10 10').attr('refX',9).attr('refY',5).attr('markerWidth',4).attr('markerHeight',4).attr('orient','auto').append('path').attr('d','M0 0L10 5L0 10Z').attr('fill',chainColor(t)));
 if(!compact){text(svg,32,30,'MC2 / DEPARTMENT LAYERS',11,c.muted,600);text(svg,32,70,'部门分层，追踪跨部门的行为衔接',30,c.ink,600);
 text(svg,32,100,'借鉴 AAVA 的空间分层；本图深度＝部门（不是原图的功能阶段）。横向＝真实时间，纵向＝人员。',14,c.muted);
 const lg=svg.append('g').selectAll('g').data(topics).join('g').attr('transform',(t,i)=>`translate(${32+i*570},130)`);
 lg.append('line').attr('x2',42).attr('y1',0).attr('y2',0).attr('stroke',chainColor).attr('stroke-width',2).attr('stroke-dasharray',dash);
 lg.each(function(t){const pp=paths.filter(p=>p.topic===t),cross=pp.filter(p=>p.cross).length;text(select(this),54,4,`${t} · ${cross} 条跨部门 / ${pp.length} 条衔接线`,13,c.ink,600);});
 const dl=svg.append('g').selectAll('g').data(groups).join('g').attr('class','dept-legend').attr('transform',(d,i)=>`translate(${32+(i%3)*570},${174+Math.floor(i/3)*28})`);
 dl.append('rect').attr('width',11).attr('height',11).attr('y',-9).attr('rx',2).attr('fill',d=>monochrome?c.ink:c.dark?d.dark:d.light);
 dl.each(function(d){text(select(this),20,0,`${d.label} · ${d.members.length} 人`,12,c.ink);});
 text(svg,32,237,'● 行为   ◆ 发布   × 删文件     线色＋线型＝三条链路；点色＝部门。强调跨部门连线，不添加接收端点。',12,c.muted);
 text(svg,32,261,'每个部门层共享同一套时间刻度；屏幕横坐标包含深度偏移，可切换“平面展开”核对时间。',12,c.muted);}
 if(compact)updateExplorerLegend();
 const span=domain[1]-domain[0],step=span>4*86400?86400:span>86400?21600:span>14400?3600:span>3600?900:span>600?120:span>120?30:span>25?5:1;
 const ticks=[];for(let t=Math.ceil((domain[0]-25200)/step)*step+25200;t<=domain[1];t+=step)ticks.push(t);
 // Wireframe planes are depth context, not six duplicated datasets. Draw far-to-near.
 const frame=svg.append('g').attr('class','planes');
 for(const d of [...groups].reverse()){
  const [dx,dy]=shift(d.index),a=[box.l+dx,box.t-15+dy],b=[box.r+dx,box.t-15+dy],cc=[box.r+dx,box.b+16+dy],dd=[box.l+dx,box.b+16+dy];
  if(mode==='layers')frame.append('path').attr('class','department-plane').attr('data-department',d.key).attr('d',`M${a}L${b}L${cc}L${dd}Z`).attr('fill','none').attr('stroke',c.edge).attr('stroke-opacity',focusedDepartment===d.key?.65:.18).attr('stroke-width',1);
  const low=y(d.members[0])-13+dy,high=y(d.members.at(-1))+13+dy;
  line(frame,[box.l+dx-4,low],[box.l+dx-4,high],monochrome?c.ink:c.dark?d.dark:d.light,3).attr('class','department-bracket');
  if(mode==='layers'){text(frame,box.l+dx+10,box.t-26+dy,`${d.index+1} / ${d.label}`,12,c.ink,600);}
  for(const actor of d.members){const yy=y(actor)+dy;line(frame,[box.l+dx,yy],[box.r+dx,yy],c.grid);text(frame,box.l+dx-17,yy+4,affiliation(actor).name,compact?15:12,c.ink,actor==='Agent/person:john_windward'?700:400,'end').attr('class','person-label');}
  for(const t of ticks)line(frame,[x(t)+dx,low],[x(t)+dx,high],c.grid);
 }
 if(mode==='flat'){for(const d of groups)text(svg,box.r+22,y(d.members[0])+4,d.label,12,c.ink,600);}
 const maxShift=shift(5);for(const t of ticks){line(svg,[x(t),box.b+48],[x(t)+maxShift[0],box.b+48+maxShift[1]],c.grid);text(svg,x(t),box.b+75,span>4*86400?local(t).slice(5,10):span>86400?local(t).slice(5,16):local(t).slice(11),11,c.muted,400,'middle');}
 text(svg,box.r,box.b+102,'共享真实时间 / UTC−07:00',12,c.muted,400,'end');
 // All curves/lines precede the single action mark layer so near and far nodes remain visible.
 const links=svg.append('g').attr('class','links').selectAll('line').data(shownLinks()).join('line').attr('class',p=>'sequence-link '+(p.cross?'cross-department':'same-department')).attr('data-source-event',p=>p.a.event_id).attr('data-target-event',p=>p.b.event_id).attr('x1',p=>clippedEndpoints(p)[0][0]).attr('y1',p=>clippedEndpoints(p)[0][1]).attr('x2',p=>clippedEndpoints(p)[1][0]).attr('y2',p=>clippedEndpoints(p)[1][1]).attr('stroke',p=>chainColor(p.topic)).attr('stroke-width',p=>p.cross?2:1.2).attr('stroke-dasharray',p=>dash(p.topic)).attr('opacity',p=>!incident(p)?.06:p.cross?.68:.18).attr('marker-end',p=>p.b.when<=domain[1]?'url(#arrow-'+topics.indexOf(p.topic)+')':null);
 const marks=svg.append('g').attr('class','marks').selectAll('g').data(visible(),r=>r.event_id).join('g').attr('class','action').attr('id',r=>'action-'+r.event_id).attr('data-department',r=>affiliation(r.actor).department_key).attr('data-topic',r=>r.topic).attr('transform',r=>`translate(${project(r.when,r.actor).join(',')})`).attr('opacity',r=>focusedDepartment&&affiliation(r.actor).department_key!==focusedDepartment?.3:1);
 marks.append('rect').attr('x',-12).attr('y',-12).attr('width',24).attr('height',24).attr('fill','transparent');
 marks.each(function(r){const g=select(this),fill=deptColor(r.actor);if(r.action==='saidit_post')g.append('path').attr('class','node-mark').attr('d','M0 -8L8 0L0 8L-8 0Z').attr('fill',fill).attr('stroke',c.bg).attr('stroke-width',2);else if(r.action==='delete_file'){g.append('path').attr('d','M-5 -5L5 5M-5 5L5 -5').attr('stroke',c.bg).attr('stroke-width',6);g.append('path').attr('class','node-mark').attr('d','M-5 -5L5 5M-5 5L5 -5').attr('stroke',fill).attr('stroke-width',2);}else g.append('circle').attr('class','node-mark').attr('r',4.5).attr('fill',fill).attr('stroke',c.bg).attr('stroke-width',2);});bind(marks);
 for(const topic of topics){const r=rows.find(r=>r.topic===topic&&r.action==='saidit_post');if(!visible().includes(r))continue;const [px,py]=project(r.when,r.actor),end=px>1480;text(svg,px+(end?-12:12),py+(topic==='MellowOtter'?32:-23),topic+' 发布',12,c.ink,600,end?'end':'start');}
 svg.append('g').attr('id','selection-layer').attr('pointer-events','none');
 if(!compact){text(svg,32,1236,'读图：跨层＝不同部门；层内＝同部门。层间距只是布局参数，没有数量或等级含义。',13,c.muted);
 text(svg,32,1262,'线连接显式目标匹配的相邻行为（含同人连续行为）；不是完整因果链，也不是已测得的传输耗时。',12,c.muted);
 text(svg,32,1288,'252 条选定行为 / 19 人 / 6 部门；组织归属为快照。多日总览存在秒级重叠，请用“发布 ±5 秒”或自定时间窗口。',12,c.muted);}
 svg.on('pointermove',e=>{if(e.target.closest('[data-row-id]'))return;const [px,py]=pointer(e,svg.node()),nearest=visible().map(r=>{const p=project(r.when,r.actor);return {r,d:Math.hypot(px-p[0],py-p[1])};}).sort((a,b)=>a.d-b.d)[0];if(nearest?.d<22){tip(nearest.r);highlight(nearest.r);}else{select('#tip').property('hidden',true);highlight(selected);}}).on('pointerleave',()=>{select('#tip').property('hidden',true);highlight(selected);});
 select('#visible-count').text(`${visible().length} / ${rows.length} 条行为`);select('#link-count').text(`${shownLinks().filter(p=>p.cross).length} 条跨部门 / ${shownLinks().length} 条衔接线（当前窗口）`);
 select('#start').property('value',local(domain[0]).replace(' ','T'));select('#end').property('value',local(domain[1]).replace(' ','T'));table();highlight(selected);if(explorer)updateExplorerSelection();
}
function table(){const tr=select('#tbody').selectAll('tr').data(visible(),r=>r.event_id).join('tr');tr.selectAll('*').remove();tr.each(function(r){const g=select(this);g.append('td').text(r.topic);g.append('td').append('button').text('#'+r.event_id).on('click',()=>show(r));for(const v of [local(r.when),affiliation(r.actor).name,affiliation(r.actor).department,r.target_agent?affiliation(r.target_agent).name:'—',r.action])g.append('td').text(v);});}
select('#chain-controls').selectAll('label').data(topics).join('label').each(function(t){const g=select(this);g.append('input').attr('type','checkbox').attr('checked',true).attr('value',t).on('change',e=>{e.target.checked?enabled.add(t):enabled.delete(t);draw();});g.append('span').text(t);});
select('#department-focus').selectAll('option.department').data(groups).join('option').attr('class','department').attr('value',d=>d.key).text(d=>d.label);
select('#department-focus').on('change',e=>{focusedDepartment=e.target.value;draw();});select('#cross-only').on('change',e=>{crossOnly=e.target.checked;draw();});
select('#view').on('change',e=>{mode=e.target.value;draw();});select('#depth').on('input',e=>{depth=+e.target.value;select('#depth-value').text(depth);draw();});
select('#theme').on('change',e=>{theme=e.target.value;if(theme==='system')delete document.documentElement.dataset.theme;else document.documentElement.dataset.theme=theme;draw();});media.addEventListener('change',()=>{if(theme==='system')draw();});
select('#monochrome').on('change',e=>{monochrome=e.target.checked;draw();});
select('#reset').on('click',()=>{domain=[...full];select('#post-focus').property('value','');draw();});
select('#post-focus').on('change',e=>{if(!e.target.value)return;const r=rows.find(r=>r.topic===e.target.value&&r.action==='saidit_post');domain=[r.when-5,r.when+5];draw();});
select('#zoom-in').on('click',()=>{if(domain[1]-domain[0]<=2)return;const mid=(domain[0]+domain[1])/2,quarter=(domain[1]-domain[0])/4;domain=[mid-quarter,mid+quarter];draw();});
select('#zoom-out').on('click',()=>{const mid=(domain[0]+domain[1])/2,span=domain[1]-domain[0];domain=[mid-span,mid+span];draw();});
select('#apply').on('click',()=>{const a=Date.parse(select('#start').property('value')+'-07:00')/1000,b=Date.parse(select('#end').property('value')+'-07:00')/1000;if(!Number.isFinite(a)||!Number.isFinite(b)||b<=a){select('#error').text('结束时间必须晚于开始时间。');return;}select('#error').text('');domain=[a,b];draw();});
let keyboardIndex=0;select('#figure').attr('tabindex',0).on('keydown',e=>{if(e.target!==select('#figure').node())return;const v=visible();if(!v.length)return;if(e.key==='ArrowRight'||e.key==='ArrowLeft'){e.preventDefault();keyboardIndex=Math.max(0,Math.min(v.length-1,keyboardIndex+(e.key==='ArrowRight'?1:-1)));show(v[keyboardIndex]);}});
window.__chart={rows,agents,groups,paths,organization:org,x,y,project,shift,deptColor,affiliation,visible,shownLinks,clippedEndpoints,getDomain:()=>domain,getMode:()=>mode,show,technology:'D3 oblique department layers (SVG)'};
draw();
