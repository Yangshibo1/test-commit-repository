import test from 'node:test';
import assert from 'node:assert/strict';
import {createRequire} from 'node:module';
const require=createRequire(new URL('../frontend/package.json',import.meta.url));
const {build}=require('esbuild');
const React=require('react');
const {renderToStaticMarkup}=require('react-dom/server');
const result=await build({entryPoints:[new URL('../frontend/src/modules/visual-studio/DesignDocument.tsx',import.meta.url).pathname],bundle:true,write:false,platform:'node',format:'esm',jsx:'automatic'});
const {default:DesignDocument}=await import('data:text/javascript;base64,'+Buffer.from(result.outputFiles[0].text).toString('base64'));
const render=(stage,content)=>renderToStaticMarkup(React.createElement(DesignDocument,{stage,base:'/test',doc:{run_id:'test',manifest:{head:1},presentations:{[stage]:{content}}}}));
test('model-generated structured problem scope and nested source references render without crashing',()=>{
 const html=render('problem',{question:'Compare episodes',scope:{topics:['A','B'],record_scope:'All matched events',evidence:[{path:'/source.json',locator:'events 1–2'}]},finding:'A supported comparison',limitations:['No causal inference']});
 assert.match(html,/All matched events/);assert.match(html,/events 1–2/);assert.doesNotMatch(html,/\[object Object\]/);
});
test('structured abstraction objects and evaluation findings remain readable',()=>{
 const html=render('abstraction',{tasks:[{operation:'compare',target:'Episodes'}],data_objects:[{name:'Events',fields:['topic','seconds']}],fields:[{name:'seconds',type:'quantitative',role:'Relative time'}],transformations:[],limitations:[]});
 assert.match(html,/Events/);assert.match(html,/Relative time/);
 const chart=render('prototype',{summary:'An actual artifact would appear here',evaluation:{checks:{render_inspected:false},issues:[{target:'labels',message:'Awaiting review'}]},changes:[]});
 assert.match(chart,/Awaiting review/);assert.doesNotMatch(chart,/\[object Object\]/);
});
