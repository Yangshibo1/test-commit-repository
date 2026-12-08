import test from 'node:test';
import assert from 'node:assert/strict';
import {createRequire} from 'node:module';
import {effectiveSpec} from '../frontend/src/modules/charting/core.mjs';
const require=createRequire(new URL('../frontend/package.json',import.meta.url));
const vl=await import(require.resolve('vega-lite'));
const vega=await import(require.resolve('vega'));
const rows=[{__row_id:'row_1',x:1,y:10,group:'A'},{__row_id:'row_2',x:2,y:20,group:'B'}];
const source={data:{name:'chart_data'},mark:'point',encoding:{x:{field:'x',type:'quantitative'},y:{field:'y',type:'quantitative'}}};
async function render(options){const spec=effectiveSpec(source,rows,null,options);const compiled=vl.compile(spec).spec;const view=new vega.View(vega.parse(compiled),{renderer:'none'});await view.runAsync();return {spec,view};}
test('generated source stays immutable and protected styles are shared across renders',()=>{
 const before=JSON.stringify(source);
 const spec=effectiveSpec(source,rows,null,{overrides:{font_size:16,accent_color:'#ff6600',title:'人工标题'}});
 assert.equal(JSON.stringify(source),before);
 assert.equal(spec.title,'人工标题');assert.equal(spec.config.axis.labelFontSize,16);assert.equal(spec.config.mark.color,'#ff6600');assert.deepEqual(spec.datasets.chart_data,rows);
});
test('point selection actually updates marker opacity and can be cleared',async()=>{
 const {view}=await render({interactions:['tooltip','select']});
 try{
  assert.ok(!(await view.toSVG()).includes('opacity="0.25"'));
  view.change('chart_pick_store',vega.changeset().insert({unit:'',fields:[{field:'__row_id',type:'E'}],values:['row_1']}));
  await view.runAsync();assert.ok((await view.toSVG()).includes('opacity="0.25"'));
  view.change('chart_pick_store',vega.changeset().remove(()=>true));await view.runAsync();assert.ok(!(await view.toSVG()).includes('opacity="0.25"'));
 }finally{view.finalize();}
});
test('zoom parameters change the actual runtime scale domain',async()=>{
 const {view}=await render({interactions:['tooltip','zoom']});
 try{view.signal('chart_zoom_x',[1.2,1.8]).signal('chart_zoom_y',[12,18]);await view.runAsync();assert.deepEqual(view.scale('x').domain(),[1.2,1.8]);}finally{view.finalize();}
});
test('aggregated bars select displayed groups rather than discarded source row IDs',async()=>{
 const data=[{__row_id:'row_1',group:'A',value:10},{__row_id:'row_2',group:'A',value:15},{__row_id:'row_3',group:'B',value:30}];
 const spec=effectiveSpec({mark:'bar',encoding:{x:{field:'group',type:'nominal'},y:{field:'value',aggregate:'sum',type:'quantitative'}}},data,null,{interactions:['select']});
 assert.deepEqual(spec.params[0].select.encodings,['x']);
 const view=new vega.View(vega.parse(vl.compile(spec).spec),{renderer:'none'});await view.runAsync();
 try{
  const marks=view.data('data_0');assert.deepEqual(marks.map(d=>d.sum_value).sort((a,b)=>a-b),[25,30]);
  view.change('chart_pick_store',vega.changeset().insert({unit:'',fields:[{field:'group',channel:'x',type:'E'}],values:['A']}));
  await view.runAsync();assert.ok((await view.toSVG()).includes('opacity="0.25"'));
 }finally{view.finalize();}
});
test('discrete legend selection filters opacity in the actual Vega runtime',async()=>{
 const spec=effectiveSpec({...source,encoding:{...source.encoding,color:{field:'group',type:'nominal'}}},rows,null,{interactions:['legend']});
 const view=new vega.View(vega.parse(vl.compile(spec).spec),{renderer:'none'});await view.runAsync();
 try{view.change('chart_legend_store',vega.changeset().insert({unit:'',fields:[{field:'group',type:'E'}],values:['A']}));await view.runAsync();assert.ok((await view.toSVG()).includes('opacity="0.2"'));}finally{view.finalize();}
});
