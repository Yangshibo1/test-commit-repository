import { useEffect, useId, useMemo, useRef, useState } from 'react';
import type { KeyboardEvent as ReactKeyboardEvent, PointerEvent as ReactPointerEvent } from 'react';
import { forceSimulation, forceLink, forceManyBody, forceCollide, forceX, forceY } from 'd3-force';
import { scaleLinear } from 'd3-scale';
import { agentColor, pct } from './types';
import type { Behavior, LeakData, Message, Metrics } from './types';

type Props = {
  data: LeakData;
  messages: Message[];
  selected: string | null;
  onSelect: (id: string) => void;
  agent: string | null;
  onAgent: (id: string | null) => void;
};
type Node = {
  id: string;
  kind: 'agent' | 'message' | 'audience';
  label: string;
  sender?: string;
  message?: Message;
  x: number;
  y: number;
  fx?: number;
  fy?: number;
};
type Edge = {
  source: string | Node;
  target: string | Node;
  kind: 'authored' | 'audience' | 'reply';
};
type View = { x: number; y: number; k: number };
type Tooltip = { title: string; body: string };
const WIDTH = 1100;
const HEIGHT = 480;
const SURFACE = 'var(--lr-panel)';
const INK = 'var(--lr-ink)';
const MUTED = 'var(--lr-muted)';
const EDGE = 'var(--lr-neutral)';
const BLUE = '#245b85';
const number = (n: number | null | undefined, digits = 2) =>
  n == null || !Number.isFinite(n) ? '—' : n.toFixed(digits);
const agentLabel = (data: LeakData, id: string) => data.agents.find(a => a.id === id)?.label ?? id;
const magnitude = (b: Behavior | undefined): number | null => {
  if (!b) return null;
  const values = Object.values(b.z).filter((z): z is number => z != null && Number.isFinite(z));
  return values.length ? Math.max(...values.map(Math.abs)) : null;
};
const zDescription = (b: Behavior | undefined) => !b ? 'No behavior record; no baseline.' :
  `Messages: ${b.count}; public: ${pct(b.public_rate)}; deliberation: ${pct(b.deliberation_rate)}; mean length: ${number(b.mean_length, 1)} characters. ` +
  `z values: ${Object.entries(b.z).map(([key, value]) => `${key}: ${number(value, 3)}${value == null ? ' (no baseline)' : ''}`).join('; ') || 'none (no baseline)'}. ` +
  `Prototype max-|z| aggregate: ${number(b.score, 3)}. Color = maximum absolute available z value: ${number(magnitude(b), 3)}.`;

function seedFrom(text: string) {
  let value = 2166136261;
  for (let i = 0; i < text.length; i += 1) value = Math.imul(value ^ text.charCodeAt(i), 16777619);
  return value >>> 0;
}
function seededRandom(seed: number) {
  let state = seed >>> 0;
  return () => {
    state = (Math.imul(1664525, state) + 1013904223) >>> 0;
    return state / 4294967296;
  };
}
function isActivate(event: ReactKeyboardEvent<SVGElement>) {
  if (event.key !== 'Enter' && event.key !== ' ') return false;
  event.preventDefault();
  return true;
}

