import uuid
import subprocess
import sys
import json
import pytest
from agentvast.visualization import review_panel as panel, checkpoints as cp
from agentvast.visualization.workflow import read
from test_visualization_studio import client, answer


def request(doc, kind='revise', stage='abstraction', **extra):
    return dict(id=str(uuid.uuid4()),kind=kind,content='UNIT TEST: compare agents instead of episodes',checkpoint=stage,
                presentation_digest=doc['state']['checkpoints'][stage]['digest'],confirmations={},**extra)


def submit(c,d,value):
    return c.post(f"/api/visual-studio/runs/{d['run_id']}/review-panel/feedback",json=value)


def test_panel_feedback_is_pull_only_and_idempotent(client):
    c,s,_=client;d=c.post('/api/visual-studio/demo').json();v=request(d)
    assert submit(c,d,v).status_code==200
    assert submit(c,d,v).status_code==200
    status=c.get(f"/api/visual-studio/runs/{d['run_id']}/review-panel").json()
    assert len(status['feedback'])==1 and status['feedback'][0]['status']=='pending'
    assert status['state']==d['state'] and status['review_agent'] is None
    assert status['feedback'][0]['context']['current_user_message']==v['content']
    assert len(status['presentation_history'])==2
    v['content']='Other text'
    assert submit(c,d,v).status_code==409
    assert not (s.folder(d['run_id'])/'conversation/messages').exists()


def test_receive_and_resolve_question_does_not_approve(client):
    c,s,_=client;d=c.post('/api/visual-studio/demo').json();v=request(d,'comment');submit(c,d,v)
    result=panel.inbox(s,d['run_id'])
    assert not result['idle'] and result['feedback'][0]['id']==v['id']
    assert panel.receive(s,d['run_id'],v['id'])['status']=='received'
    response={'summary':'UNIT TEST: field explanation, not approval'}
    assert panel.resolve(s,d['run_id'],v['id'],response)['status']=='processed'
    assert panel.resolve(s,d['run_id'],v['id'],response)['status']=='processed'
    with pytest.raises(ValueError): panel.resolve(s,d['run_id'],v['id'],{'summary':'Different answer'})
    assert cp.status(s,d['run_id'])==d['state']
    assert panel.inbox(s,d['run_id'])['idle']


def test_revision_requires_actual_new_presentation_and_keeps_original(client):
    c,s,_=client;d=c.post('/api/visual-studio/demo').json();v=request(d);submit(c,d,v)
    panel.receive(s,d['run_id'],v['id'])
    with pytest.raises(ValueError,match='新版本'): panel.resolve(s,d['run_id'],v['id'],{'summary':'Unmade change'})
    content=d['presentations']['abstraction']['content'];content['tasks'][0]['target']='Changed target for unit test'
    cp.present(s,d['run_id'],'abstraction',content,d['state']['state_version'])
    record=panel.resolve(s,d['run_id'],v['id'],{'summary':'Published changed target'})
    assert record['status']=='processed'
    snap=panel.snapshot(s,d['run_id']);assert len(snap['presentation_history'])==3
    original=next(p for p in snap['presentation_history'] if p['digest']==v['presentation_digest'])
    assert original['content']['tasks'][0]['target']!='Changed target for unit test'
    assert record['target']['content']==original['content']


def test_stale_feedback_is_never_silently_applied(client):
    c,s,_=client;d=c.post('/api/visual-studio/demo').json();v=request(d);submit(c,d,v)
    cp.present(s,d['run_id'],'problem',d['presentations']['problem']['content'],d['state']['state_version'])
    assert panel.receive(s,d['run_id'],v['id'])['status']=='needs_rebase'
    assert submit(c,d,request(d)).status_code==409
    with pytest.raises(ValueError): panel.resolve(s,d['run_id'],v['id'],{'summary':'Cannot apply old feedback'})
    assert panel.inbox(s,d['run_id'])['idle']


def test_explicit_combined_acceptance_is_agent_applied_in_order(client):
    c,s,_=client;d=c.post('/api/visual-studio/demo').json();v=request(d,'accept')
    v['confirmations']={k:d['state']['checkpoints'][k]['digest'] for k in ('problem','abstraction')}
    assert submit(c,d,v).status_code==200
    assert cp.status(s,d['run_id'])['next_checkpoint']=='problem'
    with pytest.raises(ValueError): panel.resolve(s,d['run_id'],v['id'],{'summary':'Not read'})
    panel.receive(s,d['run_id'],v['id']);panel.resolve(s,d['run_id'],v['id'],{'summary':'Confirmed exact displayed versions'})
    assert cp.status(s,d['run_id'])['next_checkpoint']=='encoding'
    assert [e['reply']['source'] for e in panel.snapshot(s,d['run_id'])['history'] if e['action']=='reply']==['review_panel','review_panel']


