// One recorded action, one mark. Explicit-target links end at the next matching action, not a synthetic receiving point.
import {select,pointer} from 'd3-selection';
import {scaleLinear,scalePoint} from 'd3-scale';
const rows=JSON.parse(document.querySelector('#dataset').textContent).sort((a,b)=>a.when-b.when||a.event_id-b.event_id);
const org=JSON.parse(document.querySelector('#organization').textContent);
const topics=['SwiftWren','HiddenOrca','MellowOtter'],john='Agent/person:john_windward';
const affiliation=a=>org.people[a]||{company:'未知',department:'未知',department_key:'unknown'};
const departments=org.departments;
const departmentOrder=new Map(departments.map((d,i)=>[d.key,i]));
const agents=[...new Set(rows.flatMap(r=>[r.actor,r.target_agent]).filter(Boolean))].sort((a,b)=>(departmentOrder.get(affiliation(a).department_key)??departments.length)-(departmentOrder.get(affiliation(b).department_key)??departments.length)||(org.people[a]?.name??a).localeCompare(org.people[b]?.name??b,'en'));
const departmentGroups=departments.map(d=>({...d,members:agents.filter(a=>affiliation(a).department_key===d.key)})).filter(d=>d.members.length);
const deptCode=a=>({executive_suite:'EXE',products:'PRO',human_resources:'HR',legal:'LEG',information_technologies:'IT',customer_support:'CS'}[affiliation(a).department_key.split(':').at(-1)]||'?');
const W=1680,H=1150,plot={l:280,r:1620,t:345,b:955};
const min=Math.min(...rows.map(r=>r.when)),max=Math.max(...rows.map(r=>r.when));
const full=[Math.floor((min-25200)/86400)*86400+25200,Math.ceil((max-25200)/86400)*86400+25200];
let domain=[...full],theme='system',selected=null,enabled=new Set(topics),active=null,keyboardIndex=0,monochrome=false;
const local=t=>new Date((t-25200)*1000).toISOString().slice(0,19).replace('T',' ');
const name=s=>s.split(':').at(-1).replaceAll('_',' ').replace(/\b\w/g,c=>c.toUpperCase());
const x=scaleLinear().range([plot.l,plot.r]),y=scalePoint().domain(agents).range([plot.t,plot.b]);
const media=matchMedia('(prefers-color-scheme:dark)');
function colors(){return theme==='dark'||(theme==='system'&&media.matches)?{bg:'#191919',ink:'#efefef',muted:'#a8b2bd',grid:'#303943',soft:'#222831',neutral:'#8b99a8',palette:['#338ced','#e76624','#00a888'],dark:true}:{bg:'#ffffff',ink:'#1b2938',muted:'#5d6d7e',grid:'#e8edf3',soft:'#f7f9fc',neutral:'#8493a5',palette:['#257de0','#f47230','#00b894'],dark:false};}
const chainColor=t=>monochrome?colors().ink:colors().palette[topics.indexOf(t)];
const dash=t=>['','9 4','2 4'][topics.indexOf(t)];
function deptColor(a){const d=departments.find(d=>d.key===affiliation(a).department_key);return monochrome?colors().ink:d?(colors().dark?d.dark:d.light):colors().neutral;}
const text=(g,xx,yy,t,size=12,fill=colors().ink,weight=400,anchor='start')=>g.append('text').attr('x',xx).attr('y',yy).attr('font-size',size).attr('fill',fill).attr('font-weight',weight).attr('text-anchor',anchor).text(t);
const line=(g,x1,y1,x2,y2,stroke=colors().grid,w=1)=>g.append('line').attr('x1',x1).attr('x2',x2).attr('y1',y1).attr('y2',y2).attr('stroke',stroke).attr('stroke-width',w);
const visible=()=>rows.filter(r=>enabled.has(r.topic)&&r.when>=domain[0]&&r.when<=domain[1]);
const label=r=>r.topic+' · #'+r.event_id+' · '+local(r.when)+' · '+r.action;
const paths=[];
for(const topic of topics){const rr=rows.filter(r=>r.topic===topic);for(let i=0;i<rr.length-1;i++){const a=rr[i],b=rr[i+1];if(a.target_agent===b.actor)paths.push({a,b,topic,kind:'delegation'});else if(!a.target_agent&&a.actor===b.actor)paths.push({a,b,topic,kind:'sequence'});}}
function tip(r){const o=affiliation(r.actor);select('#tip').text(label(r)+' · '+name(r.actor)+' · '+o.company+' / '+o.department+(r.target_agent?' → '+name(r.target_agent):'')).property('hidden',false);}
function show(r){selected=r;const o=affiliation(r.actor);select('#detail-title').text(label(r));select('#detail-direction').text(name(r.actor)+(r.target_agent?' → '+name(r.target_agent):''));select('#detail-meta').text(o.company+' / '+o.department+' · UTC−07:00 · events['+r.source_index+'] · '+r.inclusion_basis);select('#detail-org').text('人员归属来源：'+(o.source_ref||'未找到可核验的组织归属'));select('#raw').text(JSON.stringify(JSON.parse(r.raw_json),null,2)).attr('data-event-id',r.event_id);const next=paths.find(p=>p.a.event_id===r.event_id);select('#detail-next').text(next?'连至下一条匹配记录 #'+next.b.event_id+'：'+name(next.b.actor)+'，'+local(next.b.when)+'；两点间隔 '+(next.b.when-r.when)+' 秒，不等于传输耗时。':'没有可连接的下一条匹配行为；委派目标仍保留在原始记录中。');highlight(r);}
function bind(g){g.attr('data-row-id',d=>d.__row_id).attr('tabindex',0).attr('role','button').attr('aria-label',label).style('cursor','pointer').on('pointerenter',(e,r)=>{tip(r);highlight(r)}).on('pointerleave',()=>{select('#tip').property('hidden',true);highlight(selected)}).on('focus',(e,r)=>{tip(r);highlight(r)}).on('blur',()=>select('#tip').property('hidden',true)).on('click',(e,r)=>{e.stopPropagation();show(r)}).on('keydown',(e,r)=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();show(r)}});}
function highlight(r){const g=select('#selection-layer');g.selectAll('*').remove();if(!r||r.when<domain[0]||r.when>domain[1]||!enabled.has(r.topic))return;line(g,x(r.when),plot.t-14,x(r.when),plot.b+14,colors().neutral).attr('stroke-dasharray','3 4');const links=paths.filter(p=>p.a.event_id===r.event_id||p.b.event_id===r.event_id);links.forEach(p=>line(g,x(p.a.when),y(p.a.actor),x(p.b.when),y(p.b.actor),chainColor(p.topic),2.5).attr('stroke-dasharray',dash(p.topic)));g.append('circle').attr('cx',x(r.when)).attr('cy',y(r.actor)).attr('r',9).attr('fill','none').attr('stroke',colors().ink).attr('stroke-width',2);}
function updateInputs(){select('#start').property('value',local(domain[0]).replace(' ','T'));select('#end').property('value',local(domain[1]).replace(' ','T'));select('#window-label').text(local(domain[0])+' — '+local(domain[1])+' · UTC−07:00');}
function draw(){
 x.domain(domain);const c=colors();active=null;select('#figure').selectAll('*').remove();
 const svg=select('#figure').append('svg').attr('id','main-chart').attr('xmlns','http://www.w3.org/2000/svg').attr('viewBox',`0 0 ${W} ${H}`).attr('font-family','Arial, PingFang SC, Microsoft YaHei, sans-serif').attr('role','group').attr('aria-labelledby','chart-title chart-desc');
 svg.append('title').attr('id','chart-title').text('传递链路与人员部门');svg.append('desc').attr('id','chart-desc').text('一个行为记录只画一个点；横轴是真实时间，纵轴是人员。节点填色为部门；三种线色和线型表示三条链路。线连接显式委派目标与下一条匹配行为，不添加接收点。');
 svg.append('rect').attr('width',W).attr('height',H).attr('fill',c.bg);
 const defs=svg.append('defs');defs.append('clipPath').attr('id','plot-clip').append('rect').attr('x',plot.l-8).attr('y',plot.t-16).attr('width',plot.r-plot.l+16).attr('height',plot.b-plot.t+32);
 topics.forEach((t,i)=>defs.append('marker').attr('id','arrow-'+i).attr('viewBox','0 0 10 10').attr('refX',8).attr('refY',5).attr('markerWidth',4).attr('markerHeight',4).attr('orient','auto').append('path').attr('d','M0 0L10 5L0 10Z').attr('fill',chainColor(t)));
 text(svg,32,28,'MC2 / TIME × AGENT × DEPARTMENT',11,c.muted,600);text(svg,32,65,'一个行为一个点，部门与传递链同时可见',29,c.ink,600);
 text(svg,32,94,'同部门人员连续排列，部门内按姓名排序。节点填色＝部门；连线颜色与线型＝链路；横轴保持真实时间。',14,c.muted);
 const legend=svg.append('g').selectAll('g').data(topics).join('g').attr('transform',(t,i)=>`translate(${32+i*430},119)`);
 legend.append('line').attr('x2',44).attr('y1',7).attr('y2',7).attr('stroke',chainColor).attr('stroke-width',2).attr('stroke-dasharray',dash);
 legend.each(function(t){text(select(this),56,12,t+' · '+rows.filter(r=>r.topic===t&&r.queue_ordinal>0).length+' 次委派',14,c.ink,600);});
 text(svg,32,161,'部门 / 点填色',12,c.muted,600);
 const depLegend=svg.append('g').selectAll('g').data(departments).join('g').attr('class','dept-legend').attr('transform',(d,i)=>`translate(${32+(i%3)*540},${183+Math.floor(i/3)*29})`);
 depLegend.append('rect').attr('x',0).attr('y',-10).attr('width',12).attr('height',12).attr('rx',2).attr('fill',d=>monochrome?c.ink:c.dark?d.dark:d.light);
 depLegend.each(function(d){text(select(this),22,0,d.label,12,c.ink);});
 const guideY=183+Math.ceil(departments.length/3)*29;
 text(svg,32,guideY,'● 行为    ◆ 发布    × 删文件；每条记录一个标记，不再单画接收端点。人员旁短色条标出部门。',12,c.muted);
 text(svg,32,guideY+22,'线只连接端点匹配的相邻行为；斜线表示记录衔接，不是已测得的传输耗时或完整因果。',12,c.muted);
 const dy=domain[1]-domain[0],step=dy>4*86400?86400:dy>86400?21600:dy>14400?3600:dy>3600?900:dy>600?120:dy>120?30:dy>25?5:1;
 const ticks=[];for(let t=Math.ceil((domain[0]-25200)/step)*step+25200;t<=domain[1];t+=step)ticks.push(t);
 svg.append('rect').attr('x',plot.l-9).attr('y',y(john)-13).attr('width',plot.r-plot.l+18).attr('height',26).attr('fill',c.soft);
 svg.selectAll('.row-rule').data(agents).join('line').attr('class','row-rule').attr('x1',plot.l).attr('x2',plot.r).attr('y1',y).attr('y2',y).attr('stroke',c.grid);
 const groupStep=y.step();
 svg.selectAll('.department-boundary').data(departmentGroups.slice(1)).join('line').attr('class','department-boundary').attr('x1',28).attr('x2',plot.r).attr('y1',d=>y(d.members[0])-groupStep/2).attr('y2',d=>y(d.members[0])-groupStep/2).attr('stroke',c.neutral).attr('stroke-opacity',.4).attr('stroke-dasharray','3 5');
 svg.selectAll('.department-bracket').data(departmentGroups).join('line').attr('class','department-bracket').attr('x1',36).attr('x2',36).attr('y1',d=>y(d.members[0])-9).attr('y2',d=>y(d.members.at(-1))+9).attr('stroke',d=>monochrome?c.ink:c.dark?d.dark:d.light).attr('stroke-width',3).attr('stroke-linecap','round');
 svg.selectAll('.dept-row').data(agents).join('rect').attr('class','dept-row').attr('x',plot.l-18).attr('y',a=>y(a)-10).attr('width',4).attr('height',20).attr('rx',2).attr('fill',deptColor).append('title').text(a=>affiliation(a).company+' / '+affiliation(a).department);
 svg.selectAll('.person-label').data(agents).join('text').attr('class','person-label').attr('x',plot.l-28).attr('y',a=>y(a)+4).attr('text-anchor','end').attr('font-size',12).attr('fill',a=>a===john?c.ink:c.muted).attr('font-weight',a=>a===john?700:400).text(a=>name(a)+' · '+deptCode(a));
 svg.selectAll('.time-grid').data(ticks).join('line').attr('class','time-grid').attr('x1',x).attr('x2',x).attr('y1',plot.t-12).attr('y2',plot.b+15).attr('stroke',c.grid);
 svg.selectAll('.time-tick').data(ticks).join('text').attr('class','time-tick').attr('x',x).attr('y',plot.b+40).attr('text-anchor','middle').attr('font-size',11).attr('fill',c.muted).text(t=>dy>4*86400?local(t).slice(5,10):dy>86400?local(t).slice(5,16):local(t).slice(11));
 text(svg,plot.r,plot.b+67,'真实时间 · UTC−07:00',12,c.muted,400,'end');
 const area=svg.append('g').attr('clip-path','url(#plot-clip)');
 // Draw all lines behind all node marks, including lines crossing the current time window.
 area.append('g').selectAll('line').data(paths.filter(p=>enabled.has(p.topic)),p=>p.a.event_id+'-'+p.b.event_id).join('line').attr('class',p=>'sequence-link '+p.kind).attr('data-source-event',p=>p.a.event_id).attr('data-target-event',p=>p.b.event_id).attr('x1',p=>x(p.a.when)).attr('x2',p=>x(p.b.when)).attr('y1',p=>y(p.a.actor)).attr('y2',p=>y(p.b.actor)).attr('stroke',p=>chainColor(p.topic)).attr('stroke-dasharray',p=>dash(p.topic)).attr('stroke-width',1.5).attr('opacity',.55).attr('marker-end',p=>'url(#arrow-'+topics.indexOf(p.topic)+')');
 const marks=area.append('g').selectAll('g').data(visible(),r=>r.event_id).join('g').attr('class','action').attr('id',r=>'action-'+r.event_id).attr('data-department',r=>affiliation(r.actor).department_key).attr('data-topic',r=>r.topic).attr('transform',r=>`translate(${x(r.when)},${y(r.actor)})`);
 marks.append('rect').attr('x',-10).attr('y',-11).attr('width',20).attr('height',22).attr('fill','transparent');
 marks.each(function(r){const g=select(this),fill=deptColor(r.actor);if(r.action==='saidit_post')g.append('path').attr('class','node-mark').attr('d','M0 -8L8 0L0 8L-8 0Z').attr('fill',fill).attr('stroke',c.bg).attr('stroke-width',2);else if(r.action==='delete_file'){g.append('path').attr('class','surface-gap').attr('d','M-5 -5L5 5M-5 5L5 -5').attr('stroke',c.bg).attr('stroke-width',6);g.append('path').attr('class','node-mark').attr('d','M-5 -5L5 5M-5 5L5 -5').attr('stroke',fill).attr('stroke-width',2);}else g.append('circle').attr('class','node-mark').attr('r',4.5).attr('fill',fill).attr('stroke',c.bg).attr('stroke-width',2);});bind(marks);
 for(const topic of topics){if(!enabled.has(topic))continue;const post=rows.find(r=>r.topic===topic&&r.action==='saidit_post');if(post.when>=domain[0]&&post.when<=domain[1]){const anchor=x(post.when)>1430?'end':'start',xx=x(post.when)+(anchor==='end'?-10:10),offset=topic==='MellowOtter'?30:-25;text(svg,xx,y(john)+offset,topic+' 发布',12,c.ink,600,anchor);}}
 svg.append('g').attr('id','selection-layer').attr('clip-path','url(#plot-clip)').attr('pointer-events','none');
 text(svg,32,1060,'阅读提示：多日总览会重叠秒级行为；请使用时间窗口或“发布 ±5 秒”放大。点的位置没有时间抖动。',13,c.muted);
 text(svg,32,1085,'同一人员的接收端点不再额外画点；有独立日志的检查、发布、删文件仍是不同记录，不合并时间。',12,c.muted);
 text(svg,32,1110,'组织归属来自本地人员数据，表示快照归属而非已验证的历史任职；点选查看公司、部门及来源行。',12,c.muted);
 text(svg,32,1134,'范围：252 条行为证据；同名文件与连续端点不证明完整因果，正文及检查结果未知。',12,c.muted);
 svg.on('pointermove',ev=>{if(ev.target.closest('[data-row-id]'))return;const [px,py]=pointer(ev,svg.node());if(px<plot.l||px>plot.r||py<plot.t-15||py>plot.b+15){active=null;select('#tip').property('hidden',true);return;}const candidates=visible().map(r=>({r,d:Math.hypot(x(r.when)-px,y(r.actor)-py)})).sort((a,b)=>a.d-b.d);active=candidates[0]?.d<24?candidates[0].r:null;if(active){tip(active);highlight(active);}else{select('#tip').property('hidden',true);highlight(selected)}}).on('click',ev=>{if(!ev.target.closest('[data-row-id]')&&active)show(active)});
 select('#visible-count').text(visible().length+' / '+rows.length+' 条行为记录在当前窗口内');updateInputs();table();highlight(selected);
}
function table(){const tr=select('#tbody').selectAll('tr').data(visible(),r=>r.event_id).join('tr');tr.selectAll('*').remove();tr.each(function(r){const g=select(this),o=affiliation(r.actor);g.append('td').text(r.topic);g.append('td').append('button').text('#'+r.event_id).on('click',()=>show(r));g.append('td').text(local(r.when));g.append('td').text(name(r.actor));g.append('td').text(o.company);g.append('td').text(o.department);g.append('td').text(r.target_agent?name(r.target_agent):'—');g.append('td').text(r.action)});}
select('#theme').on('change',ev=>{theme=ev.target.value;if(theme==='system')delete document.documentElement.dataset.theme;else document.documentElement.dataset.theme=theme;draw()});media.addEventListener('change',()=>{if(theme==='system')draw()});
select('#monochrome').on('change',ev=>{monochrome=ev.target.checked;draw()});
select('#apply').on('click',()=>{const a=Date.parse(select('#start').property('value')+'-07:00')/1000,b=Date.parse(select('#end').property('value')+'-07:00')/1000;if(!Number.isFinite(a)||!Number.isFinite(b)||b<=a){select('#error').text('结束时间必须晚于开始时间。');return}select('#error').text('');domain=[a,b];draw()});
select('#reset').on('click',()=>{domain=[...full];select('#post-focus').property('value','');draw()});
select('#zoom-in').on('click',()=>{if(domain[1]-domain[0]<=2)return;const mid=(domain[0]+domain[1])/2,span=(domain[1]-domain[0])/4;domain=[mid-span,mid+span];draw()});
select('#zoom-out').on('click',()=>{const mid=(domain[0]+domain[1])/2,span=domain[1]-domain[0];domain=[mid-span,mid+span];draw()});
for(const dir of [-1,1])select(dir<0?'#pan-left':'#pan-right').on('click',()=>{const dt=(domain[1]-domain[0])*dir*.6;domain=domain.map(t=>t+dt);draw()});
select('#post-focus').on('change',ev=>{if(!ev.target.value)return;const r=rows.find(a=>a.topic===ev.target.value&&a.action==='saidit_post');domain=[r.when-5,r.when+5];draw()});
select('#chain-controls').selectAll('label').data(topics).join('label').each(function(t){const g=select(this);g.append('input').attr('type','checkbox').attr('checked',true).attr('value',t).on('change',ev=>{if(ev.target.checked)enabled.add(t);else enabled.delete(t);draw()});g.append('span').text(t)});
select('#figure').attr('tabindex',0).on('keydown',ev=>{if(ev.target!==select('#figure').node())return;const v=visible();if(!v.length)return;if(ev.key==='ArrowRight'||ev.key==='ArrowLeft'){ev.preventDefault();keyboardIndex=Math.max(0,Math.min(v.length-1,keyboardIndex+(ev.key==='ArrowRight'?1:-1)));show(v[keyboardIndex])}else if(ev.key==='Enter'){ev.preventDefault();show(v[Math.min(keyboardIndex,v.length-1)])}});
window.__chart={rows,agents,x,y,paths,organization:org,affiliation,deptColor,getDomain:()=>domain,show,technology:'D3 single-node department timeline',getEnabled:()=>[...enabled]};
draw();
