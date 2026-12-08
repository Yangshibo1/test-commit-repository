export const PAGE_SIZE = 100;
export const LANES = 6;
export const LEFT = 24;
export const RIGHT = 24;
export const TOP = 64;
export const LANE_HEIGHT = 26;

export function utcInput(seconds) {
  return new Date(seconds * 1000).toISOString().slice(0, 19);
}

export function parseUtc(value) {
  if (!/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(?::\d{2})?$/.test(value)) return NaN;
  const seconds = Date.parse(value + 'Z') / 1000;
  const expected = value.length === 16 ? value + ':00' : value;
  return Number.isFinite(seconds) && utcInput(seconds) === expected ? seconds : NaN;
}

export function timeX(when, start, end, width) {
  const span = Math.max(1, width - LEFT - RIGHT);
  return LEFT + (start === end ? 0.5 : (when - start) / (end - start)) * span;
}

// Fixed lanes only avoid collisions: height is never a quantitative encoding.
export function layoutEvents(events, start, end, width) {
  const last = Array(LANES).fill(-Infinity);
  const points = [];
  const cells = new Map();
  for (const event of events) {
    const x = timeX(event.when, start, end, width);
    let lane = last.findIndex(previous => x - previous >= 24);
    if (lane < 0) lane = last.indexOf(Math.min(...last));
    last[lane] = x;
    const point = {event, x, y: TOP + lane * LANE_HEIGHT};
    points.push(point);
    const key = `${Math.floor(x / 24)},${Math.floor(point.y / 24)}`;
    if (!cells.has(key)) cells.set(key, []);
    cells.get(key).push(point);
  }
  return {points, cells};
}

export function hitEvents(layout, x, y) {
  const hits = [];
  const col = Math.floor(x / 24), row = Math.floor(y / 24);
  for (let dx = -1; dx <= 1; dx++) for (let dy = -1; dy <= 1; dy++) {
    for (const p of layout.cells.get(`${col + dx},${row + dy}`) || []) {
      if (Math.hypot(p.x - x, p.y - y) <= 16) hits.push(p.event);
    }
  }
  return hits.sort((a, b) => a.when - b.when || a.id - b.id);
}

export function eventPage(events, id) {
  const index = events.findIndex(event => event.id === id);
  return index < 0 ? 0 : Math.floor(index / PAGE_SIZE);
}
