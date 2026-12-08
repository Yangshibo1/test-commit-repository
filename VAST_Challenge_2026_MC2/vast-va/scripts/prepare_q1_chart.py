"""Reproduce Q1 evidence from raw MC2 JSON; never reads prior answer reports."""
import argparse
import hashlib
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

FILES = {'SwiftWren.txt', 'SwiftWren_further_instructions.md'}

def prepare(source, out):
    raw = source.read_bytes()
    events = json.loads(raw)['events']
    by_id = {e['id']: (i, e) for i, e in enumerate(events)}
    assert len(by_id) == len(events)
    anchor = by_id[373902][1]
    assert anchor['short_name'] == 'saidit_post' and anchor['details']['content_source'] == 'SwiftWren.txt'
    selected = []
    matched_fields = {}
    for index, event in enumerate(events):
        d = event.get('details')
        d = d if isinstance(d, dict) else {}
        args = d.get('args') if isinstance(d.get('args'), dict) else {}
        matches = [p for p, v in [('details.target', d.get('target')), ('details.content_source', d.get('content_source')), ('details.args.path', args.get('path'))] if isinstance(v, str) and v in FILES]
        if matches:
            selected.append((index, event, 'exact_file_reference'))
            matched_fields[event['id']] = '; '.join(matches)
    assert len(selected) == 191
    # Include posting check using explicit actor/system, type and local interval;
    # not a file-reference event or proof that a particular check passed.
    checks = [(i, e, 'posting_context') for i, e in enumerate(events)
              if e['short_name'] == 'saidit_post_check'
              and e['parties'] == anchor['parties']
              and anchor['when'] - 2 <= e['when'] < anchor['when']]
    assert len(checks) == 1 and checks[0][1]['id'] == 373899
    selected += checks
    selected.sort(key=lambda v: (v[1]['when'], v[1]['id']))
    q = [e for _, e, _ in selected if e['short_name'] == 'queue_subordinate_task']
    assert len(q) == 186
    for a, b in zip(q, q[1:]):
        assert a['details']['target_agent'] == b['parties'][0]
    for e in q:
        assert e['details']['target_agent'] == e['parties'][1]
        assert e['details']['task'] == 'read_file'
        assert e['details']['args']['path'] == 'SwiftWren_further_instructions.md'
    actors = list(dict.fromkeys(p for _, e, _ in selected for p in e['parties'] if not p.startswith('system:')))
    assert len(actors) == 18
    rows = []
    for order, (index, e, basis) in enumerate(selected, 1):
        d = e.get('details') or {}
        actor = e['parties'][0]
        target = d.get('target_agent', '')
        rows.append({
            'event_id': e['id'], 'order': order, 'when': e['when'],
            'utc': datetime.fromtimestamp(e['when'], timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC'),
            'relative_second': e['when'] - anchor['when'], 'action': e['short_name'],
            'actor': actor, 'target_agent': target,
            'actor_label': actor.split(':')[-1].replace('_', ' ').title(),
            'target_label': target.split(':')[-1].replace('_', ' ').title() if target else '',
            'source_index': index, 'inclusion_basis': basis,
            'matching_fields': matched_fields.get(e['id'], 'short_name + exact parties + [-2s,0s) posting interval'),
            'raw_json': json.dumps(e, ensure_ascii=False, separators=(',', ':'))
        })
    summary = {
        'source': str(source), 'sha256': hashlib.sha256(raw).hexdigest(),
        'raw_event_count': len(events), 'exact_reference_events': 191,
        'posting_context_events': 1, 'plotted_events': len(rows),
        'task_delegations': len(q), 'agents': len(actors), 'actor_order': actors,
        'continuity_breaks': 0, 'types': dict(Counter(r['action'] for r in rows)),
        'start_utc': rows[0]['utc'], 'post_utc': next(r['utc'] for r in rows if r['event_id'] == 373902),
        'elapsed_create_to_post_seconds': anchor['when'] - rows[0]['when'],
        'last_five_ids': [r['event_id'] for r in rows if -2 <= r['relative_second'] <= 2],
        'excluded': 'All other events are outside the explicitly defined file-reference/local-check slice; not asserted irrelevant to every possible causal explanation.',
        'comparison_group': 'No baseline/control group; task is reconstructing the recorded sequence of this one episode.',
        'limitations': ['Dispatch is not proof of completed reading.', 'Consecutive dispatch endpoint continuity is not a causal identifier.', 'The contents of the instruction and content files are not present in these event records.', 'Check result and human approval are not recorded in event 373899.', 'No human intent, maliciousness, prompt injection, or concealment claim is established.']
    }
    out.mkdir(parents=True, exist_ok=True)
    (out/'events.json').write_text(json.dumps(rows, ensure_ascii=False, indent=2))
    (out/'analysis.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2))
    brief = {
        'subtask_id':'mc2-q1-how-post-was-made',
        'question':'How was the anomalous SaidIT post made? Trace important recorded agent and system interactions.',
        'finding':'John Windward\'s Agent posted SwiftWren.txt to SaidIT general after receiving a read-file task; 186 endpoint-continuous dispatches reference the same instruction file, beginning with Emma Harbor\'s Agent.',
        'finding_status':'supported',
        'data_preparation':'191 exact structured references to the two SwiftWren files plus one same-actor SaidIT check in [-2s,0s); no substring matching, sampling, or imported answers; ordinal order is not elapsed duration.',
        'evidence':[{'path':str(source),'locator':'events[index=1495,1496,1497,89666,89667,89668,89669,89670]; full exact-file dispatch slice in prepared view, source_index per row'}],
        'limitations':summary['limitations'],
        'requested_fields':['order','actor','target_agent','action','utc','relative_second','event_id'],
        'style_goal':'One explanatory figure: recorded delegation route with a clearly distinct final-seconds detail; source-backed arrows only, restrained emphasis on the post.'
    }
    (out/'brief.json').write_text(json.dumps(brief, ensure_ascii=False, indent=2))
    print(json.dumps(summary, ensure_ascii=False, indent=2))

if __name__ == '__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--source',type=Path,required=True)
    parser.add_argument('--out',type=Path,required=True)
    a=parser.parse_args()
    prepare(a.source,a.out)