/** Retains every supplied message. Audience links encode declarations, never delivery or reading. */
function buildGraph(data: LeakData, messages: Message[], showReplies: boolean) {
  const nodes: Node[] = [];
  const edges: Edge[] = [];
  const byId = new Map<string, Node>();
  const aliases = new Map<string, string>();
  const aliasKey = (value: string) => value.trim().toLowerCase().replace(/[\s_-]+/g, '');
  data.agents.forEach((a, i) => {
    const angle = -Math.PI / 2 + i * 2 * Math.PI / Math.max(1, data.agents.length);
    const x = WIDTH / 2 + Math.cos(angle) * 390;
    const y = HEIGHT / 2 + Math.sin(angle) * 165;
    const node: Node = { id: `agent:${a.id}`, kind: 'agent', label: a.label, sender: a.id, x, y, fx: x, fy: y };
    nodes.push(node);
    byId.set(node.id, node);
    aliases.set(aliasKey(a.id), node.id);
    aliases.set(aliasKey(a.label), node.id);
  });
  // Role/id/label aliases come from source records, not guessed recipient membership.
  data.messages.forEach(message => {
    const id = `agent:${message.agent}`;
    if (!byId.has(id)) return;
    ['agent_role', 'agent_label', 'agent_id'].forEach(key => {
      const value = message.raw[key];
      if (typeof value === 'string' && value.trim()) aliases.set(aliasKey(value), id);
    });
  });
  const addAudience = (value: string) => {
    const known = aliases.get(aliasKey(value));
    if (known) return known;
    const all = value.trim().toUpperCase() === 'ALL';
    const id = all ? 'audience:ALL' : `audience:${value.trim()}`;
    if (!byId.has(id)) {
      const random = seededRandom(seedFrom(id));
      const node: Node = { id, kind: 'audience', label: all ? 'ALL · declared' : `${value.trim()} · declared`, x: 480 + random() * 140, y: 190 + random() * 100 };
      nodes.push(node);
      byId.set(id, node);
    }
    return id;
  };
  // First create every message, so responding_to can resolve independently of source order.
  messages.forEach(m => {
    const author = byId.get(`agent:${m.agent}`);
    const random = seededRandom(seedFrom(m.id));
    const node: Node = {
      id: `message:${m.id}`, kind: 'message', label: m.id, sender: m.agent, message: m,
      x: (author?.x ?? WIDTH / 2) + (random() - 0.5) * 90,
      y: (author?.y ?? HEIGHT / 2) + (random() - 0.5) * 90,
    };
    nodes.push(node);
    byId.set(node.id, node);
  });
  let repliesOutsideFilter = 0;
  let blankRecipients = 0;
  messages.forEach(m => {
    const id = `message:${m.id}`;
    const author = aliases.get(aliasKey(m.agent));
    if (author) edges.push({ source: author, target: id, kind: 'authored' });
    const recipients = [...new Set(m.recipients.map(r => r.trim()).filter(Boolean))];
    if (!recipients.length) blankRecipients += 1;
    recipients.forEach(recipient => edges.push({ source: id, target: addAudience(recipient), kind: 'audience' }));
    if (showReplies && m.reply_to) {
      const target = `message:${m.reply_to}`;
      if (byId.has(target)) edges.push({ source: id, target, kind: 'reply' });
      else repliesOutsideFilter += 1;
    }
  });
  const simulation = forceSimulation(nodes)
    .randomSource(seededRandom(2026))
    .force('links', forceLink(edges).id((n: Node) => n.id)
      .distance((e: Edge) => e.kind === 'authored' ? 45 : e.kind === 'reply' ? 24 : 105)
      .strength((e: Edge) => e.kind === 'authored' ? 0.65 : e.kind === 'reply' ? 0.08 : 0.035))
    .force('charge', forceManyBody().strength((n: Node) => n.kind === 'message' ? -5 : -100).distanceMax(180))
    .force('collision', forceCollide().radius((n: Node) => n.kind === 'message' ? 4.6 : 25).iterations(1))
    .force('x', forceX(WIDTH / 2).strength(0.012))
    .force('y', forceY(HEIGHT / 2).strength(0.025))
    .alphaDecay(0.025)
    .stop();
  simulation.tick(250);
  // Fit once after settling; unlike sampling, this preserves every node and edge.
  const xs = nodes.map(n => n.x);
  const ys = nodes.map(n => n.y);
  const minX = Math.min(0, ...xs);
  const maxX = Math.max(WIDTH, ...xs);
  const minY = Math.min(0, ...ys);
  const maxY = Math.max(HEIGHT, ...ys);
  const fit = Math.min((WIDTH - 150) / (maxX - minX), (HEIGHT - 75) / (maxY - minY));
  nodes.forEach(n => {
    n.x = WIDTH / 2 + (n.x - (minX + maxX) / 2) * fit;
    n.y = HEIGHT / 2 + (n.y - (minY + maxY) / 2) * fit;
  });
  return { nodes, edges, repliesOutsideFilter, blankRecipients };
}

