import {useEffect, useMemo, useRef, useState} from 'react';
import {EventSummary, hitEvents, layoutEvents, timeX, utcInput} from './core.mjs';

export const formatTime = (when:number) => utcInput(when).replace('T', ' ') + ' UTC';
export function relativeTime(when:number, anchor:number) {
  const value = when - anchor, seconds = Math.abs(value);
  return `${value < 0 ? '−' : '+'}${Math.floor(seconds / 3600)}h ${Math.floor(seconds % 3600 / 60)}m ${seconds % 60}s`;
}

export default function EventTimeline({events, start, end, anchor, selected, onSelect}: {
  events:EventSummary[]; start:number; end:number; anchor:{id:number; when:number}; selected:number|null; onSelect:(id:number)=>void;
}) {
  const wrap = useRef<HTMLDivElement>(null), canvas = useRef<HTMLCanvasElement>(null);
  const [width, setWidth] = useState(800), [hits, setHits] = useState<EventSummary[]>([]);
  const [hover, setHover] = useState<EventSummary[]>([]);
  const height = 266;
  const layout = useMemo(() => layoutEvents(events, start, end, width), [events, start, end, width]);
  const inWindow = anchor.when >= start && anchor.when <= end;
  useEffect(() => {
    const node = wrap.current;
    if (!node) return;
    const observer = new ResizeObserver(([entry]) => setWidth(Math.max(160, entry.contentRect.width)));
    observer.observe(node);
    return () => observer.disconnect();
  }, []);
  useEffect(() => {setHits([]); setHover([]);}, [events, start, end]);
  useEffect(() => {
    const node = canvas.current;
    if (!node) return;
    const draw = () => {
      const dpr = window.devicePixelRatio || 1;
      node.width = width * dpr; node.height = height * dpr;
      const ctx = node.getContext('2d');
      if (!ctx) return;
      ctx.scale(dpr, dpr);
      const styles = getComputedStyle(node);
      const color = (name:string) => styles.getPropertyValue(name).trim();
      ctx.clearRect(0, 0, width, height);
      ctx.fillStyle = color('--mc-surface'); ctx.fillRect(0, 0, width, height);
      ctx.strokeStyle = color('--mc-grid'); ctx.lineWidth = 1;
      const ticks = width < 500 ? 2 : 4;
      for (let i = 0; i <= ticks; i++) {
        const when = start + (end - start) * i / ticks;
        const x = timeX(when, start, end, width);
        ctx.beginPath(); ctx.moveTo(x, 44); ctx.lineTo(x, 220); ctx.stroke();
        if (i > 0 && i < ticks) {
          ctx.fillStyle = color('--mc-secondary'); ctx.font = '11px system-ui'; ctx.textAlign = 'center';
          ctx.fillText(utcInput(when).slice(5, 16).replace('T', ' '), x, 234);
        }
      }
      if (inWindow) {
        const x = timeX(anchor.when, start, end, width);
        ctx.strokeStyle = color('--mc-ink'); ctx.setLineDash([4, 4]);
        ctx.beginPath(); ctx.moveTo(x, 38); ctx.lineTo(x, 222); ctx.stroke(); ctx.setLineDash([]);
        ctx.fillStyle = color('--mc-ink'); ctx.font = '12px system-ui';
        ctx.textAlign = x > width / 2 ? 'right' : 'left';
        ctx.fillText(`锚点 #${anchor.id}`, x + (x > width / 2 ? -6 : 6), 26);
      }
      ctx.fillStyle = color('--mc-series'); ctx.strokeStyle = color('--mc-surface'); ctx.lineWidth = 2;
      for (const p of layout.points) {
        ctx.beginPath(); ctx.arc(p.x, p.y, 4, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
      }
      const point = layout.points.find(p => p.event.id === selected);
      if (point) {
        ctx.strokeStyle = color('--mc-ink'); ctx.lineWidth = 2;
        ctx.strokeRect(point.x - 7, point.y - 7, 14, 14);
        ctx.fillStyle = color('--mc-ink'); ctx.textAlign = point.x > width / 2 ? 'right' : 'left';
        ctx.font = '12px system-ui'; ctx.fillText(`选中 #${selected}`, point.x, 244);
      }
    };
    draw();
    const media = matchMedia('(prefers-color-scheme: dark)');
    media.addEventListener('change', draw);
    const observer = new MutationObserver(draw);
    observer.observe(document.documentElement, {attributes:true, attributeFilter:['data-theme']});
    return () => {media.removeEventListener('change', draw); observer.disconnect();};
  }, [layout, width, start, end, inWindow, anchor.id, anchor.when, selected]);
  const pointerHits = (event:React.MouseEvent<HTMLCanvasElement>) => {
    const rect = event.currentTarget.getBoundingClientRect();
    return hitEvents(layout, (event.clientX - rect.left) * width / rect.width, event.clientY - rect.top);
  };
  return <section className="mc-card" aria-labelledby="mc-timeline-title">
    <div className="mc-section-heading"><h2 id="mc-timeline-title">事件时间线</h2><span>{events.length.toLocaleString()} 条事件 · 横轴为 UTC 时间</span></div>
    <p className="mc-note">圆点＝事件；虚线＝发帖锚点；方框＝选中事件。纵向错开仅为避让，不表示数量、类别或因果。</p>
    {!inWindow && <p className="mc-notice">锚点在当前窗口{anchor.when < start ? '之前 ←' : '之后 →'}；没有将其挤入图内。</p>}
    <div ref={wrap} className="mc-timeline">
      <canvas ref={canvas} style={{width:'100%', height}} role="img" aria-label={`事件时间线，${events.length} 条事件；可通过下方事件表用键盘逐个选择。`}
        onPointerMove={e => setHover(pointerHits(e))} onPointerLeave={() => setHover([])}
        onClick={e => {const candidates = pointerHits(e); setHits(candidates); if (candidates.length === 1) onSelect(candidates[0].id);}} />
      <div className="mc-axis"><span>{formatTime(start)}</span><span>{formatTime(end)}</span></div>
    </div>
    <div className="mc-hover" role="status">{hover.length === 1
      ? `#${hover[0].id} · ${hover[0].short_name} · ${formatTime(hover[0].when)} · ${hover[0].match_reasons.join('；') || '窗口内事件（未命中直接相关规则）'}`
      : hover.length > 1 ? `此处命中 ${hover.length} 条事件，点击展开候选列表。` : '悬停查看事件；点击选中。也可在下方表格用键盘选择。'}</div>
    {hits.length > 1 && <div className="mc-candidates"><strong>重叠候选 · {hits.length} 条，请明确选择</strong><ul>{hits.map(e => <li key={e.id}><button onClick={() => onSelect(e.id)} aria-pressed={e.id === selected}>#{e.id} · {formatTime(e.when)} · {e.short_name}</button></li>)}</ul></div>}
    {events.length > 300 && <p className="mc-notice">当前事件较密集。可缩小时间窗口；重叠处点击后逐条选择，或通过表格核查。未做采样或丢弃事件。</p>}
    {!events.length && <p className="mc-notice">当前窗口／规则下没有匹配事件，不代表相关行为不存在。</p>}
  </section>;
}
