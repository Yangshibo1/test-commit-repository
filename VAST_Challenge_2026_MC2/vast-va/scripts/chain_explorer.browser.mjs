// Reuse the analytical engine, not a copied or independently inferred chain.
import './posting_department_layers.browser.mjs';
import {select} from 'd3-selection';
const mobile=matchMedia('(max-width:650px)');
const adaptFilters=()=>{document.querySelector('#filter-panel').open=!mobile.matches;};
adaptFilters();mobile.addEventListener('change',adaptFilters);
select('#reset').on('click.explorer',()=>select('#error').text(''));
select('#post-focus').on('change.explorer',()=>select('#error').text(''));
let returnFocus=null;
select('#figure').on('click.explorer',e=>{if(e.target.closest('[data-row-id]'))returnFocus=e.target.closest('[data-row-id]');});
function closeEvidence(){
 select('#evidence').property('hidden',true);
 if(returnFocus?.isConnected)returnFocus.focus();
}
select('#close-evidence').on('click',closeEvidence);
select(document).on('keydown.explorer',e=>{if(e.key==='Escape'&&!document.querySelector('#evidence').hidden){closeEvidence();e.preventDefault();}});
select('#focus-mode').on('click',function(){
 const active=!document.body.classList.contains('focus-mode');
 document.body.classList.toggle('focus-mode',active);
 select(this).attr('aria-pressed',String(active)).text(active?'显示筛选':'专注图表');
});
