import uuid
from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest

from agentvast.visualization import conversation as chat, checkpoints as cp
from agentvast.visualization.api import create_studio_router
from test_visualization_studio import client


def request(doc, stage='abstraction', **changes):
    value=dict(message_id=str(uuid.uuid4()),content='UNIT TEST: 可以，但先解释这个字段，不要进入下一步。',checkpoint=stage,
               presentation_digest=doc['state']['checkpoints'][stage]['digest'],intent='discuss',deliver=False)
    value.update(changes)
    return value


def test_question_keeps_user_words_and_does_not_approve(client):
    c,store,_=client
    d=c.post('/api/visual-studio/demo').json()
    v=request(d)
    result=c.post(f"/api/visual-studio/runs/{d['run_id']}/messages",json=v)
    assert result.status_code==200,result.text
    assert result.json()['state']['next_checkpoint']=='problem'
    context=c.get(f"/api/visual-studio/runs/{d['run_id']}/messages/{v['message_id']}/context").json()
    assert context['current_user_message']==v['content']
    assert context['discussion']['checkpoint']=='abstraction'
    assert context['discussion']['version']==2
    assert context['confirmed_decisions']==[]
    assert 'rows' not in context['data']
    assert context['data']['digest']==store.state(d['run_id'])[1]['snapshots']['data.json']


def test_same_request_is_idempotent_and_cannot_be_reused_for_other_text(client):
    c,_,_=client
    d=c.post('/api/visual-studio/demo').json()
    v=request(d); url=f"/api/visual-studio/runs/{d['run_id']}/messages"
    assert c.post(url,json=v).status_code==200
    assert c.post(url,json=v).status_code==200
    thread=c.get(f"/api/visual-studio/runs/{d['run_id']}/conversation").json()['thread']
    assert len([m for m in thread if m['role']=='user'])==1
    v['content']='Different request'
    assert c.post(url,json=v).status_code==409


def test_stale_target_is_rejected_before_context_or_message_is_saved(client):
    c,store,_=client
    d=c.post('/api/visual-studio/demo').json()
    v=request(d)
    p=d['presentations']['problem']['content'];p['question']='Changed problem'
    cp.present(store,d['run_id'],'problem',p,d['state']['state_version'])
    response=c.post(f"/api/visual-studio/runs/{d['run_id']}/messages",json=v)
    assert response.status_code==409
    assert not chat.messages(store.folder(d['run_id']))


def test_combined_explicit_confirmation_advances_demo_and_snapshot_stays_immutable(client):
    c,store,_=client
    d=c.post('/api/visual-studio/demo').json()
    v=request(d,content='UNIT TEST: 问题和抽象都可以，继续。',intent='confirm',confirmations={k:d['state']['checkpoints'][k]['digest'] for k in ('problem','abstraction')})
    response=c.post(f"/api/visual-studio/runs/{d['run_id']}/messages",json=v)
    assert response.status_code==200,response.text
    updated=response.json()
    assert updated['state']['next_checkpoint']=='encoding'
    assert updated['state']['checkpoints']['abstraction']['status']=='accepted'
    assert updated['manifest']['head']==0
    snapshot=chat.context_for(store,d['run_id'],v['message_id'])
    assert snapshot['confirmed_decisions']==[]  # context at the time of the user's action
    current=chat.pack(store,d['run_id'])
    assert len(current['confirmed_decisions'])==2
    p=d['presentations']['problem']['content'];p['question']='New problem'
    cp.present(store,d['run_id'],'problem',p,cp.status(store,d['run_id'])['state_version'])
    assert chat.pack(store,d['run_id'])['confirmed_decisions']==[]
    assert chat.context_for(store,d['run_id'],v['message_id'])==snapshot


def test_reply_tool_is_correlated_and_not_a_new_user_decision(client):
    c,store,_=client
    d=c.post('/api/visual-studio/demo').json();v=request(d)
    c.post(f"/api/visual-studio/runs/{d['run_id']}/messages",json=v)
    first=chat.reply(store,d['run_id'],v['message_id'],'UNIT TEST agent response')
    second=chat.reply(store,d['run_id'],v['message_id'],'UNIT TEST agent response')
    assert first['id']==second['id'] and first['source']=='agent_reply_tool'
    assert cp.status(store,d['run_id'])['next_checkpoint']=='problem'
    with pytest.raises(ValueError):
        chat.reply(store,d['run_id'],v['message_id'],'Overwrite')
    with pytest.raises(ValueError):
        chat.reply(store,d['run_id'],str(uuid.uuid4()),'Wrong message')


