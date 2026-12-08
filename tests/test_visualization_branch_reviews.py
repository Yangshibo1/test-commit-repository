import asyncio
import sys
import uuid
from pathlib import Path

from agentvast.visualization import review_panel as review, checkpoints as cp
from agentvast.visualization.branch_reviews import BranchReviews, arguments
from agentvast.visualization.workflow import read
from test_visualization_studio import client
from test_visualization_review_panel import request


async def drain(manager):
    await asyncio.gather(*list(manager.tasks.values()))


def setup(client, runner):
    c,store,_=client
    d=c.post('/api/visual-studio/demo').json()
    parent=dict(state='running',project_root=str(store.project),claude_session_id=str(uuid.uuid4()),claude_command=sys.executable,input_pending=True)
    async def status():
        await asyncio.sleep(0)
        return {'session':parent}
    manager=BranchReviews(store,status,runner=runner)
    value=request(d)
    review.submit(store,d['run_id'],value)
    return c,store,d,parent,manager,value


def test_native_fork_arguments_do_not_reuse_parent_or_change_auth():
    parent,branch=str(uuid.uuid4()),str(uuid.uuid4())
    args=arguments('/trusted/claude',parent,branch)
    assert args[args.index('--resume')+1]==parent
    assert '--fork-session' in args
    assert args[args.index('--session-id')+1]==branch
    assert '--dangerously-skip-permissions' not in args and '--model' not in args
    assert args[args.index('--permission-mode')+1]=='acceptEdits'


def test_submit_forks_once_and_requires_real_publication_and_reply(client):
    calls=[]
    async def runner(run,fid,job,prompt):
        calls.append(job.copy())
        assert 'branch_once' in prompt and fid in prompt and '不等待下一次意见' in prompt
        state=cp.status(store,run)
        content=cp.document(store.folder(run),state['checkpoints']['abstraction'])['content']
        content['limitations'].append('UNIT TEST actual new presentation')
        cp.present(store,run,'abstraction',content,state['state_version'])
        review.resolve(store,run,fid,{'summary':'UNIT TEST published updated limitation'})
        return {'returncode':0,'result':'done'}
    _,store,d,parent,manager,v=setup(client,runner)
    async def scenario():
        await asyncio.gather(manager.submit(d['run_id'],v['id']),manager.submit(d['run_id'],v['id']))
        await drain(manager)
        await manager.submit(d['run_id'],v['id'])
    asyncio.run(scenario())
    result=read(review.locate(store.folder(d['run_id']),v['id']))
    assert len(calls)==1 and result['status']=='processed'
    assert result['execution']['status']=='succeeded'
    assert result['execution']['parent_session_id']==parent['claude_session_id']
    assert result['execution']['branch_session_id']!=parent['claude_session_id']
    assert parent['input_pending']  # status source was never mutated


def test_successful_cli_exit_without_work_is_not_completion(client):
    async def runner(*args):return {'returncode':0,'result':'I will do it later'}
    _,s,d,_,manager,v=setup(client,runner)
    async def scenario():await manager.submit(d['run_id'],v['id']);await drain(manager)
    asyncio.run(scenario())
    record=read(review.locate(s.folder(d['run_id']),v['id']))
    assert record['execution']['status']=='blocked' and record['status']=='received'
    assert cp.status(s,d['run_id'])['state_version']==d['state']['state_version']


def test_stale_queued_job_does_not_call_model(client):
    calls=[]
    async def runner(*args):calls.append(True)
    _,s,d,_,manager,v=setup(client,runner)
    async def scenario():
        await manager.serial.acquire()
        await manager.submit(d['run_id'],v['id'])
        cp.present(s,d['run_id'],'problem',d['presentations']['problem']['content'],d['state']['state_version'])
        manager.serial.release()
        await drain(manager)
    asyncio.run(scenario())
    record=read(review.locate(s.folder(d['run_id']),v['id']))
    assert not calls and record['status']=='needs_rebase' and record['execution']['status']=='blocked'


def test_error_is_visible_and_only_explicit_retry_calls_again(client):
    calls=[]
    async def runner(*args):calls.append(True);return {'is_error':True,'returncode':1,'result':'Synthetic auth failure'}
    _,s,d,_,manager,v=setup(client,runner)
    async def scenario():
        await manager.submit(d['run_id'],v['id']);await drain(manager)
        first=read(review.locate(s.folder(d['run_id']),v['id']))['execution']['branch_session_id']
        await manager.submit(d['run_id'],v['id']);assert len(calls)==1
        await manager.submit(d['run_id'],v['id'],retry=True);await drain(manager)
        assert read(review.locate(s.folder(d['run_id']),v['id']))['execution']['branch_session_id']!=first
    asyncio.run(scenario())
    record=read(review.locate(s.folder(d['run_id']),v['id']))
    assert len(calls)==2 and record['execution']['status']=='failed' and 'auth' in record['execution']['reason']
    assert len(record['execution_history'])==1 and record['execution_history'][0]['status']=='failed'