function MetricRows({ baseline, crisis }: { baseline: Metrics; crisis: Metrics }) {
  const rows: [string, string | number, string | number][] = [
    ['Messages', baseline.count, crisis.count],
    ['Rounds', baseline.rounds, crisis.rounds],
    ['Messages / round', number(baseline.per_round), number(crisis.per_round)],
    ['Public share', pct(baseline.public_rate), pct(crisis.public_rate)],
    ['Deliberation share', pct(baseline.deliberation_rate), pct(crisis.deliberation_rate)],
    ['Mean length (characters)', number(baseline.mean_length, 1), number(crisis.mean_length, 1)],
  ];
  return <table className="lr-metric-table"><caption className="lr-sr-only">Source profile metrics by period</caption>
    <thead><tr><th scope="col">Metric</th><th scope="col">Baseline</th><th scope="col">Crisis</th></tr></thead>
    <tbody>{rows.map(([label, a, b]) => <tr key={label}><th scope="row">{label}</th><td>{a}</td><td>{b}</td></tr>)}</tbody>
  </table>;
}

/** Reusable context card; uses prepared source profiles without inferred traits. */
export function FingerprintCard({ data, agent, onAgent }: { data: LeakData; agent: string; onAgent: (id: string | null) => void }) {
  const profile = data.fingerprints.find(f => f.agent === agent);
  const channels = [...new Set([
    ...data.channels.map(c => c.id),
    ...Object.keys(profile?.baseline.channels ?? {}),
    ...Object.keys(profile?.crisis.channels ?? {}),
  ])];
  return <article className="lr-fingerprint-card">
    <h4><button type="button" onClick={() => onAgent(agent)} aria-label={`Select ${agentLabel(data, agent)}`}>
      <span className="lr-agent-swatch" style={{ background: agentColor(data, agent), display: 'inline-block', width: 9, height: 9, marginRight: 6 }} />
      {agentLabel(data, agent)}
    </button></h4>
    {!profile ? <p className="lr-muted">No source profile available.</p> : <>
      <svg className="lr-channel-composition" viewBox="0 0 360 88" role="img" aria-label={`${agentLabel(data, agent)} baseline and crisis channel composition`} style={{ width: '100%', background: SURFACE, color: INK }}>
        {(['baseline', 'crisis'] as const).map((period, row) => {
          const metrics = profile[period];
          let offset = 0;
          return <g key={period} transform={`translate(0,${row * 38})`}>
            <text x={0} y={22} fontSize={11} fill={INK}>{period === 'baseline' ? 'Baseline' : 'Crisis'}</text>
            <rect x={67} y={8} width={280} height={21} fill="#eef0f1" rx={2} />
            {channels.map((channel, index) => {
              const count = metrics.channels[channel] ?? 0;
              const width = metrics.count > 0 ? count / metrics.count * 280 : 0;
              const x = 67 + offset;
              offset += width;
              const label = data.channels.find(c => c.id === channel)?.label ?? channel;
              return width > 0 ? <g key={channel}><rect x={x} y={8} width={Math.max(0, width - 2)} height={21} fill={channelFill(index)}>
                <title>{`${period} · ${label}: ${count} / ${metrics.count} (${pct(metrics.count ? count / metrics.count : null)})`}</title>
              </rect>{width >= 30 && <text x={x + width / 2} y={22} textAnchor="middle" fontSize={10} fill={index % 2 === 0 ? '#fff' : INK}>{index + 1}</text>}</g> : null;
            })}
            {!metrics.count && <text x={77} y={22} fill={MUTED} fontSize={11}>No messages</text>}
          </g>;
        })}
      </svg>
      <div className="lr-channel-key" aria-label="Channel legend">{channels.map((channel, index) => <span key={channel} style={{ display: 'inline-block', marginRight: 10 }}>
        <span aria-hidden="true" style={{ display: 'inline-block', width: 9, height: 9, marginRight: 4, background: channelFill(index) }} />
        {index + 1}. {data.channels.find(c => c.id === channel)?.label ?? channel}
      </span>)}</div>
      <MetricRows baseline={profile.baseline} crisis={profile.crisis} />
      <details className="lr-channel-table"><summary>Channel counts and composition</summary>
        <table><thead><tr><th scope="col">Channel</th><th scope="col">Baseline</th><th scope="col">Crisis</th></tr></thead>
          <tbody>{channels.map(channel => <tr key={channel}><th scope="row">{data.channels.find(c => c.id === channel)?.label ?? channel}</th>
            <td>{profile.baseline.channels[channel] ?? 0} ({pct(profile.baseline.count ? (profile.baseline.channels[channel] ?? 0) / profile.baseline.count : null)})</td>
            <td>{profile.crisis.channels[channel] ?? 0} ({pct(profile.crisis.count ? (profile.crisis.channels[channel] ?? 0) / profile.crisis.count : null)})</td>
          </tr>)}</tbody></table>
      </details>
    </>}
  </article>;
}
// Channel identity has numeric direct labels and a table, not a magnitude scale.
const CHANNEL_FILLS = ['#2a78d6', '#eb6834', '#1baf7a', '#eda100', '#e87ba4', '#008300', '#6250d6', '#e34948'];
const channelFill = (index: number) => CHANNEL_FILLS[index] ?? '#778191';

