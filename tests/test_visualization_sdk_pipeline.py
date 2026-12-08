import asyncio
import copy
import uuid

import pytest
sdk=pytest.importorskip('claude_agent_sdk')
from agentvast.visualization.sdk_pipeline import SdkPipeline
from agentvast.visualization.pipeline_state import PipelineState
from agentvast.visualization import review_panel as review, checkpoints as cp, studio
from agentvast.visualization.workflow import read
from test_visualization_studio import client
from test_visualization_checkpoints import payload
from test_visualization_workflow import design, ready
from test_visualization_review_panel import request


class FakeClient:
    def __init__(self, options, owner, calls, behavior=None):
        self.options=options;self.owner=owner;self.calls=calls;self.behavior=behavior
        self.session=options.resume or str(uuid.uuid4())
        self.prompts=[];calls.append(self)
    async def __aenter__(self):return self
    async def __aexit__(self,*args):pass
    async def query(self,prompt):self.prompts.append(prompt)
    async def receive_response(self):
        yield sdk.SystemMessage(subtype='init',data={'session_id':self.session})
        run=next(iter(self.owner.active));active=self.owner.active[run]
        if self.behavior: self.behavior(self.owner,run,active)
        else:
            stage=active['expected']
            if stage=='abstraction':
                content=payload('abstraction')
                if active['record']:content['fields'][0]['role']='UNIT TEST revised time meaning'
                args={'stage':stage,'content':content,'problem':payload('problem'),'summary':'UNIT TEST actual abstraction publication'}
            elif stage=='encoding':args={'stage':stage,'content':design(),'summary':'UNIT TEST encoding publication'}
            elif stage=='answer':args={'stage':stage,'content':{},'summary':'UNIT TEST answer without approval'}
            else:raise AssertionError(stage)
            self.owner.publish(run,args)
        yield sdk.ResultMessage(subtype='success',duration_ms=1,duration_api_ms=1,is_error=False,num_turns=1,session_id=self.session,result='UNIT TEST final response')


def runtime(store,behavior=None):
    calls=[];owner=None
    def factory(options):return FakeClient(options,owner,calls,behavior)
    owner=SdkPipeline(store,client_factory=factory)
    return owner,calls


async def settle(owner,run):
    await asyncio.wait_for(owner.queues[run].join(),timeout=5)


def test_same_sdk_client_and_session_handle_generate_edit_and_confirm(client):
    c,s,_=client;d=c.post('/api/visual-studio/demo').json();run=d['run_id']
    owner,calls=runtime(s)
    async def scenario():
        await owner.start(run);await settle(owner,run)
        sid=owner.db.session(run)['session_id'];assert sid
        assert owner.db.session(run)['phase']=='waiting_for_feedback'
        before=cp.status(s,run);assert before['next_checkpoint']=='problem'
        d=studio.detail(s,run);v=request(d)
        review.submit(s,run,v);await owner.submit(run,v['id']);await settle(owner,run)
        assert owner.db.session(run)['session_id']==sid
        assert read(review.locate(s.folder(run),v['id']))['status']=='processed'
        assert cp.status(s,run)['next_checkpoint']=='problem'
        d=studio.detail(s,run);accept=request(d,'accept');accept['confirmations']={k:d['state']['checkpoints'][k]['digest'] for k in ('problem','abstraction')}
        review.submit(s,run,accept);await owner.submit(run,accept['id']);await settle(owner,run)
        assert owner.db.session(run)['session_id']==sid
        assert cp.status(s,run)['checkpoints']['encoding']['status']=='presented'
        assert len(calls)==1 and len(calls[0].prompts)==3
        assert calls[0].options.resume is None and calls[0].options.fork_session is False
        assert all(j['receipt'] and j['status']=='succeeded' for j in owner.db.jobs(run))
        assert all('succeeded'==f['execution']['status'] for f in owner.augment(run,review.snapshot(s,run))['feedback'])
        await owner.close()
    asyncio.run(scenario())


def test_restart_resumes_saved_sdk_session_and_never_replays_old_jobs(client):
    c,s,_=client;run=c.post('/api/visual-studio/demo').json()['run_id']
    owner,calls=runtime(s)
    async def first():await owner.start(run);await settle(owner,run);await owner.close()
    asyncio.run(first());sid=owner.db.session(run)['session_id']
    restored,new_calls=runtime(s);restored.recover();assert not restored.actors
    d=studio.detail(s,run);v=request(d,'comment');review.submit(s,run,v)
    async def next_turn():
        await restored.submit(run,v['id']);await settle(restored,run)
        assert new_calls[0].options.resume==sid
        assert restored.db.session(run)['session_id']==sid
        await restored.close()
    asyncio.run(next_turn())


