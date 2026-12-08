// Refinements are attached to the original engine; no independent chain inference.
import './posting_department_layers.browser.mjs';
import {select,pointer} from 'd3-selection';
const c=window.__chart;
let emphasized='';
let picked=null;
let lastSvg=null;
function emphasize(){
 select('#main-chart').selectAll('.sequence-link').attr('opacity',p=>{
  const dept=document.querySelector('#department-focus').value;
  const incident=!dept||[p.a.actor,p.b.actor].some(a=>c.affiliation(a).department_key===dept);
  if(!incident||emphasized&&p.topic!==emphasized)return .04;
  return p.cross?.68:.18;
 });
 select('#main-chart').selectAll('.action').attr('opacity',r=>{
  const dept=document.querySelector('#department-focus').value;
  return emphasized&&r.topic!==emphasized?.18:dept&&c.affiliation(r.actor).department_key!==dept?.3:1;
 });
}
function selection(){
 const present=picked&&c.visible().includes(picked);
 select('#selection-notice').text(!c.visible().length?'没有可见行为。请勾选链路，或恢复完整时间。':picked?present?`已选择 #${picked.event_id} / ${c.affiliation(picked.actor).name}`:`记录 #${picked.event_id} 已离开当前范围，下方保留的是此前选中的证据。`:'');
 if(!document.querySelector('#overlap').hidden&&present){const count=document.querySelectorAll('#overlap-options button').length;select('#selection-notice').text(`此处有 ${count} 条候选行为；当前选中 #${picked.event_id}，可在下方切换。`);}
 select('#evidence-state').text(picked&&!present?'此记录不在当前筛选范围；它不是当前图中的可见行为。':'');
 select('#tbody').selectAll('tr').attr('aria-selected',r=>r===picked?'true':'false');
}
// show() is called by D3 handlers as well as by this module: raw evidence changes are the selection boundary.
const evidenceObserver=new MutationObserver(()=>{
 const id=Number(document.querySelector('#raw').dataset.eventId);
 picked=c.rows.find(r=>r.event_id===id)||null;
 selection();
});
evidenceObserver.observe(document.querySelector('#raw'),{attributes:true,attributeFilter:['data-event-id'],childList:true});
function candidates(event,r){
 const svg=document.querySelector('#main-chart');
 const [px,py]=pointer(event,svg);
 const matrix=svg.getScreenCTM();
 const dist=q=>{const [x,y]=c.project(q.when,q.actor);return Math.hypot((x-px)*matrix.a+(y-py)*matrix.c,(x-px)*matrix.b+(y-py)*matrix.d);};
 const nearby=c.visible().filter(q=>dist(q)<=12).sort((a,b)=>a.when-b.when||a.event_id-b.event_id);
 if(nearby.length<=1){select('#overlap').property('hidden',true);return;}
 select('#overlap').property('hidden',false);
 select('#overlap-title').text(`${nearby.length} 条相邻或重叠行为`);
 select('#overlap-options').selectAll('button').data(nearby,q=>q.event_id).join('button').text(q=>`#${q.event_id} / ${q.topic} / ${q.action}`).on('click',(_,q)=>{c.show(q);select('#overlap').property('hidden',true);});
 select('#selection-notice').text(`此处有 ${nearby.length} 条候选行为；当前选中 #${r.event_id}，可在下方切换。`);
}
function refresh(){
 const svg=document.querySelector('#main-chart');if(svg===lastSvg)return;lastSvg=svg;
 select('#overlap').property('hidden',true);
 // Reduce reference ink without changing event coordinates or the six-plane model.
 select(svg).selectAll('.planes line').filter(function(){return !this.classList.contains('department-bracket');}).attr('stroke-opacity',.6);
 select(svg).selectAll('.action').on('click.polish',(e,r)=>candidates(e,r));
 emphasize();selection();
}
new MutationObserver(refresh).observe(document.querySelector('#figure'),{childList:true});
select('#topic-focus').on('change',e=>{emphasized=e.target.value;emphasize();});
select('#reset').on('click.polish',()=>select('#error').text(''));
select('#post-focus').on('change.polish',()=>select('#error').text(''));
function closeCandidates(){select('#overlap').property('hidden',true);selection();}
select('#close-overlap').on('click',closeCandidates);
select(document).on('keydown.polish',e=>{if(e.key==='Escape')closeCandidates();});
refresh();
