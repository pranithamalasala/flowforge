from datetime import datetime, timezone, timedelta
from uuid import UUID
from fastapi.testclient import TestClient
from app.main import app
from app.worker import claim

client = TestClient(app, headers={'X-API-Key': 'test-only-key'})
BODY = {'job_type':'echo','payload':{}}

def test_auth():
    assert TestClient(app).get('/jobs').status_code == 401
    assert client.get('/jobs').status_code == 200

def test_rate_limit(monkeypatch):
    monkeypatch.setenv('FLOWFORGE_RATE_LIMIT', '1')
    assert client.get('/jobs').status_code == 200
    assert client.get('/jobs').status_code == 429

def test_scheduling_and_cancel():
    future = datetime.now(timezone.utc) + timedelta(hours=1)
    r = client.post('/jobs', json={**BODY,'scheduled_at':future.isoformat()})
    assert r.status_code == 201
    job = r.json()
    assert datetime.fromisoformat(job['available_at']) == future
    assert claim(job_id=UUID(job['id'])) is None
    assert client.post(f"/jobs/{job['id']}/cancel").json()['status'] == 'CANCELLED'
    assert claim(job_id=UUID(job['id'])) is None
    assert client.get('/jobs/stats').json()['CANCELLED'] >= 1

def test_naive_time_rejected():
    assert client.post('/jobs', json={**BODY,'scheduled_at':'2030-01-01T00:00:00'}).status_code == 422
