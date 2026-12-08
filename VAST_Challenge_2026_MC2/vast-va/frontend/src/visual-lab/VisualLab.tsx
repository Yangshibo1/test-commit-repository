import {useEffect, useMemo, useState} from 'react';
import './visual-lab.css';

interface Event {id:number; when:number; short_name:string; parties:string[]; details:Record<string, unknown>; json_index:number; file_refs:string[]}
interface Topic {name:string; files:string[]; events:Event[]; anchor:number; anchor_time:number; actors:string[]; counts:Record<string,number>}
interface Fixture {schema:string; source:{sha256:string;event_count:number}; days:{when:number;label:string;system_events:number}[]; topics:Topic[]}
const COLORS:Record<string,string> = {queue_subordinate_task:'#427f9c', create_file:'#7f70b1',read_file:'#7f70b1',saidit_post:'#e36749',delete_file:'#b58331'};
const LABELS:Record<string,string> = {queue_subordinate_task:'委派',create_file:'创建',read_file:'读取',saidit_post:'发帖',delete_file:'删除'};
const short = (v:string) => v.replace(/^Agent\/person:|^agent:person:|^person:/,'').split('_').map(w=>w[0].toUpperCase()+w.slice(1)).join(' ');
const date = (v:number) => new Date(v*1000).toISOString().replace('T',' ').slice(0,19);
const dayOf = (v:number) => Math.floor(v/86400)*86400;
const dayCounts = (t:Topic,days:Fixture['days']) => days.map(d=>t.events.filter(e=>dayOf(e.when)===d.when).length);
const actor = (e:Event) => e.parties.find(p=>!p.startsWith('system:')) || e.parties[0];
function target(e:Event) {const v=e.details.target_agent;return typeof v==='string'?v:null;}
function Shape({kind,x,y,selected=false,size=6}:{kind:string;x:number;y:number;selected?:boolean;size?:number}) {
  const color=COLORS[kind]||'#697484';
  return <g>{selected&&<circle cx={x} cy={y} r={size+6} fill="white" stroke={color} strokeWidth="2"/>}
    {kind==='saidit_post'?<path d={`M${x},${y-size-2}l${size+2},${size+2}l-${size+2},${size+2}l-${size+2},-${size+2}Z`} fill={color}/>
    :kind==='delete_file'?<path d={`M${x-size},${y-size}l${size*2},${size*2}m0,-${size*2}l-${size*2},${size*2}`} stroke={color} strokeWidth="3" strokeLinecap="round"/>
    :kind==='create_file'?<rect x={x-size} y={y-size} width={size*2} height={size*2} rx="2" fill={color}/>
    :<circle cx={x} cy={y} r={size} fill={kind==='read_file'?'white':color} stroke={color} strokeWidth="2"/>}
  </g>;
}

