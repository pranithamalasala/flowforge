from datetime import timedelta
from sqlalchemy import select, func
from sqlalchemy.orm import Session
from app.database import engine
from app.models import Job
from app.worker import claim, renew, finish, recover
from uuid import uuid4
from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app, headers={"X-API-Key": "test-only-key"})

def make_job():
    r = client.post('/jobs', json={'job_type':'echo','payload':{},'max_attempts':1})
    assert r.status_code == 201
    from uuid import UUID
    return UUID(r.json()['id'])

def test_renew_and_finish():
    id = make_job()
    c = claim(lease_seconds=10, job_id=id)
    assert renew(c, 60)
    with Session(engine) as s:
        assert s.get(Job,id).lease_until > s.scalar(select(func.now())) + timedelta(seconds=30)
    assert finish(c, {})
    assert not renew(c)

def test_expired_heartbeat_rejected():
    id = make_job()
    c = claim(job_id=id)
    with Session(engine) as s, s.begin():
        s.get(Job,id).lease_until = s.scalar(select(func.now())) - timedelta(seconds=1)
    assert not renew(c)
    assert recover(id) == 1

def test_history_and_replay():
    id = make_job()
    assert client.post(f'/jobs/{id}/replay').status_code == 409
    c = claim(job_id=id)
    assert finish(c, error='test failure')
    history = client.get(f'/jobs/{id}/attempts').json()
    assert len(history) == 1 and history[0]['error'] == 'test failure'
    assert client.get('/jobs/dead-letter/list').status_code == 200
    r = client.post(f'/jobs/{id}/replay')
    assert r.status_code == 201
    assert r.json()['id'] != str(id) and r.json()['attempts'] == 0
    assert client.get(f'/jobs/{id}').json()['status'] == 'FAILED'