def test_invalid_publication_cannot_publish_initial_problem_or_skip_approval(client):
    c,s,_=client;d=c.post('/api/visual-studio/demo').json();run=d['run_id'];owner,_=runtime(s)
    job,_=owner.db.enqueue(run,'initial');owner._prepare(run,job)
    content=payload('abstraction');content['fields'][0]['name']='fabricated'
    before=cp.status(s,run)
    with pytest.raises(ValueError):owner.publish(run,dict(stage='abstraction',content=content,problem=payload('problem'),summary='bad'))
    assert cp.status(s,run)==before
    with pytest.raises(ValueError):owner.publish(run,dict(stage='encoding',content=design(),summary='skip'))
    assert not owner.db.job(job['id'])['receipt']


def test_publish_retry_is_idempotent_and_detects_concurrent_version_change(client):
    c,s,_=client;run=c.post('/api/visual-studio/demo').json()['run_id'];owner,_=runtime(s)
    job,_=owner.db.enqueue(run,'initial');owner._prepare(run,job)
    args=dict(stage='abstraction',content=payload('abstraction'),problem=payload('problem'),summary='published')
    receipt=owner.publish(run,args);state=cp.status(s,run)
    assert owner.publish(run,args)==receipt and cp.status(s,run)==state
    with pytest.raises(ValueError):owner.publish(run,dict(args,summary='different'))
    d=studio.detail(s,run);v=request(d);review.submit(s,run,v)
    j,_=owner.db.enqueue(run,'feedback',v['id']);owner._prepare(run,j)
    cp.present(s,run,'abstraction',payload('abstraction'),state['state_version'])
    with pytest.raises(ValueError,match='其他操作'):owner.publish(run,dict(stage='abstraction',content=payload('abstraction'),summary='stale'))


def test_completed_feedback_request_is_idempotent(client):
    c,s,_=client;d=c.post('/api/visual-studio/demo').json();run=d['run_id'];owner,calls=runtime(s)
    v=request(d,'comment');review.submit(s,run,v)
    async def scenario():
        await owner.submit(run,v['id']);await settle(owner,run)
        await owner.submit(run,v['id']);assert len(owner.db.jobs(run))==1
        assert len(calls[0].prompts)==1
        await owner.close()
    asyncio.run(scenario())


def test_failed_connect_fails_queue_once_without_spinning(client):
    c,s,_=client;run=c.post('/api/visual-studio/demo').json()['run_id'];calls=[]
    class Broken:
        async def __aenter__(self):calls.append(True);raise OSError('Synthetic startup failure')
        async def __aexit__(self,*args):pass
    owner=SdkPipeline(s,client_factory=lambda options:Broken())
    async def scenario():
        await owner.start(run);await settle(owner,run)
        assert calls==[True] and owner.db.jobs(run)[0]['status']=='failed'
        await owner.close()
    asyncio.run(scenario())


def test_create_is_idempotent_and_keeps_user_finding_as_unverified(client):
    _,s,_=client;owner,calls=runtime(s)
    value=dict(request_id=str(uuid.uuid4()),filename='events.csv',content='topic,seconds\nA,-2\nB,0\n',question='UNIT TEST compare',finding='UNIT TEST user claim')
    async def scenario():
        run=await owner.create(value);assert await owner.create(value)==run
        with pytest.raises(ValueError):await owner.create(dict(value,question='changed'))
        await settle(owner,run)
        assert read(s.folder(run)/'brief.json')['finding_status']=='hypothesis'
        assert len(calls)==1
        await owner.close()
    asyncio.run(scenario())


def test_journal_keeps_resumable_events_and_recovery_does_not_repeat_work(tmp_path):
    db=PipelineState(tmp_path)
    job,fresh=db.enqueue('run','initial');assert fresh
    db.update(job['id'],status='running',activity='read')
    before=db.events('run');assert len(before)==2
    assert db.events('run',before[-1]['seq'])==[]
    sid=str(uuid.uuid4());db.session('run',session_id=sid,phase='running')
    db.recover()
    assert db.job(job['id'])['status']=='interrupted'
    assert db.session('run')['session_id']==sid
    same,fresh=db.enqueue('run','initial');assert not fresh
    retry,fresh=db.enqueue('run','initial',retry=True);assert fresh and retry['attempt']==2


