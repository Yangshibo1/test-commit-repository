import {useEffect, useRef, useState} from 'react';
import EventTimeline, {formatTime, relativeTime} from './EventTimeline';
import {EventSummary, eventPage, PAGE_SIZE, parseUtc, utcInput} from './core.mjs';
import './mc2.css';

interface Source {path:string; sha256:string; event_count:number}
interface RawEvent {id:number; when:number; short_name:string; parties:string[]; details:unknown; [key:string]:unknown}
interface Evidence {event:RawEvent; json_index:number; source:Source; match_reasons:string[]}
interface Config {source:Source; anchor:{event:RawEvent; json_index:number}; defaults:{start:number; end:number}}
interface Result {events:EventSummary[]; window_count:number; related_count:number; start:number; end:number; mode:string; source:Source}

async function api<T>(path:string, signal:AbortSignal):Promise<T> {
  const response = await fetch('/api/mc2' + path, {signal});
  const body = await response.json();
  if (!response.ok) throw new Error(typeof body.detail === 'string' ? body.detail : body.detail?.message || JSON.stringify(body.detail || body));
  return body;
}

const ACTION_NAMES:Record<string,string> = {saidit_post:'发布帖子',saidit_post_check:'发帖检查',queue_subordinate_task:'委派任务',read_file:'读取文件',create_file:'创建文件',delete_file:'删除文件',check_email:'检查邮件',send_email:'发送邮件',receive_email:'接收邮件'};
const actionName = (value:string) => ACTION_NAMES[value] || value.replace(/_/g,' ');
const personName = (value:string) => value.replace(/^(Agent\/)?person:/,'').replace(/^system:/,'').split('_').map(word=>word.charAt(0).toUpperCase()+word.slice(1)).join(' ');
function TraceMark(){return <svg viewBox="0 0 32 32" fill="none" aria-hidden="true"><path d="M7 7h18M7 16h18M7 25h18" stroke="currentColor" strokeWidth="1.5" opacity=".4"/><path d="m10 7 12 9-12 9" stroke="currentColor" strokeWidth="1.8"/><circle cx="10" cy="7" r="3" fill="currentColor"/><circle cx="22" cy="16" r="3" fill="currentColor"/><circle cx="10" cy="25" r="3" fill="currentColor"/></svg>;}

