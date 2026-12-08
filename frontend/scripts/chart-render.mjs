import {readFileSync} from 'node:fs';
import * as vl from 'vega-lite';
import * as vega from 'vega';
import Ajv from 'ajv';
import sharp from 'sharp';
import {effectiveSpec,THEME_VERSION} from '../src/modules/charting/core.mjs';
const schema=JSON.parse(readFileSync(new URL('../node_modules/vega-lite/build/vega-lite-schema.json',import.meta.url),'utf8'));
const validate=new Ajv({strict:false,allErrors:true,validateFormats:false}).compile(schema);
const warnings=[];
const logger={level(){return this;},warn(...args){warnings.push(args.map(String).join(' '));return this;},info(){return this;},debug(){return this;},error(...args){throw new Error(args.map(String).join(' '));}};
let view;
try{
 const request=JSON.parse(readFileSync(0,'utf8'));
 if(request.source)request.spec=effectiveSpec(request.source,request.rows,request.profile,request.options);
 if(!validate(request.spec)){
  process.stdout.write(JSON.stringify({valid:false,errors:validate.errors.slice(0,12).map(e=>({path:e.instancePath,message:e.message})),warnings}));
 }else{
  const compiled=vl.compile(request.spec,{logger}).spec;
  view=new vega.View(vega.parse(compiled),{renderer:'none',logger});
  await view.runAsync();
  const svg=await view.toSVG();
  const result={valid:true,errors:[],warnings,compiled,effective_spec:request.spec,theme_version:THEME_VERSION,versions:{vega:vega.version,vega_lite:vl.version}};
  if(request.render){
   result.svg=svg;
   result.png=(await sharp(Buffer.from(svg)).png().toBuffer()).toString('base64');
  }
  process.stdout.write(JSON.stringify(result));
 }
}catch(error){process.stdout.write(JSON.stringify({valid:false,errors:[{path:'',message:String(error.message||error)}],warnings}));}
finally{view?.finalize();}