def test_http_pipeline_create_edit_and_confirm_reuse_one_session(client):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from agentvast.visualization.api import create_studio_router
    import time
    _,store,_=client;owner,calls=runtime(store)
    app=FastAPI();app.include_router(create_studio_router(store.project,branch_reviews=owner))
    def wait(c,run):
        deadline=time.monotonic()+3
        while time.monotonic()<deadline:
            d=c.get(f'/api/visual-studio/runs/{run}/review-panel').json()
            if d['pipeline']['jobs'] and all(j['status']=='succeeded' for j in d['pipeline']['jobs']):return d
            time.sleep(.01)
        raise AssertionError(d)
    with TestClient(app) as c:
        initial=c.post('/api/visual-studio/pipeline/runs',json=dict(request_id=str(uuid.uuid4()),filename='view.csv',content='topic,seconds\nA,-2\nB,0\n',question='UNIT TEST compare')).json()
        run=initial['run_id'];d=wait(c,run);sid=d['pipeline']['session']['session_id']
        assert d['execution_mode']=='sdk'
        v=request(d)
        assert c.post(f'/api/visual-studio/runs/{run}/review-panel/feedback',json=v).status_code==200
        d=wait(c,run)
        assert d['pipeline']['session']['session_id']==sid and d['feedback'][0]['status']=='processed'
        accept=request(d,'accept');accept['confirmations']={k:d['state']['checkpoints'][k]['digest'] for k in ('problem','abstraction')}
        assert c.post(f'/api/visual-studio/runs/{run}/review-panel/feedback',json=accept).status_code==200
        final=wait(c,run)
        assert final['state']['next_checkpoint']=='encoding' and final['manifest']['head']==0
        assert len(calls)==1 and len(calls[0].prompts)==3


def test_sse_stream_exposes_durable_event_ids_without_model_content(client,monkeypatch):
    from fastapi import FastAPI
    from agentvast.visualization.api import create_studio_router
    from agentvast.visualization import api as module
    c,store,_=client;run=c.post('/api/visual-studio/demo').json()['run_id'];owner,_=runtime(store)
    job,_=owner.db.enqueue(run,'initial')
    router=create_studio_router(store.project,branch_reviews=owner)
    endpoint=next(r.endpoint for r in router.routes if r.path.endswith('/events'))
    class Request:
        headers={}
        count=0
        async def is_disconnected(self):
            self.count+=1
            return self.count>1
    async def no_sleep(_):pass
    monkeypatch.setattr(module.asyncio,'sleep',no_sleep)
    async def scenario():
        response=await endpoint(run,Request())
        chunks=[chunk async for chunk in response.body_iterator]
        assert response.media_type=='text/event-stream'
        assert 'connected' in chunks[0]
        assert 'id: 1' in ''.join(chunks)
        assert job['id'] in ''.join(chunks)
    asyncio.run(scenario())


def test_structured_data_objects_keep_meaning_instead_of_being_forced_into_strings(client):
    c,store,_=client;d=c.post('/api/visual-studio/demo').json();owner,_=runtime(store)
    content=payload('abstraction');content['data_objects']=[{'name':'event table','type':'table','role':'preserve event evidence'}]
    content['transformations']=[{'operation':'align time','reason':'compare offsets'}]
    owner.validate_abstraction(content,read(store.folder(d['run_id'])/'profile.json'))
    job,_=owner.db.enqueue(d['run_id'],'initial');owner._prepare(d['run_id'],job)
    owner.publish(d['run_id'],dict(stage='abstraction',content=content,problem=payload('problem'),summary='Published structured objects'))
    latest=studio.detail(store,d['run_id'])['presentations']['abstraction']['content']
    assert latest['data_objects']==content['data_objects']


def test_pause_preserves_session_id_and_does_not_approve_or_repeat_job(client):
    c,store,_=client;run=c.post('/api/visual-studio/demo').json()['run_id'];started=asyncio.Event();sid=str(uuid.uuid4())
    class Slow:
        async def __aenter__(self):return self
        async def __aexit__(self,*args):pass
        async def query(self,prompt):pass
        async def receive_response(self):
            yield sdk.SystemMessage(subtype='init',data={'session_id':sid})
            started.set();await asyncio.Event().wait()
    owner=SdkPipeline(store,client_factory=lambda options:Slow())
    async def scenario():
        await owner.start(run);await asyncio.wait_for(started.wait(),2)
        await owner.stop(run)
        assert owner.db.session(run)['session_id']==sid
        assert owner.db.jobs(run)[0]['status']=='interrupted'
        assert cp.status(store,run)['next_checkpoint']=='problem'
        await owner.close()
    asyncio.run(scenario())


