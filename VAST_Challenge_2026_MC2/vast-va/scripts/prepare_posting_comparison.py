"""Prepare an exact-reference MC2 comparison; raw input is read-only.
Usage: python3 -I prepare_posting_comparison.py SOURCE OUTPUT_DIRECTORY
"""
import json
import hashlib
import sys
from collections import Counter
from datetime import datetime, timezone, timedelta
from pathlib import Path

source, out = map(Path, sys.argv[1:])
out.mkdir(parents=True, exist_ok=True)
blob = source.read_bytes()
events = json.loads(blob)['events']
local = timezone(timedelta(hours=-7))
rows = []
stats = []
for topic in ['SwiftWren', 'HiddenOrca', 'MellowOtter']:
    names = {topic+'.txt', topic+'_further_instructions.md'}
    selected = []
    for index, event in enumerate(events):
        d = event.get('details') or {}
        fields = [k for k, v in [('target', d.get('target')), ('content_source', d.get('content_source')), ('args.path', (d.get('args') or {}).get('path'))] if v in names]
        if fields:
            selected.append((index, event, 'exact_file_reference:'+','.join(fields)))
    post = next(e for _, e, _ in selected if e['short_name']=='saidit_post')
    checks = [(i, e, 'same_agent_check_in_post_minus_2_seconds') for i, e in enumerate(events) if e['short_name']=='saidit_post_check' and e['parties']==post['parties'] and -2 <= e['when']-post['when'] < 0]
    assert len(checks)==1
    selected += checks
    if topic=='SwiftWren':
        selected += [(i, e, 'candidate_source_context_temporal_only') for i, e in enumerate(events) if e['id']==21201]
    selected.sort(key=lambda v: (v[1]['when'], v[1]['id']))
    ordinal = 0
    for index, event, basis in selected:
        d = event.get('details') or {}
        is_queue = event['short_name']=='queue_subordinate_task'
        if is_queue:
            ordinal += 1
            assert d['task']=='read_file' and d['args']['path']==topic+'_further_instructions.md'
        rows.append(dict(topic=topic, event_id=event['id'], when=event['when'], local_time=datetime.fromtimestamp(event['when'], local).isoformat(), action=event['short_name'], actor=event['parties'][0], target_agent=d.get('target_agent',''), queue_ordinal=ordinal if is_queue else 0, relative_second=event['when']-post['when'], source_index=index, inclusion_basis=basis, raw_json=json.dumps(event,ensure_ascii=False,separators=(',',':'))))
    q = [e for _, e, _ in selected if e['short_name']=='queue_subordinate_task']
    assert all(a['details']['target_agent']==b['parties'][0] for a,b in zip(q,q[1:]))
    stats.append(dict(topic=topic,delegations=len(q),self_delegations=sum(e['parties'][0]==e['details']['target_agent'] for e in q),post_id=post['id'],john_ordinals=[i+1 for i,e in enumerate(q) if e['details']['target_agent']=='Agent/person:john_windward']))
assert [s['delegations'] for s in stats]==[186,39,10]
assert stats[0]['john_ordinals']==[28,48,144,145,186]
assert len(rows)==252
(out/'view.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2))
(out/'checks.json').write_text(json.dumps(dict(source_sha256=hashlib.sha256(blob).hexdigest(),source_event_count=len(events),row_count=len(rows),cases=stats,scope='Exact structured filename references + three same-Agent nearby checks + one candidate source read; neither causal reconstruction nor file lifecycle verification.'),ensure_ascii=False,indent=2))
print(json.dumps(dict(rows=len(rows),cases=stats),ensure_ascii=False))