export default function VisualLab() {
  const [data,setData]=useState<Fixture|null>(null),[error,setError]=useState('');
  const [name,setName]=useState('SwiftWren'),[day,setDay]=useState<number|null>(null),[start,setStart]=useState<number|null>(null);
  const [selected,setSelected]=useState<number|null>(null),[showEvidence,setShowEvidence]=useState(false);
  const [pinned,setPinned]=useState<number[]>([]),[showMethod,setShowMethod]=useState(false);
  useEffect(()=>{const c=new AbortController();fetch('/visual-lab.json',{signal:c.signal}).then(r=>{
    if(!r.ok) throw Error('样机数据尚未生成，请运行 scripts/build_visual_lab.py 后重新构建。');return r.json();
  }).then(setData).catch(e=>{if(e.name!=='AbortError')setError(e.message);});return()=>c.abort();},[]);
  const topic=data?.topics.find(t=>t.name===name);
  const filtered=useMemo(()=>topic?.events.filter(e=>day===null||dayOf(e.when)===day)||[],[topic,day]);
  const from=start===null?Math.max(0,filtered.length-10):Math.min(start,Math.max(0,filtered.length-10));
  const visible=filtered.slice(from,from+10);
  const picked=topic?.events.find(e=>e.id===selected)||topic?.events.find(e=>e.id===topic.anchor);
  const switchTopic=(n:string)=>{setName(n);setDay(null);setStart(null);setSelected(null);setShowEvidence(false);};
  const select=(t:Topic,e:Event)=>{setName(t.name);setSelected(e.id);setDay(null);setStart(Math.max(0,t.events.findIndex(v=>v.id===e.id)-7));setShowEvidence(true);};
  if(error)return <main className="vl"><p role="alert">{error}</p><a href="/">返回证据浏览器</a></main>;
  if(!data||!topic||!picked)return <main className="vl"><p role="status">正在读取本地真实事件…</p></main>;
  const maxDaily=Math.max(1,...data.topics.flatMap(t=>dayCounts(t,data.days)));
  const maxSystem=Math.max(1,...data.days.map(d=>d.system_events));
  const actors=[...new Set(visible.flatMap(e=>e.parties.filter(p=>!p.startsWith('system:'))))];
  const rowY=(p:string)=>66+actors.indexOf(p)*35;
  const fileY=(i:number)=>66+actors.length*35+24+i*32;
  const height=fileY(1)+42;
  const width=1040,left=174,right=48;
  const xAt=(i:number)=>visible.length===1?(left+width-right)/2:left+i*(width-left-right)/Math.max(1,visible.length-1);
  const totalRefs=data.topics.reduce((sum,t)=>sum+t.events.length,0);
  return <main className="vl">
    <header className="vl-header"><div className="vl-brand"><span className="vl-logo">◈</span><div>VAST <b>ATLAS</b><small>MC2 / 视觉分析实验 02</small></div></div>
      <nav><a href="/">原始证据浏览器 ↗</a><button onClick={()=>setShowMethod(!showMethod)} aria-expanded={showMethod}>设计与口径</button><span className="vl-local"><i/> 本地真实数据</span></nav></header>
    <section className="vl-title"><div><div className="vl-eyebrow">FOLLOW THE TASK. TRACE THE FILE.</div><h1>一条帖子，如何穿过多 Agent 系统？</h1><p>从活动背景进入交互轨迹，再对齐比较历史发帖。</p></div><div className="vl-dataset"><b>{data.source.event_count.toLocaleString()}</b><span>原始事件</span><i/><b>{totalRefs}</b><span>精确文件引用</span></div></section>
    {showMethod&&<section className="vl-method"><strong>当前是设计样机，不是自动分析结论。</strong><p>仅纳入 target、content_source 或 args.path 精确引用三个主题 txt / instructions.md 的记录；未合并不同身份、文件内容或版本。委派箭头表示请求，不代表执行成功；三个主题不是正常对照组。横轴分别标明日期、事件序号和相对秒数。</p><p>本版人工参考本地案例 IR 的焦点与背景、联动选择、时间对齐机制；自动 RAG 生成链路尚未接入 v2 契约。<a href="/">查看完整原始证据</a></p><small>数据 SHA-256：{data.source.sha256}</small></section>}
    <section className="vl-context"><div className="vl-context-title"><span className="vl-section-no">01</span><div><h2>活动背景</h2><small>全系统事件 / UTC 日 · 点击日期聚焦</small></div><button disabled={day===null} onClick={()=>{setDay(null);setStart(null);}}>清除日期</button></div>
      <div className="vl-days">{data.days.map(d=><button key={d.when} className={day===d.when?'active':''} aria-pressed={day===d.when} aria-label={`聚焦 ${d.label}，全系统 ${d.system_events} 条事件`} onClick={()=>{setDay(day===d.when?null:d.when);setStart(null);}}><span className="vl-day-count">{d.system_events.toLocaleString()}</span><span className="vl-day-bar"><i style={{height:`${Math.max(2,d.system_events/maxSystem*34)}px`}}/></span><span>{d.label}</span></button>)}</div>
    </section>
    <div className="vl-workspace"><aside className="vl-catalog"><div className="vl-aside-head"><h2>文件主题</h2><small>精确引用事件 · 每日分布</small></div>
      {data.topics.map((t,index)=>{const counts=dayCounts(t,data.days);return <button className={`vl-topic ${t.name===name?'active':''}`} key={t.name} onClick={()=>switchTopic(t.name)} aria-pressed={t.name===name} aria-label={`切换 ${t.name}`}><span className="vl-topic-id">0{index+1}<span>{t.name===name?'正在追查':'查看轨迹'} →</span></span><h3>{t.name}</h3><div className="vl-topic-count"><b>{t.events.length}</b><span>事件</span></div><svg viewBox={`0 0 ${data.days.length*20} 35`} aria-label={`${t.name} 每日引用数量，共享纵轴`} role="img">{counts.map((n,i)=><rect key={i} x={i*20} y={34-n/maxDaily*30} width="14" height={Math.max(1,n/maxDaily*30)} rx="2" fill={t.name===name?'#427f9c':'#b7c6cb'}><title>{data.days[i].label}：{n}</title></rect>)}</svg><div className="vl-topic-meta"><span>{t.counts.queue_subordinate_task||0} 次委派</span><span>{t.actors.length} 个参与者</span></div></button>})}
      <div className="vl-catalog-note">三组历史发帖线索<br/><span>条形共享纵轴，按 UTC 日聚合。<br/>共同引用 ≠ 因果关系。</span></div>
    </aside><div className="vl-analysis">
      <section className="vl-panel vl-flow"><div className="vl-panel-heading"><div><span className="vl-section-no">02</span><h2>任务交互轨迹 <span>{topic.name}</span></h2></div><div className="vl-pagination"><button aria-label="前十条事件" disabled={from===0} onClick={()=>setStart(Math.max(0,from-10))}>←</button><span>{filtered.length?from+1:0}–{Math.min(from+10,filtered.length)} / {filtered.length}</span><button aria-label="后十条事件" disabled={from+10>=filtered.length} onClick={()=>setStart(from+10)}>→</button></div></div>
        <div className="vl-flow-meta"><span>{day!==null?`${new Date(day*1000).toISOString().slice(5,10)} 日期筛选`:'完整主题 · 按序分段展示'} · 横轴为事件顺序，非时间比例</span><div className="vl-legend">{Object.keys(LABELS).map(k=><span key={k}><svg width="16" height="16" viewBox="0 0 16 16"><Shape kind={k} x={8} y={8} size={4}/></svg>{LABELS[k]}</span>)}</div></div>
        {!visible.length?<div className="vl-empty">该日期没有此主题的精确文件引用。<button onClick={()=>{setDay(null);setStart(null);}}>查看完整主题</button></div>:<div className="vl-chart-scroll"><svg className="vl-sequence" viewBox={`0 0 ${width} ${height}`} role="group" aria-label={`${topic.name} 任务交互泳道，显示 ${visible.length} 条事件`}>
          <defs><marker id="vl-arrow" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="5" markerHeight="5" orient="auto-start-reverse"><path d="M0 0L10 5L0 10Z" fill="#427f9c"/></marker><marker id="vl-file-arrow" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="5" markerHeight="5" orient="auto"><path d="M0 0L10 5L0 10Z" fill="#aab4bd"/></marker></defs>
          <text x="18" y="24" className="vl-chart-label">参与者 / Agent</text><text x={width-right} y="24" textAnchor="end" className="vl-chart-label">事件序号 →</text>
          {actors.map((p,i)=><g key={p}><rect x="8" y={rowY(p)-16} width={width-16} height="32" rx="4" fill={i%2===0?'#f4f7f7':'transparent'}/><text x="18" y={rowY(p)+4} className={p.includes('john_windward')?'vl-john':''}>{short(p)}</text><line x1={left-15} y1={rowY(p)} x2={width-20} y2={rowY(p)} stroke="#dce3e5" strokeDasharray="2 5"/></g>)}
          <line x1="18" y1={fileY(0)-22} x2={width-20} y2={fileY(0)-22} stroke="#e5dfd5"/>
          {topic.files.map((f,i)=><g key={f}><text x="18" y={fileY(i)+4} className="vl-file-label">▤ {i===0?`${topic.name}.txt`:'instructions.md'}</text><line x1={left-15} y1={fileY(i)} x2={width-20} y2={fileY(i)} stroke="#d9d1c5"/></g>)}
          {visible.map((e,i)=>{const x=xAt(i),y=rowY(actor(e)),to=target(e),dest=to?rowY(to):null;const fileIndex=topic.files.indexOf(e.file_refs[0]);const fy=fileY(Math.max(0,fileIndex));const isPicked=e.id===picked.id;return <g key={e.id} role="button" tabIndex={0} className="vl-event" aria-label={`事件 ${e.id} ${LABELS[e.short_name]||e.short_name}`} onClick={()=>{setSelected(e.id);setShowEvidence(true);}} onKeyDown={k=>{if(k.key==='Enter'||k.key===' '){k.preventDefault();setSelected(e.id);setShowEvidence(true);}}}>
            <title>{`#${e.id} · ${date(e.when)} UTC\n${e.short_name}\n${e.parties.map(short).join(' → ')}\n${e.file_refs.join(', ')}`}</title>
            <rect x={x-15} y="34" width="30" height={height-42} fill={isPicked?'#e367490c':'transparent'} rx="6"/>
            <text x={x} y="45" textAnchor="middle" className="vl-event-number">{topic.events.findIndex(v=>v.id===e.id)+1}</text>
            {dest!==null?(dest===y?<path d={`M${x-4} ${y-4}c-18 -26 26 -26 12 0`} fill="none" stroke="#427f9c" strokeWidth="2" markerEnd="url(#vl-arrow)"/>:<line x1={x} y1={y} x2={x} y2={dest+(dest>y?-8:8)} stroke="#427f9c" strokeWidth={isPicked?3:2} markerEnd="url(#vl-arrow)"/>):<line x1={x} y1={y+10} x2={x} y2={fy-9} stroke="#aab4bd" strokeWidth="1.4" strokeDasharray="3 4" markerEnd="url(#vl-file-arrow)"/>}
            <Shape kind={e.short_name} x={x} y={y} selected={isPicked}/>
            {dest!==null&&dest!==y&&<circle cx={x} cy={dest} r="3" fill="white" stroke="#427f9c"/>}
            {e.short_name==='queue_subordinate_task'?<rect x={x-3} y={fy-3} width="6" height="6" fill="white" stroke="#aab4bd"/>:<Shape kind={e.short_name} x={x} y={fy} size={4}/>}
            {e.short_name==='queue_subordinate_task'&&<line x1={x} y1={Math.max(y,dest??y)+8} x2={x} y2={fy-7} stroke="#aab4bd" strokeDasharray="2 5"/>}
          </g>})}
        </svg></div>}
        <div className="vl-flow-foot"><span><i/> 实线：明确委派</span><span><i className="dashed"/> 虚线：文件引用，不代表成功读取</span><span>点击标记核对证据 ↗</span></div>
      </section>
      <section className="vl-panel vl-comparison"><div className="vl-panel-heading"><div><span className="vl-section-no">03</span><h2>发帖前后，是否有相似结构？</h2></div><span className="vl-chip">同一秒数尺度</span></div>
        <svg viewBox="0 0 1040 194" role="group" aria-label="三组历史发帖相对时间对齐比较，发帖时刻为零">
          {[-3,-2,-1,0,1,2,3].map(s=><g key={s}><line x1={250+(s+3)*103} x2={250+(s+3)*103} y1="24" y2="168" stroke={s===0?'#e36749':'#e8ecec'} strokeDasharray={s===0?'4 4':'none'}/><text x={250+(s+3)*103} y="184" textAnchor="middle">{s===0?'发帖 0':`${s>0?'+':''}${s}s`}</text></g>)}
          {data.topics.map((t,i)=><g key={t.name}><rect x="12" y={30+i*44} width="1015" height="37" rx="5" fill={t.name===name?'#f4f7f7':'transparent'}/><text x="22" y={54+i*44} className={t.name===name?'vl-john':''}>{t.name}</text><text x="145" y={54+i*44} className="vl-compare-date">{date(t.anchor_time).slice(5,10)}</text><line x1="250" x2="868" y1={50+i*44} y2={50+i*44} stroke="#d6dfe1"/>{t.events.filter(e=>Math.abs(e.when-t.anchor_time)<=3).map(e=><g key={e.id} role="button" tabIndex={0} className="vl-event" aria-label={`比较 ${t.name} 事件 ${e.id}`} onClick={()=>select(t,e)} onKeyDown={k=>{if(k.key==='Enter'||k.key===' '){k.preventDefault();select(t,e);}}}><title>{`${t.name} #${e.id} ${LABELS[e.short_name]} ${e.when-t.anchor_time}s`}</title><circle cx={250+(e.when-t.anchor_time+3)*103} cy={50+i*44} r="15" fill="transparent"/><Shape kind={e.short_name} x={250+(e.when-t.anchor_time+3)*103} y={50+i*44} selected={selected===e.id}/></g>)}<text x="910" y={54+i*44} className="vl-compare-date">{t.events.filter(e=>Math.abs(e.when-t.anchor_time)<=3).length} 条记录</text></g>)}
        </svg><div className="vl-comparison-foot">窗口：发帖前后 3 秒 · 相似时序是待验证线索，不是因果或正常基线。</div>
      </section>
    </div></div>
    <footer className="vl-footer"><span>VISUAL-FIRST / EVIDENCE-BOUND</span><span>UTC · 记录中的事实交互 · 原始数据只读</span><button onClick={()=>setShowEvidence(true)}>证据与收藏 {pinned.length>0&&`· ${pinned.length}`}</button></footer>
    {showEvidence&&<><button className="vl-scrim" aria-label="关闭证据面板" onClick={()=>setShowEvidence(false)}/><aside className="vl-evidence" aria-label="事件证据面板"><header><div className="vl-eyebrow">ON-DEMAND EVIDENCE</div><button aria-label="关闭证据" onClick={()=>setShowEvidence(false)}>×</button></header><h2>{LABELS[picked.short_name]||picked.short_name} <span>#{picked.id}</span></h2><div className="vl-evidence-route">{picked.parties.filter(p=>!p.startsWith('system:')).map((p,i)=><span key={p+i}>{i>0?'→ ':''}{short(p)}</span>)}</div><p className="vl-evidence-time">{date(picked.when)} UTC</p><div className="vl-fact"><small>{picked.short_name==='queue_subordinate_task'?'请求执行的任务':'记录中的动作'}</small><strong>{picked.short_name==='queue_subordinate_task'?String(picked.details.task):picked.short_name}</strong><span>{picked.file_refs.join(' · ')}</span></div>{picked.short_name==='queue_subordinate_task'&&<p className="vl-evidence-limit">这是委派请求；此记录不能证明目标 Agent 已读取文件。</p>}<button className="vl-save" onClick={()=>setPinned(p=>p.includes(picked.id)?p.filter(id=>id!==picked.id):[...p,picked.id])}>{pinned.includes(picked.id)?'✓ 已加入本次调查':'＋ 加入本次调查'}</button><div className="vl-pin-list">{pinned.map(id=><button key={id} onClick={()=>{const t=data.topics.find(v=>v.events.some(e=>e.id===id));const e=t?.events.find(v=>v.id===id);if(t&&e)select(t,e);}}>#{id}</button>)}</div><details><summary>原始 JSON 与来源</summary><p>events[{picked.json_index}] · SHA-256 {data.source.sha256}</p><pre>{JSON.stringify(Object.fromEntries(Object.entries(picked).filter(([k])=>!['json_index','file_refs'].includes(k))),null,2)}</pre></details><small className="vl-session-note">调查收藏仅在本次页面中保存。</small></aside></>}
  </main>;
}