def test_cli_handoff_validates_service_project_and_is_idempotent_request(client,monkeypatch,capsys):
    import io,json,urllib.request
    from agentvast.visualization.cli import main
    c,store,_=client;run=c.post('/api/visual-studio/demo').json()['run_id'];requests=[]
    def open_url(request,timeout):
        if isinstance(request,str):return io.BytesIO(json.dumps({'project':str(store.project)}).encode())
        requests.append(request)
        return io.BytesIO(json.dumps({'run_id':run}).encode())
    monkeypatch.setattr(urllib.request,'urlopen',open_url)
    assert main(['pipeline.start','--project',str(store.project),'--run',run])==0
    assert requests[0].data==b'{}' and requests[0].method=='POST'
    assert json.loads(capsys.readouterr().out)['review_url'].endswith(run)


@pytest.mark.parametrize('with_review',[False,True])
def test_sdk_prototype_binds_actual_report_and_finish_requires_it(client, ready, with_review):
    import shutil
    from test_visualization_workflow import review as report_for
    c,s,_=client;run=c.post('/api/visual-studio/demo').json()['run_id']
    owner,_=runtime(s)
    async def prepare():
        await owner.start(run);await settle(owner,run)
        d=studio.detail(s,run);v=request(d,'accept');v['confirmations']={k:d['state']['checkpoints'][k]['digest'] for k in ('problem','abstraction')}
        review.submit(s,run,v);await owner.submit(run,v['id']);await settle(owner,run)
        await owner.close()
    asyncio.run(prepare())
    owner=SdkPipeline(s)
    d=studio.detail(s,run);v=request(d,'accept',stage='encoding');review.submit(s,run,v)
    job,_=owner.db.enqueue(run,'feedback',v['id']);owner._prepare(run,job)
    bundle=s.folder(run)/'working-sdk/bundle';shutil.copytree(ready[3],bundle)
    content=dict(bundle_path=str(bundle),summary='UNIT TEST fixture, not actual chart generation',evaluation='UNIT TEST evaluation fixture',changes=[])
    bad=dict(content,review={'verdict':'ready'})
    with pytest.raises(ValueError):owner.publish(run,dict(stage='prototype',content=bad,summary='bad'))
    assert s.state(run)[1]['head']==0
    # Synthetic test report exercises binding only; not evidence of live visual quality.
    if with_review:content['review']=report_for({'artifact_digest':'ignored input digest'})
    owner.publish(run,dict(stage='prototype',content=content,summary='UNIT TEST published fixture'))
    if with_review:
        _,record,report=s.reviewed(run,1)
        assert report['artifact_digest']==record['artifact_digest']
    d=studio.detail(s,run);v=request(d,'accept',stage='prototype');review.submit(s,run,v)
    job,_=owner.db.enqueue(run,'feedback',v['id']);owner._prepare(run,job)
    if with_review:
        owner.publish(run,dict(stage='finish',content={},summary='UNIT TEST finished fixture'))
        assert s.state(run)[1]['status']=='complete'
    else:
        with pytest.raises(ValueError,match='has not been reviewed'):
            owner.publish(run,dict(stage='finish',content={},summary='UNIT TEST must not finish'))
        assert s.state(run)[1]['status']!='complete'


def test_timeout_stops_once_preserves_session_and_shows_actionable_reason(client):
    c,s,_=client;run=c.post('/api/visual-studio/demo').json()['run_id']
    owner=None
    class Slow(FakeClient):
        async def receive_response(self):
            yield sdk.SystemMessage(subtype='init',data={'session_id':self.session})
            await asyncio.Event().wait()
    calls=[]
    owner=SdkPipeline(s,client_factory=lambda options:Slow(options,owner,calls),timeout=.02)
    async def scenario():
        await owner.start(run);await settle(owner,run)
        job=owner.db.jobs(run)[0]
        assert job['status']=='failed' and '超时' in job['reason']
        assert owner.db.session(run)['session_id']==calls[0].session
        assert len(calls)==1 and cp.status(s,run)['next_checkpoint']=='problem'
        await owner.close()
    asyncio.run(scenario())