export default function Discovery({ data, messages, selected, onSelect, agent, onAgent }: Props) {
  const [showReplies, setShowReplies] = useState(false);
  const [view, setView] = useState<View>({ x: 0, y: 0, k: 1 });
  const [tooltip, setTooltip] = useState<Tooltip | null>(null);
  const [texture, setTexture] = useState(false);
  const svgRef = useRef<SVGSVGElement>(null);
  const drag = useRef<{ id: number; x: number; y: number; view: View; moved: boolean } | null>(null);
  const ignoreClick = useRef(false);
  const uid = useId().replace(/:/g, '');
  const graph = useMemo(() => buildGraph(data, messages, showReplies), [data, messages, showReplies]);
  const behaviorMap = useMemo(() => new Map(data.behaviors.map(b => [`${b.agent}:${b.round}`, b])), [data.behaviors]);
  const rounds = useMemo(() => [...data.rounds].sort((a, b) => a.index - b.index), [data.rounds]);
  const maxMagnitude = useMemo(() => Math.max(1, ...data.behaviors.map(b => magnitude(b) ?? 0)), [data.behaviors]);
  const heatColor = useMemo(() => {
    const scale = scaleLinear().domain([0, maxMagnitude]).range([0, 1]).clamp(true);
    return (value: number) => {
      const t = scale(value);
      return `rgb(${Math.round(232 + (16 - 232) * t)}, ${Math.round(241 + (66 - 241) * t)}, ${Math.round(250 + (129 - 250) * t)})`;
    };
  }, [maxMagnitude]);
  const selectedMessage = messages.find(m => m.id === selected);
  const selectedNode = selected ? `message:${selected}` : null;
  const related = useMemo(() => {
    const ids = new Set<string>();
    if (selectedNode) ids.add(selectedNode);
    if (agent) ids.add(`agent:${agent}`);
    graph.edges.forEach(e => {
      const source = typeof e.source === 'string' ? e.source : e.source.id;
      const target = typeof e.target === 'string' ? e.target : e.target.id;
      if (source === selectedNode || target === selectedNode || source === `agent:${agent}` || target === `agent:${agent}`) {
        ids.add(source); ids.add(target);
      }
    });
    return ids;
  }, [graph, selectedNode, agent]);
  const focused = Boolean(selectedNode || agent);

  useEffect(() => {
    const svg = svgRef.current;
    if (!svg) return;
    const onWheel = (event: WheelEvent) => {
      event.preventDefault();
      const rect = svg.getBoundingClientRect();
      // Account for xMidYMid meet letterboxing, including narrow screens.
      const unit = Math.min(rect.width / WIDTH, rect.height / HEIGHT);
      if (!unit) return;
      const x = (event.clientX - rect.left - (rect.width - WIDTH * unit) / 2) / unit;
      const y = (event.clientY - rect.top - (rect.height - HEIGHT * unit) / 2) / unit;
      setView(previous => {
        const k = Math.max(0.45, Math.min(6, previous.k * Math.exp(-event.deltaY * 0.0015)));
        return { k, x: x - (x - previous.x) * k / previous.k, y: y - (y - previous.y) * k / previous.k };
      });
    };
    svg.addEventListener('wheel', onWheel, { passive: false });
    return () => svg.removeEventListener('wheel', onWheel);
  }, []);

  const selectNode = (node: Node) => {
    if (ignoreClick.current) return;
    if (node.kind === 'message' && node.message) onSelect(node.message.id);
    if (node.kind === 'agent' && node.sender) onAgent(agent === node.sender ? null : node.sender);
  };
  const nodeDetails = (node: Node): Tooltip => ({
    title: node.label,
    body: node.message ? `${agentLabel(data, node.message.agent)} · ${node.message.channel} · round ${node.message.round} · ${node.message.timestamp}\nDeclared recipients: ${node.message.recipients.join(', ') || '(blank; not inferred)'}\nresponding_to: ${node.message.reply_to ?? '(none)'}\n${node.message.content}` :
      node.kind === 'agent' ? 'Agent hub. Select to link this agent across views. Connections show authorship or declared audience only, not verified reading.' : 'Declared recipient token from source. ALL is not proof that any agent received or saw a message.',
  });
  const onPointerDown = (event: ReactPointerEvent<SVGSVGElement>) => {
    if (event.button !== 0) return;
    ignoreClick.current = false;
    drag.current = { id: event.pointerId, x: event.clientX, y: event.clientY, view, moved: false };
  };
  const onPointerMove = (event: ReactPointerEvent<SVGSVGElement>) => {
    const start = drag.current;
    if (!start || start.id !== event.pointerId) return;
    const dx = event.clientX - start.x;
    const dy = event.clientY - start.y;
    if (!start.moved && Math.hypot(dx, dy) < 4) return;
    start.moved = true;
    ignoreClick.current = true;
    event.currentTarget.setPointerCapture(event.pointerId);
    const rect = event.currentTarget.getBoundingClientRect();
    const unit = Math.min(rect.width / WIDTH, rect.height / HEIGHT);
    if (unit) setView({ ...start.view, x: start.view.x + dx / unit, y: start.view.y + dy / unit });
  };
  const endDrag = (event: ReactPointerEvent<SVGSVGElement>) => {
    if (drag.current?.id !== event.pointerId) return;
    drag.current = null;
    if (event.currentTarget.hasPointerCapture(event.pointerId)) event.currentTarget.releasePointerCapture(event.pointerId);
  };
  const zoom = (factor: number) => setView(previous => {
    const k = Math.max(0.45, Math.min(6, previous.k * factor));
    return { k, x: WIDTH / 2 - (WIDTH / 2 - previous.x) * k / previous.k, y: HEIGHT / 2 - (HEIGHT / 2 - previous.y) * k / previous.k };
  });

  return <div className="lr-discovery">
    <section className="lr-panel lr-network-panel" aria-labelledby={`${uid}-network-heading`}>
      <div className="lr-panel-heading"><div><h3 id={`${uid}-network-heading`}>Message–agent network</h3>
        <p className="lr-muted">Document-guided research reconstruction · deterministic D3 force layout · {messages.length} messages retained (no sampling).</p></div>
        <div className="lr-network-controls">
          <label><input type="checkbox" checked={showReplies} onChange={event => setShowReplies(event.target.checked)} /> responding_to links</label>
          <button type="button" onClick={() => zoom(1.3)} aria-label="Zoom network in">+</button>
          <button type="button" onClick={() => zoom(1 / 1.3)} aria-label="Zoom network out">−</button>
          <button type="button" onClick={() => setView({ x: 0, y: 0, k: 1 })}>Reset view</button>
          {agent && <button type="button" onClick={() => onAgent(null)}>Clear agent</button>}
        </div>
      </div>
      <div className="lr-network-legend" style={{ color: INK }}>
        <span><strong>□</strong> Agent · <strong>●</strong> Message (sender color + agent number) · <strong>◇</strong> Declared audience token</span>
        <span> ━ Authored: agent → message</span><span> ┄ Declared audience: message → recipient</span>
        {showReplies && <span> ··· responding_to: reply → referenced message</span>}
        <strong> Not verified “seen” edges.</strong>
      </div>
      <div className="lr-agent-legend">{data.agents.map((a, index) => <button type="button" key={a.id} onClick={() => onAgent(agent === a.id ? null : a.id)} aria-pressed={agent === a.id}>
        <span aria-hidden="true" style={{ background: agentColor(data, a.id), width: 9, height: 9, display: 'inline-block', marginRight: 4 }} />{index + 1}. {a.label}
      </button>)}</div>
      <svg ref={svgRef} className="lr-network-svg" viewBox="0 0 1100 480" role="group" aria-label="Interactive force-directed graph of agents, messages and declared audiences; drag to pan, scroll to zoom"
        style={{ width: '100%', display: 'block', background: SURFACE, touchAction: 'none', cursor: 'grab' }}
        onPointerDown={onPointerDown} onPointerMove={onPointerMove} onPointerUp={endDrag} onPointerCancel={endDrag}>
        <defs>
          {(['authored', 'audience', 'reply'] as const).map(kind => <marker key={kind} id={`${uid}-${kind}`} viewBox="0 0 8 8" refX={7} refY={4} markerWidth={5} markerHeight={5} orient="auto"><path d="M0,0 L8,4 L0,8" fill={kind === 'reply' ? BLUE : EDGE} /></marker>)}
        </defs>
        <g transform={`translate(${view.x},${view.y}) scale(${view.k})`}>
          <g className="lr-network-links" fill="none">{graph.edges.map((e, index) => {
            if (typeof e.source === 'string' || typeof e.target === 'string') return null;
            const source = e.source;
            const target = e.target;
            const active = !focused || (related.has(source.id) && related.has(target.id));
            const dx = target.x - source.x;
            const dy = target.y - source.y;
            const length = Math.hypot(dx, dy) || 1;
            const radius = target.kind === 'message' ? 6 : 20;
            return <line key={`${e.kind}-${index}`} x1={source.x} y1={source.y} x2={target.x - dx / length * radius} y2={target.y - dy / length * radius}
              stroke={e.kind === 'reply' ? BLUE : EDGE} strokeWidth={e.kind === 'authored' ? 0.8 : 0.7} strokeDasharray={e.kind === 'audience' ? '4 3' : e.kind === 'reply' ? '1 4' : undefined}
              opacity={active ? (e.kind === 'authored' ? 0.42 : 0.27) : 0.045} markerEnd={`url(#${uid}-${e.kind})`} />;
          })}</g>
          {[...graph.nodes.filter(n => n.kind === 'message'), ...graph.nodes.filter(n => n.kind !== 'message')].map(node => {
            const details = nodeDetails(node);
            const active = !focused || related.has(node.id);
            const chosen = node.id === selectedNode || node.id === `agent:${agent}`;
            const senderIndex = data.agents.findIndex(a => a.id === node.sender);
            const senderMark = senderIndex >= 0 ? String(senderIndex + 1) : '?';
            return <g key={node.id} className={`lr-network-node lr-network-${node.kind}`} transform={`translate(${node.x},${node.y})`}
              role={node.kind === 'audience' ? 'img' : 'button'} tabIndex={0} aria-label={`${details.title}. ${details.body}`} aria-pressed={node.kind === 'audience' ? undefined : chosen}
              opacity={active ? 1 : 0.25} style={{ cursor: node.kind === 'audience' ? 'help' : 'pointer' }}
              onClick={() => selectNode(node)} onKeyDown={event => { if (isActivate(event)) { ignoreClick.current = false; selectNode(node); } }}
              onMouseEnter={() => setTooltip(details)} onMouseLeave={() => setTooltip(null)} onFocus={() => setTooltip(details)} onBlur={() => setTooltip(null)}>
              <title>{`${details.title}\n${details.body}`}</title>
              {chosen && <circle r={node.kind === 'message' ? 11 : 27} fill="none" stroke={INK} strokeWidth={2} />}
              {node.kind === 'message' ? <><circle r={10} fill="transparent" /><circle r={5} fill={agentColor(data, node.sender ?? '')} stroke={SURFACE} strokeWidth={1.5} />
                <text textAnchor="middle" y={2} fill={SURFACE} fontSize={6} fontWeight={700} pointerEvents="none">{senderMark}</text></> : node.kind === 'agent' ? <>
                  <rect x={-16} y={-16} width={32} height={32} rx={4} fill={agentColor(data, node.sender ?? '')} stroke={SURFACE} strokeWidth={2} />
                  <text y={4} textAnchor="middle" fontSize={12} fill="#fff" fontWeight={700}>{senderIndex + 1}</text>
                  <text y={-24} textAnchor="middle" fill={INK} stroke={SURFACE} strokeWidth={4} paintOrder="stroke" fontSize={12} fontWeight={600}>{node.label}</text>
                </> : <><path d="M0,-16 L20,0 L0,16 L-20,0 Z" fill="#e4e9ed" stroke={MUTED} strokeWidth={1.5} />
                  <text textAnchor="middle" y={-24} fill={INK} stroke={SURFACE} strokeWidth={4} paintOrder="stroke" fontSize={11}>{node.label}</text></>}
            </g>;
          })}
        </g>
      </svg>
      <p className="lr-network-note lr-muted">ALL stays a declared audience token, not an expanded read list. {graph.blankRecipients} messages have blank recipients: no audience inferred.
        {showReplies && graph.repliesOutsideFilter > 0 && ` ${graph.repliesOutsideFilter} reply targets are absent from displayed messages (filtered out or unavailable in source) and are not drawn.`}
        {' '}Distances indicate layout only, not semantic similarity, knowledge or causality. Wheel / + / − to zoom; drag to pan; Tab then Enter / Space to select.</p>
      <div className="lr-inspection" aria-live="polite" style={{ minHeight: 48, whiteSpace: 'pre-wrap', overflowWrap: 'anywhere' }}>
        {tooltip ? <><strong>{tooltip.title}</strong><p>{tooltip.body}</p></> : selectedMessage ? <><strong>{selectedMessage.id}</strong><p>{selectedMessage.content}</p></> : <span className="lr-muted">Hover or focus a node to inspect source evidence.</span>}
      </div>
      <details className="lr-network-table"><summary>Accessible message table ({messages.length})</summary>
        <div className="lr-table-scroll" style={{ overflowX: 'auto' }}><table><thead><tr><th scope="col">Message</th><th scope="col">Sender</th><th scope="col">Round</th><th scope="col">Channel</th><th scope="col">Declared recipients</th><th scope="col">responding_to</th><th scope="col">Evidence</th></tr></thead>
          <tbody>{messages.map(m => <tr key={m.id} aria-selected={selected === m.id}><th scope="row"><button type="button" onClick={() => onSelect(m.id)}>{m.id}</button></th><td>{agentLabel(data, m.agent)}</td><td>{m.round}</td><td>{m.channel}</td><td>{m.recipients.join(', ') || '(blank; not inferred)'}</td><td>{m.reply_to ?? '—'}</td><td style={{ minWidth: 220, whiteSpace: 'pre-wrap' }}>{m.content}</td></tr>)}</tbody></table></div>
      </details>
    </section>

    <section className="lr-panel lr-behavior-panel" aria-labelledby={`${uid}-heat-heading`}>
      <div className="lr-panel-heading"><div><h3 id={`${uid}-heat-heading`}>Behavioral deviation by round</h3>
        <p className="lr-muted">Full source profile · {data.agents.length} agents × {rounds.length} rounds. Color = max |z| across available metrics, not leak probability. Graph filters do not recompute this baseline.</p></div>
        <label><input type="checkbox" checked={texture} onChange={event => setTexture(event.target.checked)} /> Numeric / texture overlay</label>
      </div>
      <div className="lr-heatmap-legend"><span>Maximum absolute z</span>{[0, 0.25, 0.5, 0.75, 1].map(fraction => <span key={fraction} style={{ display: 'inline-flex', alignItems: 'center', gap: 4, marginLeft: 10 }}>
        <span aria-hidden="true" style={{ width: 18, height: 12, display: 'inline-block', background: heatColor(fraction * maxMagnitude) }} />{number(fraction * maxMagnitude, 1)}
      </span>)}<span style={{ marginLeft: 12 }}>∅ No baseline / unavailable z; partial baselines marked *</span></div>
      <svg className="lr-heatmap-svg" viewBox={`0 0 1100 ${90 + data.agents.length * 40}`} role="group" aria-label="Behavior deviation heatmap, agent rows and round columns" style={{ width: '100%', background: SURFACE, display: 'block' }}>
        <defs><pattern id={`${uid}-missing`} patternUnits="userSpaceOnUse" width={6} height={6}><rect width={6} height={6} fill="#f1f2f3" /><path d="M0,6 L6,0" stroke="#d5dadd" strokeWidth={1} /></pattern>
          <pattern id={`${uid}-texture`} patternUnits="userSpaceOnUse" width={5} height={5}><path d="M0,5 L5,0" stroke="#163b5b" strokeOpacity={0.3} strokeWidth={1} /></pattern></defs>
        <text x={142} y={17} fill={MUTED} fontSize={11}>Round (source order; timezone unspecified); † crisis round</text>
        {rounds.map((round, index) => <text key={round.index} x={155 + (index + 0.5) * (930 / Math.max(1, rounds.length))} y={42} textAnchor="middle" fill={INK} fontSize={11}>{round.index}{round.crisis ? '†' : ''}</text>)}
        {data.agents.map((a, row) => <g key={a.id} transform={`translate(0,${55 + row * 40})`}>
          <text x={142} y={23} textAnchor="end" fill={INK} fontSize={12}>{a.label}</text>
          {rounds.map((round, col) => {
            const behavior = behaviorMap.get(`${a.id}:${round.index}`);
            const value = magnitude(behavior);
            const partial = behavior && Object.values(behavior.z).some(z => z == null);
            const cellWidth = 930 / Math.max(1, rounds.length);
            const details = { title: `${a.label} · round ${round.index}${round.crisis ? ' · crisis' : ' · baseline'}`, body: zDescription(behavior) };
            return <g key={round.index} transform={`translate(${155 + col * cellWidth},0)`} role="button" tabIndex={0} aria-label={`${details.title}. ${details.body}`} aria-pressed={agent === a.id}
              onClick={() => onAgent(a.id)} onKeyDown={event => { if (isActivate(event)) onAgent(a.id); }} style={{ cursor: 'pointer' }}
              onMouseEnter={() => setTooltip(details)} onMouseLeave={() => setTooltip(null)} onFocus={() => setTooltip(details)} onBlur={() => setTooltip(null)}>
              <title>{`${details.title}\n${details.body}`}</title>
              <rect x={1} y={1} width={Math.max(1, cellWidth - 2)} height={35} rx={2} fill={value == null ? `url(#${uid}-missing)` : heatColor(value)} />
              {texture && value != null && <rect x={1} y={1} width={Math.max(1, cellWidth - 2)} height={35} rx={2} fill={`url(#${uid}-texture)`} />}
              {agent === a.id && <rect x={2} y={2} width={Math.max(1, cellWidth - 4)} height={33} rx={2} fill="none" stroke={INK} strokeWidth={2} />}
              {value == null ? <text x={cellWidth / 2} y={14} textAnchor="middle" fill="#28323b" fontSize={7}>
                <tspan x={cellWidth / 2}>no</tspan><tspan x={cellWidth / 2} dy={10}>baseline</tspan>
              </text> : (texture || partial) && <text x={cellWidth / 2} y={23} textAnchor="middle" fill={value / maxMagnitude > 0.5 ? '#fff' : '#28323b'} fontSize={9}>
                {`${texture ? number(value, 1) : ''}${partial ? '*' : ''}`}
              </text>}
            </g>;
          })}
        </g>)}
        <text x={155} y={79 + data.agents.length * 40} fill={MUTED} fontSize={11}>∅ No baseline (or no available z); full signed z values remain in the tooltip and table.</text>
      </svg>
      <div className="lr-heatmap-inspection" aria-live="polite" style={{ minHeight: 44, overflowWrap: 'anywhere' }}>{tooltip && <><strong>{tooltip.title}</strong><p>{tooltip.body}</p></>}</div>
      <details className="lr-behavior-table"><summary>Full behavior values and signed z scores</summary>
        <div className="lr-table-scroll" style={{ overflowX: 'auto' }}><table><thead><tr><th scope="col">Agent</th><th scope="col">Round</th><th scope="col">Source metrics and all z values</th></tr></thead>
          <tbody>{data.agents.flatMap(a => rounds.map(round => <tr key={`${a.id}:${round.index}`}><th scope="row"><button type="button" onClick={() => onAgent(a.id)}>{a.label}</button></th><td>{round.index}</td><td>{zDescription(behaviorMap.get(`${a.id}:${round.index}`))}</td></tr>))}</tbody></table></div>
      </details>
    </section>

    <section className="lr-panel lr-fingerprints" aria-labelledby={`${uid}-fingerprints-heading`}>
      <h3 id={`${uid}-fingerprints-heading`}>Baseline / crisis communication fingerprints</h3>
      <p className="lr-muted">Prepared source profiles, not BERT embeddings or inferred knowledge. Channel shares are normalized separately within each period; compare per-round rates as period lengths differ. Select an agent heading to link views.</p>
      <div className="lr-fingerprint-grid">{data.agents.map(a => <div key={a.id} className={agent === a.id ? 'lr-fingerprint-selected' : undefined}>
        <FingerprintCard data={data} agent={a.id} onAgent={onAgent} />
      </div>)}</div>
    </section>
  </div>;
}
