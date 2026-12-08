import {useEffect,useMemo,useRef,useState} from 'react';
import {createPortal} from 'react-dom';
import ChartCanvas from './ChartCanvas';
import {api,ChartDocument,ChartSummary,Dataset} from './types';
import {effectiveSpec} from './core.mjs';
import './charting.css';
interface Draft {feedback_id:string;session_id:string|null;prompt:string;status:string}
interface Delivery {can_send:boolean;terminal_session_id:string|null;reason:string}
const DEMO='产品,销售额,利润,日期,地区\nA,120,30,2026-01-01,北区\nB,80,16,2026-02-01,南区\nC,150,45,2026-03-01,北区\nD,110,22,2026-04-01,南区\n';
export default function ChartWorkspace({visible}:{visible:boolean}){
 const [datasets,setDatasets]=useState<Dataset[]>([]),[charts,setCharts]=useState<ChartSummary[]>([]);
 const [datasetId,setDatasetId]=useState(''),[chartId,setChartId]=useState(()=>new URLSearchParams(location.search).get('chart')||'');
 const [doc,setDoc]=useState<ChartDocument|null>(null),[history,setHistory]=useState<{revision:number;author:string;title:string}[]>([]);
 const [kind,setKind]=useState('bar'),[x,setX]=useState(''),[y,setY]=useState(''),[color,setColor]=useState(''),[aggregate,setAggregate]=useState('');
 const [goal,setGoal]=useState(''),[title,setTitle]=useState(''),[fontSize,setFontSize]=useState(12),[accent,setAccent]=useState('#2563eb'),[legend,setLegend]=useState('bottom'),[pinTitle,setPinTitle]=useState(false);
 const [specText,setSpecText]=useState(''),[interactions,setInteractions]=useState(['tooltip']),[requestText,setRequestText]=useState('');
 const [project,setProject]=useState(''),[error,setError]=useState(''),[notice,setNotice]=useState(''),[busy,setBusy]=useState(false),[dirty,setDirty]=useState(false);
 const [draft,setDraft]=useState<Draft|null>(null),[delivery,setDelivery]=useState<Delivery|null>(null),[promptOpen,setPromptOpen]=useState(false),[sending,setSending]=useState(false);
 const autoSelect=useRef(true);
 const current=useRef(doc),dirtyRef=useRef(dirty),requestSerial=useRef(0);current.current=doc;dirtyRef.current=dirty;
 const dataset=datasets.find(d=>d.dataset_id===datasetId);
 const selectedSummary=charts.find(c=>c.chart_id===doc?.chart_id);
 const historical=!!doc&&!!selectedSummary&&doc.revision<selectedSummary.revision;
 const fields=dataset?.profile.fields||[];
 const apply=(value:ChartDocument)=>{
  setDoc(value);setDatasetId(value.dataset_id);setTitle(value.title);setGoal(value.goal);setSpecText(JSON.stringify(value.spec,null,2));
  setFontSize(Number(value.human_overrides.font_size||12));setAccent(String(value.human_overrides.accent_color||'#2563eb'));
  setLegend(String(value.human_overrides.legend_orient||'bottom'));setPinTitle(!!value.human_overrides.title);setInteractions(value.interactions);setDirty(false);setNotice('');
 };
 const load=async(id:string,revision?:number)=>{
  const token=++requestSerial.current;
  try{
   const value=await api<ChartDocument>(`/charts/${id}${revision?'?revision='+revision:''}`);
   if(token!==requestSerial.current)return;apply(value);
   const h=await api<{revisions:typeof history}>(`/charts/${id}/history`);if(token===requestSerial.current)setHistory(h.revisions);
  }catch(e){setError(String(e));}
 };
 const refresh=async()=>{
  const [a,b]=await Promise.all([api<{datasets:Dataset[]}>('/datasets'),api<{charts:ChartSummary[]}>('/charts')]);
  setDatasets(a.datasets);setCharts(b.charts);if(!datasetId&&a.datasets.length)setDatasetId(a.datasets[0].dataset_id);
  return b.charts;
 };
 useEffect(()=>{if(!visible)return;let active=true;let timer:ReturnType<typeof setTimeout>;
  const poll=async()=>{
   try{
    const [a,b,c]=await Promise.all([api<{datasets:Dataset[]}>('/datasets'),api<{charts:ChartSummary[]}>('/charts'),api<{project_root:string}>('/config')]);
    if(!active)return;setDatasets(a.datasets);setCharts(b.charts);setProject(c.project_root);
    setDatasetId(id=>id||a.datasets[0]?.dataset_id||'');
    if(!chartId&&autoSelect.current&&b.charts.length){autoSelect.current=false;setChartId(b.charts[0].chart_id);}
    const latest=b.charts.find(item=>item.chart_id===current.current?.chart_id);
    if(latest&&current.current&&latest.revision>current.current.revision){
     if(dirtyRef.current)setNotice('Agent 或其他页面保存了新版本。你的未提交修改已保留，请加载最新版本后重新确认。');
     else if(!historical)void load(latest.chart_id);
    }
   }catch(e){if(active)setError(String(e));}
   finally{if(active)timer=setTimeout(poll,2500);}
  };void poll();return()=>{active=false;clearTimeout(timer);};
 // Current document/draft are read through refs so polling does not reset forms.
 },[visible,chartId,historical]);
 useEffect(()=>{if(chartId)void load(chartId);},[chartId]);
 useEffect(()=>{
  const f=dataset?.profile.fields||[];
  setX(f.find(v=>v.semantic_type!=='quantitative')?.name||f[0]?.name||'');
  setY(f.find(v=>v.semantic_type==='quantitative')?.name||f[1]?.name||'');setColor('');
 },[datasetId]);
 useEffect(()=>{
  if(!promptOpen||!draft?.session_id||draft.status!=='draft'||sending)return;
  let active=true;let timer:ReturnType<typeof setTimeout>;
  const poll=async()=>{
   try{const r=await fetch(`/api/observations/${draft.session_id}/event-feedback/${draft.feedback_id}`);if(r.ok){const b=await r.json();if(active){setDraft(b.feedback);setDelivery(b.delivery);}}}
   finally{if(active)timer=setTimeout(()=>void poll().catch(()=>{}),2000);}
  };timer=setTimeout(()=>void poll().catch(()=>{}),1500);return()=>{active=false;clearTimeout(timer);};
 },[promptOpen,draft?.feedback_id,draft?.status,sending]);
 const preview=useMemo(()=>{
  if(!doc)return null;
  const effective=doc.effective_spec as {datasets?:{chart_data?:Record<string,unknown>[]};encoding?:{color?:{scale?:{domain?:unknown[];range?:string[]}}}};
  return effectiveSpec({...doc.spec,title},effective.datasets?.chart_data||[],null,{overrides:{font_size:fontSize,accent_color:accent,legend_orient:legend},interactions:doc.interactions,
   color_domain:effective.encoding?.color?.scale?.domain,color_range:effective.encoding?.color?.scale?.range});
 },[doc,title,fontSize,accent,legend]);
 const importData=async(filename:string,content:string)=>{
  setBusy(true);setError('');try{const d=await api<Dataset>('/datasets',{filename,content});await refresh();autoSelect.current=false;requestSerial.current++;setChartId('');setDoc(null);setDirty(false);setGoal('');setDatasetId(d.dataset_id);setNotice('数据已登记，画像来自完整数据。请填写分析目标。');}
  catch(e){setError(String(e));}finally{setBusy(false);}
 };
 const makeTemplate=async()=>{
  setBusy(true);setError('');try{
   const {spec}=await api<{spec:Record<string,unknown>}>('/template',{dataset_id:datasetId,kind,x,y,color:color||null,title:goal,aggregate:aggregate||null});
   const value=await api<ChartDocument>('/charts',{dataset_id:datasetId,goal,spec,design:{task:'用户模板预览',rationale:'用户选择字段与图形；未调用 AI'},interactions:['tooltip']});
   apply(value);setChartId(value.chart_id);await refresh();
  }catch(e){setError(String(e));}finally{setBusy(false);}
 };
 const save=async(useJSON=false)=>{
  if(!doc)return;setBusy(true);setError('');
  try{
   const spec=useJSON?JSON.parse(specText):{...doc.spec,title};
   const value=await api<ChartDocument>(`/charts/${doc.chart_id}`,{base_revision:doc.revision,request_id:crypto.randomUUID(),changes:{spec,interactions,overrides:{font_size:fontSize,accent_color:accent,legend_orient:legend,title:pinTitle?(typeof spec.title==='string'?spec.title:title):null}},note:useJSON?'人工修改 Vega-Lite 配置':'人工微调图表'},'PATCH');
   apply(value);await refresh();const h=await api<{revisions:typeof history}>(`/charts/${doc.chart_id}/history`);setHistory(h.revisions);
  }catch(e){setError(String(e));}finally{setBusy(false);}
 };
 const askAgent=async(modify:boolean)=>{
  setBusy(true);setError('');
  try{
   const body=await api<{feedback:Draft;delivery:Delivery}>('/agent-feedback',{dataset_id:modify?doc?.dataset_id:datasetId,chart_id:modify?doc?.chart_id:null,content:modify?requestText:goal});
   setDraft(body.feedback);setDelivery(body.delivery);setPromptOpen(true);
  }catch(e){setError(String(e));}finally{setBusy(false);}
 };
 const send=async()=>{
  if(!draft?.session_id||!delivery?.terminal_session_id)return;setSending(true);setError('');
  try{
   const r=await fetch(`/api/observations/${draft.session_id}/event-feedback/${draft.feedback_id}/send`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({terminal_session_id:delivery.terminal_session_id})});
   const b=await r.json();if(!r.ok)throw new Error(b.detail||'投递失败');setDraft(b.feedback);
  }catch(e){setError(String(e));
   try{const r=await fetch(`/api/observations/${draft.session_id}/event-feedback/${draft.feedback_id}`);if(r.ok){const b=await r.json();setDraft(b.feedback);setDelivery(b.delivery);}}catch{setDelivery(null);}
  }finally{setSending(false);}
 };
 const changed=()=>setDirty(true);
 const assets=doc?`/api/charting/charts/${doc.chart_id}/assets/${doc.revision}/`:'';
 return <div className="charting-workspace">
  <header className="charting-header"><div><span className="charting-eyebrow">DATA → CHART</span><h1>图表工作台</h1><p>让数据表达清楚，让每次修改都有依据。</p></div><span className="charting-badge">Vega-Lite · 统一主题</span></header>
  {error&&<div role="alert" className="charting-error"><span>{error}</span><button onClick={()=>setError('')}>×</button></div>}
  {notice&&<div role="status" className="charting-notice">{notice}{doc&&<button onClick={()=>void load(doc.chart_id)}>加载最新版本</button>}</div>}
  <div className="charting-layout">
   <aside className="charting-sidebar">
    <div className="charting-section-title">01 / 数据与任务</div>
    <label className="charting-upload">导入 CSV / JSON<input type="file" accept=".csv,.json" disabled={busy} onChange={e=>{const f=e.target.files?.[0];if(f){if(f.size>8*1024*1024)setError('首版支持不超过 8 MB 的数据文件');else void f.text().then(t=>importData(f.name,t));}e.target.value='';}}/></label>
    <button className="charting-link" disabled={busy} onClick={()=>void importData('演示数据_产品销售.csv',DEMO)}>载入示例数据</button>
    <label>已注册数据集<select value={datasetId} onChange={e=>setDatasetId(e.target.value)}><option value="">选择数据集</option>{datasets.map(d=><option key={d.dataset_id} value={d.dataset_id}>{d.name}</option>)}</select></label>
    {dataset&&<div className="charting-profile"><strong>{dataset.profile.row_count.toLocaleString()} 行 · {fields.length} 个字段</strong><p>完整数据画像 · 版本 {dataset.version.slice(0,6)}</p><div>{fields.map(f=><span key={f.name} title={`缺失 ${f.missing_count} · 不同值 ${f.unique_count}`}>{f.name}<small>{({quantitative:'数值',nominal:'类别',temporal:'时间'})[f.semantic_type]||f.semantic_type}</small></span>)}</div></div>}
    <label>你希望从数据中了解什么？<textarea rows={3} value={goal} onChange={e=>setGoal(e.target.value)} placeholder="例如：比较各产品销售额，并突出最高的一项。"/></label>
    <button className="charting-button primary" disabled={busy||!datasetId||!goal.trim()} onClick={()=>void askAgent(false)}>让 Agent 设计图表</button>
    <details className="charting-template"><summary>先用模板试画</summary>
     <label>图表类型<select value={kind} onChange={e=>setKind(e.target.value)}><option value="bar">柱状图</option><option value="line">折线图</option><option value="scatter">散点图</option><option value="heatmap">热力图</option></select></label>
     <label>横轴<select value={x} onChange={e=>setX(e.target.value)}>{fields.map(f=><option key={f.name}>{f.name}</option>)}</select></label>
     <label>纵轴<select value={y} onChange={e=>setY(e.target.value)}>{fields.map(f=><option key={f.name}>{f.name}</option>)}</select></label>
     <label>颜色分组<select value={color} onChange={e=>setColor(e.target.value)}><option value="">统一基础色</option>{fields.map(f=><option key={f.name}>{f.name}</option>)}</select></label>
     <label>纵轴统计<select value={aggregate} onChange={e=>setAggregate(e.target.value)}><option value="">直接使用原值</option><option value="sum">求和</option><option value="mean">均值</option><option value="count">计数</option><option value="median">中位数</option></select></label>
     <button className="charting-button" disabled={busy||!datasetId||!goal.trim()||!x||!y} onClick={()=>void makeTemplate()}>{busy?'校验与绘制中…':'创建模板图表'}</button><p className="charting-help">模板由所选字段直接生成，不调用模型。</p>
    </details>
    <details><summary>Agent 工具与项目</summary><p className="charting-help break-words">{project}</p><code>python -m agentvast.chart_cli --help</code></details>
   </aside>
   <main className="charting-main">
    <div className="charting-toolbar"><label>图表目录<select value={chartId} onChange={e=>{autoSelect.current=false;requestSerial.current++;setDirty(false);setChartId(e.target.value);if(!e.target.value)setDoc(null);}}><option value="">新建 / 选择图表</option>{charts.map(c=><option value={c.chart_id} key={c.chart_id}>{c.title} · v{c.revision}</option>)}</select></label>
     {doc&&<label>版本<select value={doc.revision} onChange={e=>void load(doc.chart_id,Number(e.target.value))}>{history.map(h=><option value={h.revision} key={h.revision}>v{h.revision} · {h.author==='agent'?'Agent':'人工'}</option>)}</select></label>}
     {doc&&<span className="charting-badge">{doc.author==='agent'?'Agent 生成':'人工/模板'} · {historical?'历史版本':doc.status==='published'?'已发布':'草稿'}</span>}
    </div>
    {doc&&preview?<>
     <section className="charting-card charting-preview"><div className="charting-card-top"><span>02 / 交互预览 {dirty&&'· 本地修改未保存'}</span><div><a download href={assets+'preview.png'}>PNG</a><a download href={assets+'preview.svg'}>SVG</a><a download href={assets+'effective.vl.json'}>配置</a></div></div><ChartCanvas spec={preview}/><p className="charting-help">鼠标悬停查看数据{doc.interactions.includes('select')?' · 单击选中，双击清除':''}{doc.interactions.includes('zoom')?' · 拖动/滚轮缩放':''} · 导出文件对应已保存版本</p></section>
     <section className="charting-card"><div className="charting-card-top"><span>03 / 微调与修订</span><span className="charting-help">程序校验通过 · 未进行模型视觉审查</span></div>
      <div className="charting-edit-grid"><label>标题<input value={title} disabled={historical} onChange={e=>{setTitle(e.target.value);setPinTitle(true);changed();}}/></label><label>基础色<input type="color" value={accent} disabled={historical} onChange={e=>{setAccent(e.target.value);changed();}}/></label><label>字号<select value={fontSize} disabled={historical} onChange={e=>{setFontSize(Number(e.target.value));changed();}}>{[10,11,12,13,14,16,18,20,24].map(n=><option key={n}>{n}</option>)}</select></label><label>图例<select value={legend} disabled={historical} onChange={e=>{setLegend(e.target.value);changed();}}>{[['bottom','下'],['top','上'],['left','左'],['right','右']].map(([v,t])=><option value={v} key={v}>{t}</option>)}</select></label></div>
      <div className="charting-interactions"><label><input type="checkbox" checked={pinTitle} disabled={historical} onChange={e=>{setPinTitle(e.target.checked);changed();}}/>保留人工标题</label>{[['select','点选'],['zoom','缩放'],['legend','图例筛选']].map(([v,t])=><label key={v}><input type="checkbox" checked={interactions.includes(v)} disabled={historical} onChange={e=>{setInteractions(old=>e.target.checked?[...old,v]:old.filter(i=>i!==v));changed();}}/>{t}</label>)}</div>
      <div className="charting-actions"><button className="charting-button primary" disabled={busy||!dirty||historical} onClick={()=>void save()}>{busy?'保存与渲染中…':'保存为新版本'}</button><button className="charting-button" disabled={busy||dirty||historical||doc.status==='published'} onClick={()=>{setBusy(true);void api<ChartDocument>(`/charts/${doc.chart_id}/publish?revision=${doc.revision}`,{}).then(apply).then(()=>refresh()).catch(e=>setError(String(e))).finally(()=>setBusy(false));}}>发布此版本</button><span className="charting-help">人工样式在 Agent 后续修改时保留</span></div>
      {!!doc.quality.warnings.length&&<ul className="charting-warnings">{doc.quality.warnings.map((w,i)=><li key={i}>{w}</li>)}</ul>}
      <label>让 Agent 继续改进<textarea rows={2} value={requestText} onChange={e=>setRequestText(e.target.value)} placeholder="例如：改为按销售额降序，并说明最高与最低产品的差异。"/></label><button className="charting-button" disabled={busy||!requestText.trim()||dirty||historical} onClick={()=>void askAgent(true)}>预览修改 Prompt</button>
      <details><summary>高级：Vega-Lite 源配置</summary><textarea className="charting-json" rows={14} value={specText} disabled={historical} onChange={e=>{setSpecText(e.target.value);changed();}} spellCheck={false}/><button className="charting-button" disabled={busy||historical} onClick={()=>void save(true)}>校验并应用 JSON</button></details>
     </section>
    </>:<section className="charting-empty"><span>↗</span><h2>从一个数据问题开始</h2><p>导入数据，写下你想比较、观察或解释的问题。<br/>让 Agent 设计图表，或先用模板查看统一的交互呈现。</p><p className="charting-help">支持 CSV / JSON · 原始数据版本保留 · 修改可回溯</p></section>}
   </main>
  </div>
  {promptOpen&&draft&&createPortal(<div className="charting-modal"><section role="dialog" aria-modal="true" aria-label="Agent 绘图任务"><header><h2>{draft.status==='submitted'?'任务已发送':'发送给 Agent 的完整 Prompt'}</h2><button disabled={sending} onClick={()=>setPromptOpen(false)}>×</button></header><p className="charting-help">{draft.status==='submitted'?'请在 Claude 运行页查看进展；新图表/版本会自动出现在工作台。':delivery?.reason}</p><pre>{draft.prompt}</pre>{error&&<p role="alert" className="charting-error">{error}</p>}<footer><button className="charting-button" onClick={()=>void navigator.clipboard.writeText(draft.prompt).then(()=>setNotice('Prompt 已复制')).catch(()=>setError('复制失败，请选中文本复制'))}>复制 Prompt</button><button className="charting-button" disabled={sending} onClick={()=>setPromptOpen(false)}>关闭</button><button className="charting-button primary" disabled={sending||!delivery?.can_send||draft.status!=='draft'} onClick={()=>void send()}>{sending?'发送中…':draft.status==='submitted'?'已发送':'发送给当前 Agent'}</button></footer></section></div>,document.body)}
 </div>;
}
