"""The VA server owns its entrypoint and serves no AgentVAST workspace."""
from fastapi.testclient import TestClient

from vast_va.__main__ import create_app


def test_standalone_app_does_not_mount_agentvast_routes(tmp_path):
    with TestClient(create_app(tmp_path)) as client:
        assert client.get('/api/observations').status_code == 404
        assert client.get('/api/charts').status_code == 404
        response = client.get('/api/mc2/config')
        assert response.status_code == 404
        assert str(tmp_path / 'source.json') in response.json()['detail']['message']


def test_built_frontend_is_served_from_own_project(tmp_path):
    dist = tmp_path / 'frontend' / 'dist'
    dist.mkdir(parents=True)
    (dist / 'index.html').write_text('<!doctype html><title>VAST VA</title>')
    with TestClient(create_app(tmp_path)) as client:
        response = client.get('/')
        assert response.status_code == 200
        assert '<title>VAST VA</title>' in response.text
        assert client.get('/api/mc2/config').status_code == 404
