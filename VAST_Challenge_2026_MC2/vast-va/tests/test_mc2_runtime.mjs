import test from 'node:test';
import assert from 'node:assert/strict';
import {eventPage, hitEvents, layoutEvents, parseUtc, timeX, utcInput} from '../frontend/src/mc2/core.mjs';
const event = (id, when) => ({id, when, short_name:'sent', parties:[], match_reasons:[]});

test('UTC conversion is independent of local timezone and rejects malformed/calendar dates', () => {
  const t = 2410168875;
  assert.equal(utcInput(t), '2046-05-17T11:21:15');
  assert.equal(parseUtc(utcInput(t)), t);
  assert.equal(parseUtc('2046-05-17T11:21'), t - 15);
  for (const value of ['', '2046-02-30T00:00', '2046-05-17T11:21Z', 'garbage']) assert.ok(Number.isNaN(parseUtc(value)));
});

test('timeline uses applied domain, including endpoints and zero-width time windows', () => {
  assert.equal(timeX(100,100,200,800),24);
  assert.equal(timeX(200,100,200,800),776);
  assert.equal(timeX(150,100,200,800),400);
  assert.equal(timeX(100,100,100,800),400);
});

test('layout retains every ID even for dense identical timestamps; hit testing returns all overlaps', () => {
  const rows = Array.from({length:1000}, (_,id) => event(id,150));
  const layout = layoutEvents(rows,100,200,800);
  assert.equal(layout.points.length,1000);
  assert.equal(new Set(layout.points.map(p=>p.event.id)).size,1000);
  const first = layout.points[0];
  const hits = hitEvents(layout,first.x,first.y);
  assert.ok(hits.length > 1);
  assert.ok(hits.some(e=>e.id===0));
  assert.deepEqual(hits.map(e=>e.id),hits.map(e=>e.id).sort((a,b)=>a-b));
  const reached = new Set(layout.points.flatMap(p=>hitEvents(layout,p.x,p.y).map(e=>e.id)));
  assert.equal(reached.size,1000);
  assert.deepEqual(hitEvents(layout,0,0),[]);
});

test('event selection navigates to the table page holding the exact ID', () => {
  const events = Array.from({length:250}, (_,id)=>event(id,100+id));
  assert.equal(eventPage(events,0),0);
  assert.equal(eventPage(events,100),1);
  assert.equal(eventPage(events,249),2);
  assert.equal(eventPage(events,-1),0);
});