def test_revision_blocks_progress_and_concurrent_acceptance(client):
    c,s,_=client;d=c.post('/api/visual-studio/demo').json()
    accept=request(d,'accept');accept['confirmations']={k:d['state']['checkpoints'][k]['digest'] for k in ('problem','abstraction')}
    submit(c,d,accept);panel.receive(s,d['run_id'],accept['id'])
    revision=request(d);submit(c,d,revision)
    with pytest.raises(ValueError,match='修改意见'): panel.resolve(s,d['run_id'],accept['id'],{'summary':'Wrongly advance'})
    assert submit(c,d,request(d,'accept')).status_code==409
    # Even the legacy path cannot render/design the old accepted version after revision arrives.
    d=answer(c,d,'problem').json()
    d=answer(c,d,'abstraction').json()
    folder,manifest=s.state(d['run_id'])
    with pytest.raises(ValueError,match='unresolved revision'): cp.approved(folder,manifest,('problem','abstraction'))


def test_cli_reads_and_resolves_same_inbox_without_terminal_dispatch(client):
    c,s,tmp=client;d=c.post('/api/visual-studio/demo').json();v=request(d,'comment');submit(c,d,v)
    cmd=[sys.executable,'-m','agentvast.visualization.cli']
    args=['--project',str(s.project),'--run',d['run_id']]
    r=subprocess.run(cmd+['review.wait','--timeout','0']+args,capture_output=True,text=True,check=True)
    assert json.loads(r.stdout)['feedback'][0]['id']==v['id']
    r=subprocess.run(cmd+['review.receive','--feedback-id',v['id']]+args,capture_output=True,text=True,check=True)
    assert json.loads(r.stdout)['status']=='received'
    result=tmp/'result.json';result.write_text(json.dumps({'summary':'UNIT TEST explanation'}))
    r=subprocess.run(cmd+['review.resolve','--feedback-id',v['id'],'--file',str(result)]+args,capture_output=True,text=True,check=True)
    assert json.loads(r.stdout)['status']=='processed'
    assert cp.status(s,d['run_id'])['next_checkpoint']=='problem'


def test_received_acceptance_cannot_confirm_a_later_version(client):
    c,s,_=client;d=c.post('/api/visual-studio/demo').json();v=request(d,'accept')
    v['confirmations']={k:d['state']['checkpoints'][k]['digest'] for k in ('problem','abstraction')}
    submit(c,d,v);panel.receive(s,d['run_id'],v['id'])
    cp.present(s,d['run_id'],'abstraction',d['presentations']['abstraction']['content'],d['state']['state_version'])
    result=panel.resolve(s,d['run_id'],v['id'],{'summary':'Do not apply old confirmation'})
    assert result['status']=='needs_rebase'
    assert cp.status(s,d['run_id'])['next_checkpoint']=='problem'
    assert all(e['action']!='reply' for e in panel.snapshot(s,d['run_id'])['history'])


def test_wait_status_only_claims_listening_while_wait_is_active(client, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event
    from datetime import datetime, timezone
    c,s,_=client;d=c.post('/api/visual-studio/demo').json()
    assert panel.inbox(s,d['run_id'])['idle']
    assert panel.snapshot(s,d['run_id'])['review_agent']['phase']=='idle'
    sleeping=Event();resume=Event()
    def wait(_):
        sleeping.set()
        assert resume.wait(3)
    monkeypatch.setattr(panel.time,'sleep',wait)
    with ThreadPoolExecutor(max_workers=1) as executor:
        task=executor.submit(panel.inbox,s,d['run_id'],5)
        try:
            assert sleeping.wait(2)
            state=panel.snapshot(s,d['run_id'])['review_agent']
            assert state['phase']=='waiting'
            assert datetime.fromisoformat(state['waiting_until'])>datetime.now(timezone.utc)
            value=request(d,'comment')
            panel.submit(s,d['run_id'],value)
        finally:
            resume.set()
        assert task.result(timeout=3)['feedback'][0]['id']==value['id']
    assert panel.snapshot(s,d['run_id'])['review_agent']['phase']=='idle'
