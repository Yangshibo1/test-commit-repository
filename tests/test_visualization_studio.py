import json
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest

from agentvast.visualization import studio, checkpoints as cp
from agentvast.visualization.api import create_studio_router
from agentvast.visualization.workflow import Workflow, write, read
from test_visualization_checkpoints import payload


@pytest.fixture
def client(tmp_path, monkeypatch):
    repo = tmp_path / "repo"
    source = repo / "result/run_interactive_demo_20261124"
    source.mkdir(parents=True)
    rows = [dict(topic=name, seconds=second, action=action, event_id=i*4+j, source_index=i*4+j, file_reference=name+'.txt')
            for i,name in enumerate(['HiddenOrca','MellowOtter','SwiftWren']) for j,(second,action) in enumerate([(-2,'queue_subordinate_task'),(0,'saidit_post'),(1,'delete_file'),(2,'delete_file')])]
    write(source / 'view.json', rows)
    brief = dict(subtask_id='test', question='API TEST: compare episodes', finding='An API test fixture', finding_status='exploration',
                 data_preparation='Synthetic unit-test rows, not actual VAST findings', evidence=[], limitations=['Test only'])
    write(source / 'brief.json', brief)
    prepare = repo / 'examples/visualization/interactive_demo.py'
    prepare.parent.mkdir(parents=True)
    prepare.write_text('# Test fixture preparation')
    w = Workflow(source)
    run = w.init(source/'view.json', brief, interactive=True)
    a = cp.present(w, run['run_id'], 'problem', payload('problem'), 0)
    b = cp.present(w, run['run_id'], 'abstraction', payload('abstraction'), a['state_version'])
    write(source/'demo.json', dict(folder=run['folder'], state=b))
    monkeypatch.setattr(studio, 'REPO', repo)
    app = FastAPI()
    project = tmp_path / 'project'
    app.include_router(create_studio_router(project))
    return TestClient(app), Workflow(project), tmp_path


def answer(c, doc, stage, decision='accept'):
    return c.post(f"/api/visual-studio/runs/{doc['run_id']}/checkpoints/{stage}/respond",json=dict(
        decision=decision,user_message='API TEST synthetic response',state_version=doc['state']['state_version'],
        presentation_digest=doc['state']['checkpoints'][stage]['digest']))


def test_web_demo_preserves_gates_and_encoding_is_readable(client):
    c,store,_ = client
    d = c.post('/api/visual-studio/demo').json()
    assert d['demo'] and d['state']['next_checkpoint']=='problem'
    assert len(d['sample'])==8 and d['profile']['row_count']==12
    run = d['run_id']
    assert c.post(f'/api/visual-studio/runs/{run}/demo-encoding').status_code==409
    assert answer(c,d,'abstraction').status_code==409
    d = answer(c,d,'problem').json()
    d = answer(c,d,'abstraction').json()
    d = c.post(f'/api/visual-studio/runs/{run}/demo-encoding').json()
    assert d['presentations']['encoding']['content']['encodings']['x']['field']=='seconds'
    assert d['state']['next_checkpoint']=='encoding'
    # Merely inspecting the encoding does not accept it or create a chart.
    assert d['manifest']['head']==0
    assert c.post(f'/api/visual-studio/runs/{run}/demo-render').status_code==409
    revised = answer(c,d,'encoding','revise')
    assert revised.status_code==200
    assert revised.json()['history'][-1]['reply']['source']=='web_ui'
    assert c.post(f'/api/visual-studio/runs/{run}/demo-render').status_code==409
    assert c.get(f'/api/visual-studio/runs/{run}').json()['state']['checkpoints']['encoding']['status']=='changes_requested'


def test_upload_and_resume_instruction_do_not_send_to_agent(client):
    c,_,_ = client
    r = c.post('/api/visual-studio/runs',json=dict(filename='data.csv',content='category,value\nA,2\nB,4\n',question='API TEST compare values'))
    assert r.status_code==200
    d = r.json()
    assert d['brief']['finding_status']=='exploration' and not d['demo']
    assert d['state']['checkpoints']['problem']['status']=='presented'
    request = c.post(f"/api/visual-studio/runs/{d['run_id']}/agent-request").json()
    assert not request['delivery']['can_send']
    assert d['run_id'] in request['feedback']['prompt']
    assert '不要新建run' in request['feedback']['prompt']
    assert len(c.get('/api/visual-studio/runs').json()['runs'])==1
    assert c.post('/api/visual-studio/runs',json=dict(filename='bad.json',content='{"nested":[]}',question='Q')).status_code==409


def test_stale_web_reply_and_unapproved_finish_are_rejected(client):
    c,_,_ = client
    d = c.post('/api/visual-studio/demo').json()
    assert answer(c,d,'problem').status_code==200
    assert answer(c,d,'problem').status_code==409
    assert c.post(f"/api/visual-studio/runs/{d['run_id']}/finish").status_code==409
    assert c.get(f"/api/visual-studio/runs/{d['run_id']}/assets/1/manifest.json").status_code==404


def test_actual_demo_render_has_assets_but_does_not_fabricate_visual_review(client,monkeypatch):
    c,store,_ = client
    real_repo = Path(__file__).resolve().parents[1]
    if not (real_repo/'frontend/node_modules/d3-scale').exists():
        pytest.skip('Local Node rendering dependencies unavailable')
    d = c.post('/api/visual-studio/demo').json()
    d = answer(c,d,'problem').json()
    d = answer(c,d,'abstraction').json()
    d = c.post(f"/api/visual-studio/runs/{d['run_id']}/demo-encoding").json()
    d = answer(c,d,'encoding').json()
    monkeypatch.setattr(studio,'REPO',real_repo)
    rendered = c.post(f"/api/visual-studio/runs/{d['run_id']}/demo-render")
    assert rendered.status_code==200,rendered.text
    d = rendered.json()
    assert d['manifest']['head']==1 and not d['reviews']
    assert d['state']['checkpoints']['prototype']['status']=='presented'
    asset=c.get(f"/api/visual-studio/runs/{d['run_id']}/assets/1/index.html")
    assert asset.status_code==200
    assert 'sandbox allow-scripts' in asset.headers['content-security-policy']
    assert c.get(f"/api/visual-studio/runs/{d['run_id']}/assets/1/preview.png").content.startswith(b'\x89PNG')
    assert c.post(f"/api/visual-studio/runs/{d['run_id']}/finish").status_code==409