def test_wrong_project_never_starts_branch(client):
    calls=[]
    async def runner(*args):calls.append(True)
    _,s,d,parent,manager,v=setup(client,runner)
    parent['project_root']=str(s.project/'other')
    asyncio.run(manager.submit(d['run_id'],v['id']))
    record=read(review.locate(s.folder(d['run_id']),v['id']))
    assert not calls and record['execution']['status']=='blocked' and record['status']=='pending'


def test_shutdown_records_interruption_without_auto_retry(client):
    started=asyncio.Event()
    async def runner(*args):started.set();await asyncio.Event().wait()
    _,s,d,_,manager,v=setup(client,runner)
    async def scenario():
        await manager.submit(d['run_id'],v['id']);await started.wait();await manager.close()
    asyncio.run(scenario())
    record=read(review.locate(s.folder(d['run_id']),v['id']))
    assert record['execution']['status']=='interrupted'
    manager.recover()
    assert read(review.locate(s.folder(d['run_id']),v['id']))['execution']['status']=='interrupted'


def test_api_submission_dispatches_without_a_manual_wait(client):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from agentvast.visualization.api import create_studio_router
    c,s,_=client;d=c.post('/api/visual-studio/demo').json();calls=[]
    class Dispatcher:
        async def submit(self,run,fid,retry=False):
            calls.append((run,fid,retry))
            return read(review.locate(s.folder(run),fid))
    app=FastAPI();app.include_router(create_studio_router(s.project,branch_reviews=Dispatcher()))
    other=TestClient(app);v=request(d)
    assert other.post(f"/api/visual-studio/runs/{d['run_id']}/review-panel/feedback",json=v).status_code==200
    assert calls==[(d['run_id'],v['id'],False)]
    assert other.get(f"/api/visual-studio/runs/{d['run_id']}/review-panel").json()['execution_mode']=='branch'


def test_acceptance_retry_continues_missing_next_node_without_reapplying_acceptance(client):
    from agentvast.visualization import studio
    c,store,_=client;d=c.post('/api/visual-studio/demo').json();calls=[]
    parent=dict(state='running',project_root=str(store.project),claude_session_id=str(uuid.uuid4()),claude_command=sys.executable)
    async def status():return {'session':parent}
    async def runner(run,fid,job,prompt):
        calls.append(prompt)
        if len(calls)==1:
            review.resolve(store,run,fid,{'summary':'UNIT TEST exact designs accepted'})
        else:
            assert '接续重试' in prompt
            studio.demo_encoding(store,run)  # Synthetic unit-test fixture only.
        return {'returncode':0,'result':'Synthetic success'}
    manager=BranchReviews(store,status,runner)
    value=request(d,'accept');value['confirmations']={k:d['state']['checkpoints'][k]['digest'] for k in ('problem','abstraction')}
    review.submit(store,d['run_id'],value)
    async def scenario():
        await manager.submit(d['run_id'],value['id']);await drain(manager)
        record=read(review.locate(store.folder(d['run_id']),value['id']))
        assert record['status']=='processed' and record['execution']['status']=='blocked'
        await manager.submit(d['run_id'],value['id'],retry=True);await drain(manager)
    asyncio.run(scenario())
    assert read(review.locate(store.folder(d['run_id']),value['id']))['execution']['status']=='succeeded'
    replies=[e for e in review.snapshot(store,d['run_id'])['history'] if e['action']=='reply']
    assert len(replies)==2 and cp.status(store,d['run_id'])['checkpoints']['encoding']['status']=='presented'


def test_recovery_does_not_automatically_replay_uncertain_jobs(client):
    async def runner(*args):raise AssertionError('Recovery must not run a model')
    _,store,d,parent,manager,value=setup(client,runner)
    manager._update(d['run_id'],value['id'],{'status':'running','parent_session_id':parent['claude_session_id']})
    manager.recover()
    record=read(review.locate(store.folder(d['run_id']),value['id']))
    assert record['execution']['status']=='interrupted' and record['status']=='pending'
    assert not manager.tasks


def test_progress_reports_retry_and_tool_return_without_persisting_private_blocks(client):
    async def runner(*args):return {}
    _,s,d,_,manager,value=setup(client,runner)
    manager._progress(d['run_id'],value['id'],{'type':'system','subtype':'api_retry','attempt':2,'error_status':None})
    record=read(review.locate(s.folder(d['run_id']),value['id']))
    assert record['execution']['api_retry']['attempt']==2
    manager._progress(d['run_id'],value['id'],{'type':'assistant','message':{'content':[{'type':'thinking','thinking':'opaque-private-sentinel'},{'type':'tool_use','name':'Read','input':{'private':'opaque-input-sentinel'}}]}})
    manager._progress(d['run_id'],value['id'],{'type':'user','message':{'content':[{'type':'tool_result','content':'opaque-result-sentinel'}]}})
    record=read(review.locate(s.folder(d['run_id']),value['id']))
    assert record['execution']['activity']=='工具已返回，等待模型继续处理'
    assert all(x not in str(record) for x in ('opaque-private-sentinel','opaque-input-sentinel','opaque-result-sentinel'))