export default function Mc2Workspace() {
  const [theme,setTheme] = useState('system');
  useEffect(()=>{if(theme==='system')delete document.documentElement.dataset.theme;else document.documentElement.dataset.theme=theme;return()=>{delete document.documentElement.dataset.theme;};},[theme]);
  const [config, setConfig] = useState<Config|null>(null), [result, setResult] = useState<Result|null>(null);
  const [start, setStart] = useState(''), [end, setEnd] = useState(''), [mode, setMode] = useState('related');
  const [selected, setSelected] = useState<number|null>(null), [evidence, setEvidence] = useState<Evidence|null>(null);
  const [page, setPage] = useState(0), [busy, setBusy] = useState(false), [loadingEvidence, setLoadingEvidence] = useState(false);
  const [error, setError] = useState(''), [evidenceError, setEvidenceError] = useState(''), [notice, setNotice] = useState('');
  const queryAbort = useRef<AbortController|null>(null), evidenceAbort = useRef<AbortController|null>(null);
  const resultRef = useRef<Result|null>(null), selectedRef = useRef<number|null>(null);
  const rowRefs = useRef(new Map<number, HTMLTableRowElement>());
  const queryVersion = useRef(0), evidenceVersion = useRef(0);
  const clearSelection = () => {
    evidenceVersion.current++; evidenceAbort.current?.abort();
    selectedRef.current = null; setSelected(null); setEvidence(null); setLoadingEvidence(false); setEvidenceError('');
  };
  const selectEvent = async (id:number) => {
    const snapshot = resultRef.current;
    if (!snapshot || !snapshot.events.some(e => e.id === id)) return;
    evidenceAbort.current?.abort();
    const controller = new AbortController(); evidenceAbort.current = controller;
    const version = ++evidenceVersion.current;
    selectedRef.current = id; setSelected(id); setPage(eventPage(snapshot.events, id)); setNotice('');
    setEvidence(null); setEvidenceError(''); setLoadingEvidence(true);
    try {
      const value = await api<Evidence>(`/events/${id}?source_sha256=${encodeURIComponent(snapshot.source.sha256)}`, controller.signal);
      if (version === evidenceVersion.current && !controller.signal.aborted) {
        if (value.event.id !== id || value.source.sha256 !== snapshot.source.sha256) throw new Error('证据来源或事件 ID 不一致，请重新加载数据。');
        setEvidence(value);
      }
    } catch (e) {if (!controller.signal.aborted && version === evidenceVersion.current) setEvidenceError(String(e));}
    finally {if (version === evidenceVersion.current) setLoadingEvidence(false);}
  };
  const loadEvents = async (cfg:Config, from:number, to:number, nextMode:string) => {
    queryAbort.current?.abort();
    const controller = new AbortController(); queryAbort.current = controller;
    const version = ++queryVersion.current;
    setBusy(true); setError(''); setNotice('');
    // Invalidate old evidence requests while retaining the current frame during reload.
    evidenceVersion.current++; evidenceAbort.current?.abort(); setLoadingEvidence(false);
    try {
      const params = new URLSearchParams({start:String(from), end:String(to), mode:nextMode, source_sha256:cfg.source.sha256});
      const value = await api<Result>(`/events?${params}`, controller.signal);
      if (version !== queryVersion.current || controller.signal.aborted) return;
      if (value.source.sha256 !== cfg.source.sha256) throw new Error('数据源已变化，请重新加载页面。');
      resultRef.current = value; setResult(value);
      const previous = selectedRef.current;
      if (previous !== null && value.events.some(e => e.id === previous)) {
        setPage(eventPage(value.events, previous));
        void selectEvent(previous);
      } else {
        clearSelection(); setPage(0);
        if (previous !== null) setNotice('已选事件不在新结果中，已清除旧详情，请重新选择。');
      }
    } catch (e) {if (!controller.signal.aborted && version === queryVersion.current) setError(String(e));}
    finally {if (version === queryVersion.current) setBusy(false);}
  };
  useEffect(() => {
    const controller = new AbortController();
    void (async () => {
      setBusy(true);
      try {
        const cfg = await api<Config>('/config', controller.signal);
        if (controller.signal.aborted) return;
        setConfig(cfg); setStart(utcInput(cfg.defaults.start)); setEnd(utcInput(cfg.defaults.end));
        await loadEvents(cfg, cfg.defaults.start, cfg.defaults.end, 'related');
      } catch (e) {if (!controller.signal.aborted) {setError(String(e)); setBusy(false);}}
    })();
    return () => {controller.abort(); queryAbort.current?.abort(); evidenceAbort.current?.abort(); queryVersion.current++; evidenceVersion.current++;};
  }, []);
  useEffect(() => {
    if (selected !== null) rowRefs.current.get(selected)?.scrollIntoView({block:'nearest', behavior:matchMedia('(prefers-reduced-motion: reduce)').matches?'auto':'smooth'});
  }, [selected, page, result]);
  const apply = (event:React.FormEvent) => {
    event.preventDefault();
    const from = parseUtc(start), to = parseUtc(end);
    if (!Number.isFinite(from) || !Number.isFinite(to) || from > to) {
      setError('请输入有效 UTC 时间，且开始时间不得晚于结束时间。'); return;
    }
    if (config) void loadEvents(config, from, to, mode);
  };
  const reset = () => {
    if (!config) return;
    setStart(utcInput(config.defaults.start)); setEnd(utcInput(config.defaults.end)); setMode('related');
    void loadEvents(config, config.defaults.start, config.defaults.end, 'related');
  };
  const events = result?.events || [], pages = Math.max(1, Math.ceil(events.length / PAGE_SIZE));
  const visibleEvents = events.slice(page * PAGE_SIZE, (page + 1) * PAGE_SIZE);
  const dirty = !!result && (parseUtc(start) !== result.start || parseUtc(end) !== result.end || mode !== result.mode);

  const picked = events.find(event=>event.id===selected);
  return <div className="mc-workspace">
    <header className="mc-header"><a href="/" className="mc-brand" aria-label="VAST VA 首页"><TraceMark/><span>VAST <b>VA</b></span><span className="mc-challenge">2026 / MC2</span></a><nav aria-label="分析视图"><a href="/" aria-current="page">事件调查</a><a href="/?view=visual-lab">链路对照</a></nav><label className="mc-theme">外观<select aria-label="外观" value={theme} onChange={e=>setTheme(e.target.value)}><option value="system">跟随系统</option><option value="light">浅色</option><option value="dark">深色</option></select></label></header>
    <div className="mc-page-heading"><div><h1>发帖事件调查</h1><p>从 SwiftWren 的发布记录，回查时间窗口内的行为证据。</p></div><span className="mc-readonly">本地数据 · 只读调查</span></div>
    <div className="mc-investigation">
    <aside className="mc-case-rail" aria-label="调查线索">
    {config && <section className="mc-anchor" aria-label="固定发帖锚点">
      <div className="mc-rail-heading"><h2>调查起点</h2><span>发帖锚点</span></div>
      <div className="mc-file"><span className="mc-file-symbol" aria-hidden="true">文</span><div><strong>SwiftWren.txt</strong><small>帖子中的内容来源引用</small></div></div>
      <h3>John Windward</h3><p className="mc-route">发布到 <strong>SaidIT</strong></p>
      <div className="mc-anchor-time"><time>{formatTime(config.anchor.event.when).slice(0,10)}</time><strong>{formatTime(config.anchor.event.when).slice(11,19)}<small>UTC</small></strong></div>
      <button className="mc-anchor-button" disabled={!events.some(e=>e.id===config.anchor.event.id)||busy} onClick={()=>void selectEvent(config.anchor.event.id)}>定位发布记录 <span>#{config.anchor.event.id}</span></button>
      <dl className="mc-rail-facts"><dt>记录类型</dt><dd>{config.anchor.event.short_name}</dd><dt>原始数据</dt><dd>{config.source.event_count.toLocaleString()} 条事件</dd><dt>默认范围</dt><dd>锚点前 24 小时至后 1 小时<small>默认窗口，可在右侧调整</small></dd></dl>
      <details className="mc-method"><summary>关联规则与时间口径</summary><p>直接相关＝锚点、John 本人／Agent 明确参与，或 target/content_source 精确引用 SwiftWren.txt。仅共享 SaidIT 不算相关。</p><p>本页按 when 显示 UTC；不自动换算无时区文字。默认窗口不保证覆盖完整来源过程。</p></details>
      <details className="mc-method"><summary>数据来源与校验</summary><p>{config.source.path}</p><p>SHA-256：{config.source.sha256}</p></details>
    </section>}
    <div className="mc-rail-note"><TraceMark/><strong>引用不是正文，衔接不是因果。</strong><p>保留原始记录与匹配依据。未记录的内容不补写。</p></div>
    </aside>
    <main className="mc-analysis" aria-label="事件分析">
    <section className="mc-query-panel" aria-label="时间窗口筛选"><div className="mc-section-heading"><h2>调查窗口</h2><span>所有时间均为 UTC</span></div>
    <form onSubmit={apply} className="mc-filters">
      <label>开始时间（UTC）<input aria-label="开始时间（UTC）" type="datetime-local" step="1" value={start} onChange={e => setStart(e.target.value)} required /></label>
      <label>结束时间（UTC）<input aria-label="结束时间（UTC）" type="datetime-local" step="1" value={end} onChange={e => setEnd(e.target.value)} required /></label>
      <label>事件范围<select aria-label="事件范围" value={mode} onChange={e => setMode(e.target.value)}><option value="related">直接相关</option><option value="all">窗口内全部事件</option></select></label>
      <div className="mc-filter-actions"><button className="mc-primary" type="submit" disabled={!config || busy}>应用</button><button type="button" onClick={reset} disabled={!config || busy}>恢复默认</button></div>
    </form>
    {dirty && <p className="mc-notice">筛选条件尚未应用，下面仍显示已应用的窗口与模式。</p>}
    </section>
    {error && <div role="alert" className="mc-error">{error}<button type="button" onClick={() => location.reload()}>重新加载</button></div>}
    {busy && <p role="status">正在读取事件…</p>}
    {notice && <p role="status" className="mc-notice">{notice}</p>}
    {result && config && <div className={busy ? 'mc-results mc-loading' : 'mc-results'} aria-busy={busy}>
      <div className="mc-result-meta"><span>当前显示 <strong>{events.length.toLocaleString()}</strong> 条<span className="mc-mode-label">{result.mode === 'related' ? '直接相关' : '窗口内全部'}</span></span><span>窗口内 {result.window_count.toLocaleString()} 条事件 · 直接相关 {result.related_count.toLocaleString()} 条</span></div>
      <EventTimeline events={events} start={result.start} end={result.end} anchor={config.anchor.event} selected={selected} onSelect={id => {if (!busy) void selectEvent(id);}} />
      <div className="mc-detail-grid">
        <section className="mc-card mc-event-section" aria-label="事件表">
          <div className="mc-section-heading"><h2>行为记录</h2><span>点选一行，在右侧核验</span></div>
          <div className="mc-pagination"><button disabled={page === 0 || busy} onClick={() => setPage(p => p - 1)}>上一页</button><span>{page + 1} / {pages} · 每页 {PAGE_SIZE} 条</span><button disabled={page + 1 >= pages || busy} onClick={() => setPage(p => p + 1)}>下一页</button></div>
          <div className="mc-table-wrap"><table><thead><tr><th>时间 / UTC</th><th>事件</th><th>参与者</th><th>关联依据</th></tr></thead><tbody>{visibleEvents.map(event => <tr key={event.id} ref={node => {if (node) rowRefs.current.set(event.id, node); else rowRefs.current.delete(event.id);}} data-event-id={event.id} aria-selected={event.id === selected} className={event.id === selected ? 'mc-selected' : ''} onClick={() => {if (!busy) void selectEvent(event.id);}}>
            <td><span className="mc-table-time">{formatTime(event.when).slice(11,19)}</span><small>{formatTime(event.when).slice(0,10)}</small><small className="mc-relative">{relativeTime(event.when, config.anchor.event.when)}</small></td>
            <td><button className="mc-id-button" aria-pressed={event.id === selected} disabled={busy} onClick={e => {e.stopPropagation(); void selectEvent(event.id);}}>#{event.id}</button><span className="mc-action-label">{actionName(event.short_name)}</span><small title={event.short_name}>{event.short_name}</small></td>
            <td>{event.parties.map(p => <span className="mc-party" key={p} title={p}><span className={p.startsWith('system:')?'mc-entity-icon system':'mc-entity-icon'} aria-hidden="true">{p.startsWith('system:')?'S':'P'}</span>{personName(p)}</span>)}</td>
            <td><span className="mc-match-label">{event.match_reasons.some(r=>r.startsWith('anchor'))?'发帖锚点':event.match_reasons.some(r=>r.startsWith('actor'))?'人员参与':event.match_reasons.length?'文件 / 参与关联':'窗口内记录'}</span><details className="mc-match-detail" onClick={e=>e.stopPropagation()}><summary>匹配依据</summary>{event.match_reasons.join('；') || '窗口内事件（未命中直接相关规则）'}</details></td>
          </tr>)}</tbody></table>{!events.length && <div className="mc-empty"><strong>这个窗口没有匹配记录</strong><p>扩大时间范围，或切换到窗口内全部事件后应用。</p></div>}</div>
        </section>
      </div>
      <p className="mc-applied-range">已应用窗口：{formatTime(result.start)} 至 {formatTime(result.end)}，含边界。数量按唯一事件 ID 统计，不是帖子数。</p>
    </div>}
    </main>
    <aside className="mc-card mc-evidence" aria-label="原始证据">
          <div className="mc-section-heading"><h2 tabIndex={-1}>原始证据</h2>{selected !== null ? <button onClick={clearSelection}>清除选择</button> : <span>待选择</span>}</div>
          {selected === null && <div className="mc-evidence-empty"><svg viewBox="0 0 80 80" fill="none" aria-hidden="true"><rect x="20" y="12" width="40" height="56" rx="5" stroke="currentColor" strokeWidth="1.5"/><path d="M29 27h22M29 35h16M29 43h22M29 51h10" stroke="currentColor" strokeWidth="1.5"/><circle cx="57" cy="56" r="13" fill="var(--mc-surface)" stroke="currentColor" strokeWidth="1.5"/><path d="m53 56 3 3 5-6" stroke="currentColor" strokeWidth="1.5"/></svg><h3>让每一个点都有据可查</h3><p>选择时间线上的点或左侧行为记录，查看人员、动作和完整原始 JSON。</p>{config&&<button className="mc-primary" disabled={busy||!events.some(e=>e.id===config.anchor.event.id)} onClick={()=>void selectEvent(config.anchor.event.id)}>查看发帖锚点</button>}<small>此处展示原始字段，不生成缺失的正文。</small></div>}
          {picked && <div className="mc-evidence-summary"><span className="mc-evidence-id">#{picked.id}</span><h3>{actionName(picked.short_name)}</h3><p>{picked.parties.map(personName).join(' / ')}</p><time>{formatTime(picked.when)}</time><span className="mc-record-type">{picked.short_name}</span></div>}
          {loadingEvidence && <p role="status">正在读取原始记录…</p>}
          {evidenceError && <p role="alert" className="mc-error">{evidenceError}</p>}
          {evidence && <>
            <div className="mc-provenance"><span>来源位置</span><strong>events[{evidence.json_index}]</strong><small>原始数组下标，从 0 开始</small></div>
            <details className="mc-evidence-source"><summary>来源与匹配依据</summary><dl><dt>源文件</dt><dd>{evidence.source.path}</dd><dt>SHA-256</dt><dd>{evidence.source.sha256}</dd><dt>原始位置（零基数组下标）</dt><dd>events[{evidence.json_index}] · id={evidence.event.id}</dd><dt>匹配依据</dt><dd>{evidence.match_reasons.join('；') || '窗口内事件（未命中直接相关规则）'}</dd><dt>派生显示值（不改写原始数据）</dt><dd>{formatTime(evidence.event.when)} · {config?relativeTime(evidence.event.when, config.anchor.event.when):''}</dd></dl></details>
            <div className="mc-raw-heading"><h3>原始记录</h3><span>JSON · 未改写</span></div>
            <pre data-testid="raw-evidence" tabIndex={0}>{JSON.stringify(evidence.event, null, 2)}</pre>
            <p className="mc-note">文件名引用不等于正文；空字段与 null 保持原样。</p>
          </>}
    </aside>
    </div>
    <footer className="mc-footer"><span>VAST Challenge 2026 · MC2</span><span>时间分布与结构化引用用于发现线索，不自动判定因果。</span></footer>
  </div>;
}
