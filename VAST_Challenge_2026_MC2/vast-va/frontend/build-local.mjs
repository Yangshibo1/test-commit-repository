// App-local fallback for machines that cannot load Rollup's native module.
// Type checking remains a separate step: node node_modules/typescript/bin/tsc.
import {build} from 'esbuild';
import {copyFile, mkdir, readFile, readdir, writeFile} from 'node:fs/promises';
import {dirname, join} from 'node:path';
import {fileURLToPath} from 'node:url';
const root=dirname(fileURLToPath(import.meta.url));
const dist=join(root,'dist');
await mkdir(join(dist,'assets'),{recursive:true});
await build({absWorkingDir:root,entryPoints:['src/main.tsx'],bundle:true,format:'esm',jsx:'automatic',target:'es2020',minify:true,outfile:'dist/assets/workspace.js',define:{'process.env.NODE_ENV':'"production"'},logLevel:'info'});
async function copyDirectory(source,target){
  await mkdir(target,{recursive:true});
  for(const entry of await readdir(source,{withFileTypes:true})){
    const from=join(source,entry.name),to=join(target,entry.name);
    if(entry.isDirectory())await copyDirectory(from,to);
    else if(entry.isFile())await copyFile(from,to);
  }
}
await copyDirectory(join(root,'public'),dist);
const html=await readFile(join(root,'index.html'),'utf8');
await writeFile(join(dist,'index.html'),html.replace('<script type="module" src="/src/main.tsx"></script>','<script type="module" src="/assets/workspace.js"></script><link rel="stylesheet" href="/assets/workspace.css">'));
console.log('Standalone frontend built in frontend/dist.');
