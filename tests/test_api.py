import importlib
from fastapi.testclient import TestClient

def test_authenticated_control_and_live_blocked(tmp_path,monkeypatch):
    monkeypatch.setenv('DATA_DIR',str(tmp_path)); monkeypatch.setenv('DATABASE_URL','sqlite:///'+str(tmp_path/'api.db')); monkeypatch.setenv('DASHBOARD_PASSWORD','test-only-password')
    import alphapulse.api.main as module
    module=importlib.reload(module)
    client=TestClient(module.app)
    assert client.get('/healthz').status_code==200
    assert client.get('/api/v1/status').status_code==401
    client.auth=('local','test-only-password')
    assert client.get('/api/v1/status').status_code==200
    assert client.post('/api/v1/control/pause',json={}).status_code==403
    headers={'X-AlphaPulse-Control':'1','Origin':'http://127.0.0.1:8080'}
    assert client.post('/api/v1/control/pause',json={},headers=headers).status_code==200
    assert client.get('/api/v1/status').json()['control']['paused'] is True
    assert client.post('/api/v1/control/arm-live',json={},headers=headers).status_code==409
    headers['Origin']='https://evil.invalid'
    assert client.post('/api/v1/control/resume',json={},headers=headers).status_code==403
