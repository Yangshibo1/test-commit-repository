// Editable D3/SVG starter, not a universal chart generator.
// Node render-starter.mjs RUN_FOLDER OUTPUT_FOLDER NODE_MODULES_FOLDER
import fs from 'node:fs';
import path from 'node:path';
import {pathToFileURL} from 'node:url';
import {createRequire} from 'node:module';
const [runDir,outDir,modules] = process.argv.slice(2);
if(!runDir||!outDir||!modules)throw Error('Expected RUN_FOLDER OUTPUT_FOLDER NODE_MODULES_FOLDER');
const resolve=createRequire(path.resolve(modules,'../package.json'));
const {scaleLinear,scaleBand}=await import(pathToFileURL(resolve.resolve('d3-scale')));
const {default:sharp}=await import(pathToFileURL(resolve.resolve('sharp')));
const load=p=>JSON.parse(fs.readFileSync(p,'utf8'));
const rows=load(path.join(runDir,'data.json'));
const design=load(path.join(runDir,'design.json')).spec;
const brief=load(path.join(runDir,'brief.json'));
const xField=design.encodings.x.field,yField=design.encodings.y.field;
if(!xField||!yField||rows.some(r=>typeof r[xField]!=='number'||!Number.isFinite(r[xField])))throw Error('Starter expects a quantitative x and categorical y; adapt drawing code for other tasks');
const esc=v=>String(v??'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;');
const groups=[...new Set(rows.map(r=>r[yField]))];
const style=design.style,width=style.width||1100,height=style.height||550;
const margin={left:190,right:80,top:150,bottom:110};
const x=scaleLinear().domain(design.encodings.x.domain||[Math.min(...rows.map(r=>r[xField])),Math.max(...rows.map(r=>r[xField]))]).range([margin.left,width-margin.right]);
const y=scaleBand().domain(groups).range([margin.top,height-margin.bottom]).padding(.5);
const cy=g=>y(g)+y.bandwidth()/2;
const colorField=design.encodings.color?.field;
const palette=style.palette||{};
const color=r=>palette[r[colorField]]||style.accent||'#427f9c';
const font='Arial, "PingFang SC", sans-serif';
let pieces=[`<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${width} ${height}" role="img" aria-labelledby="chart-title chart-description"><title id="chart-title">${esc(style.title||brief.finding)}</title><desc id="chart-description">${esc(design.visual_goal)}</desc><rect id="canvas" width="${width}" height="${height}" fill="${esc(style.background||'#fbfaf6')}"/><g font-family='${font}' fill="#24383e"><text id="headline" x="42" y="46" font-size="${style.title_size||24}" font-weight="600">${esc(style.title||brief.finding)}</text><text id="subtitle" x="42" y="76" font-size="13" fill="#657b83">${esc(style.subtitle||design.visual_goal)}</text>`];
for(const tick of x.ticks(6))pieces.push(`<line id="grid-${esc(tick)}" x1="${x(tick)}" x2="${x(tick)}" y1="${margin.top-20}" y2="${height-margin.bottom+8}" stroke="${tick===0?'#e36749':'#e1e6e5'}" stroke-dasharray="${tick===0?'4 4':'none'}"/><text id="tick-${esc(tick)}" x="${x(tick)}" y="${height-margin.bottom+34}" text-anchor="middle" font-size="12" fill="#647a82">${esc(tick===0?(style.zero_label||'0'):`${tick>0?'+':''}${tick}${style.tick_suffix||''}`)}</text>`);
groups.forEach((g,i)=>pieces.push(`<rect id="lane-${i}" x="35" y="${cy(g)-25}" width="${width-70}" height="50" rx="7" fill="${i%2===0?'#eff3f2':'transparent'}"/><text id="group-${i}" x="48" y="${cy(g)+5}" font-size="15" font-weight="500">${esc(g)}</text><line id="baseline-${i}" x1="${margin.left}" x2="${width-margin.right}" y1="${cy(g)}" y2="${cy(g)}" stroke="#c6d4d8"/>`));
// Replace this mark construction when the selected design requires another grammar.
rows.forEach((r,i)=>{
 const px=x(r[xField]),py=cy(r[yField]),c=color(r),kind=r[colorField];
 const label=[r[yField],kind,r[xField]+(style.tick_suffix||''),r.event_id?'#'+r.event_id:''].join(' · ');
 let mark=kind==='saidit_post'?`<path d="M${px} ${py-9}l9 9l-9 9l-9-9Z" fill="${esc(c)}"/>`:kind==='delete_file'?`<path d="M${px-6} ${py-6}l12 12m0-12l-12 12" stroke="${esc(c)}" stroke-width="3"/>`:`<circle cx="${px}" cy="${py}" r="7" fill="${esc(c)}"/>`;
 pieces.push(`<g id="mark-${esc(r.__row_id)}" data-row-id="${esc(r.__row_id)}" data-group="${esc(r[yField])}" tabindex="0" role="button" aria-label="${esc(label)}"><title>${esc(label)}</title><rect x="${px-17}" y="${py-17}" width="34" height="34" fill="transparent"/>${mark}</g>`);
});
for(const [i,a] of design.annotations.entries()){
 if(typeof a.x!=='number'||!groups.includes(a.group))continue;
 const px=x(a.x),py=cy(a.group);
 pieces.push(`<path id="annotation-line-${i}" d="M${px} ${py-15}v-${a.offset||33}" stroke="#879da4" fill="none"/><text id="annotation-${i}" x="${px}" y="${py-22-(a.offset||33)}" font-size="12" text-anchor="${esc(a.align||'middle')}" fill="#4c6975">${esc(a.text)}</text>`);
}
pieces.push(`<text id="x-title" x="${(margin.left+width-margin.right)/2}" y="${height-44}" font-size="12" text-anchor="middle" fill="#647a82">${esc(design.encodings.x.meaning)}</text><text id="scope-note" x="42" y="${height-17}" font-size="10" fill="#7a898d">${esc(style.footnote||brief.limitations.join('；'))}</text></g></svg>`);
const svg=pieces.join('');
const json=JSON.stringify(rows).replaceAll('<','\\u003c');
const interactiveSvg=svg.replace('role="img"','role="group"');
const html=`<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>${esc(style.title||brief.finding)}</title><style>body{margin:0;padding:24px;background:#e8eeed;font:14px ${font};color:#24383e}main{max-width:1200px;margin:auto;background:#fbfaf6;border-radius:10px;padding:20px}header{display:flex;justify-content:space-between;gap:12px;margin-bottom:16px}button,a{color:#427f9c;background:white;border:1px solid #c6d4d8;border-radius:5px;padding:7px 12px;cursor:pointer;text-decoration:none}.figure{overflow:auto}svg{width:100%;min-width:760px;display:block}[data-row-id]{cursor:pointer}[data-row-id]:hover,[data-row-id]:focus{filter:drop-shadow(0 0 4px #427f9c)}.selected{filter:drop-shadow(0 0 5px #e36749)}#detail{padding:16px;background:#eff3f2;min-height:48px;white-space:pre-wrap;font:12px monospace}footer{font-size:11px;color:#71858c;margin-top:15px}</style><main><header><span>单图分析 / 点击标记查看证据字段</span><div><button id="clear">清除选择</button> <a href="chart.svg" download>SVG</a> <a href="preview.png" download>PNG</a></div></header><div class="figure">${interactiveSvg}</div><div id="detail" role="status">选择一个图形标记查看对应数据。窄屏可横向滚动。</div><footer>选择标记可回查对应数据记录。</footer></main><script>const rows=${json};const detail=document.getElementById('detail');function select(el){document.querySelectorAll('.selected').forEach(e=>e.classList.remove('selected'));el.classList.add('selected');detail.textContent=JSON.stringify(rows.find(r=>r.__row_id===el.dataset.rowId),null,2)}document.querySelectorAll('[data-row-id]').forEach(el=>{el.onclick=()=>select(el);el.onkeydown=e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();select(el)}}});document.getElementById('clear').onclick=()=>{document.querySelectorAll('.selected').forEach(e=>e.classList.remove('selected'));detail.textContent='选择一个图形标记查看对应数据。'}</script></html>`;
fs.mkdirSync(outDir,{recursive:true});
fs.writeFileSync(path.join(outDir,'chart.svg'),svg);
fs.writeFileSync(path.join(outDir,'index.html'),html);
fs.writeFileSync(path.join(outDir,'data.json'),JSON.stringify(rows,null,2));
fs.writeFileSync(path.join(outDir,'spec.json'),JSON.stringify(design,null,2));
fs.copyFileSync(pathToFileURL(process.argv[1]),path.join(outDir,'render.mjs'));
fs.writeFileSync(path.join(outDir,'runtime.json'),JSON.stringify({node:process.version,modules:['d3-scale','sharp'],note:'Install the project frontend dependencies; render.mjs takes their node_modules directory explicitly'},null,2));
await sharp(Buffer.from(svg)).png().toFile(path.join(outDir,'preview.png'));
process.stdout.write(JSON.stringify({bundle:path.resolve(outDir),row_count:rows.length}));