def test_dispatch_is_once_and_uncertain_delivery_is_not_retried(client):
    c,store,_=client
    d=c.post('/api/visual-studio/demo').json()
    calls=[]
    async def send(project,prompt):
        calls.append((project,prompt))
        raise OSError('Synthetic delivery uncertainty')
    app=FastAPI();app.include_router(create_studio_router(store.project,deliver_message=send))
    other=TestClient(app)
    v=request(d,deliver=True)
    url=f"/api/visual-studio/runs/{d['run_id']}/messages"
    assert other.post(url,json=v).status_code==200
    assert other.post(url,json=v).status_code==200
    assert len(calls)==1 and v['message_id'] in calls[0][1]
    assert chat.messages(store.folder(d['run_id']))[0]['delivery']['status']=='uncertain'


def test_missing_upstream_confirmation_and_invalid_candidate_are_rejected(client):
    c,_,_=client
    d=c.post('/api/visual-studio/demo').json()
    url=f"/api/visual-studio/runs/{d['run_id']}/messages"
    assert c.post(url,json=request(d,intent='confirm')).status_code==409
    assert c.post(url,json=request(d,candidate_id='nonexistent')).status_code==409


def test_exact_requirements_survive_recent_dialog_window_and_supersede_without_deletion(client):
    c,store,_=client
    d=c.post('/api/visual-studio/demo').json();url=f"/api/visual-studio/runs/{d['run_id']}/messages"
    first=request(d,content='UNIT TEST: 保留共同时间尺度，颜色使用蓝色。')
    c.post(url,json=first)
    note=chat.remember(store,d['run_id'],dict(message_id=first['message_id'],quote='保留共同时间尺度',interpretation='Keep a common scale'))
    for i in range(7):
        c.post(url,json=request(d,content=f'UNIT TEST follow-up {i}'))
    context=chat.pack(store,d['run_id'])
    assert first['message_id'] not in [m['id'] for m in context['recent_dialog']]
    assert context['user_requirements'][0]['quote']=='保留共同时间尺度'
    new=request(d,content='UNIT TEST: 将共同尺度改为分面各自尺度，明确说明差别。')
    c.post(url,json=new)
    replacement=chat.remember(store,d['run_id'],dict(message_id=new['message_id'],quote='分面各自尺度',supersedes=[note['id']]))
    assert chat.pack(store,d['run_id'])['user_requirements'][0]['id']==replacement['id']
    from agentvast.visualization.workflow import read
    ledger=read(store.folder(d['run_id'])/'conversation/requirements.json')
    assert len(ledger)==2 and ledger[0]['status']=='superseded'
    with pytest.raises(ValueError,match='quote'):
        chat.remember(store,d['run_id'],dict(message_id=first['message_id'],quote='Invented user rule'))


def test_send_saved_message_cannot_replay_success_or_use_old_design(client):
    c,store,_=client
    d=c.post('/api/visual-studio/demo').json();v=request(d)
    url=f"/api/visual-studio/runs/{d['run_id']}/messages"
    c.post(url,json=v)
    calls=[]
    async def send(project,prompt):
        calls.append(prompt)
        return {'status':'sent','reason':'Synthetic test delivery only'}
    app=FastAPI();app.include_router(create_studio_router(store.project,deliver_message=send));other=TestClient(app)
    endpoint=url+f"/{v['message_id']}/send"
    assert other.post(endpoint).status_code==200
    assert other.post(endpoint).status_code==409 and len(calls)==1
    second=request(d);c.post(url,json=second)
    p=d['presentations']['problem']['content'];p['question']='Changed question'
    cp.present(store,d['run_id'],'problem',p,d['state']['state_version'])
    assert other.post(url+f"/{second['message_id']}/send").status_code==409
    assert len(calls)==1
