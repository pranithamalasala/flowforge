import hashlib
import uuid
import pytest
from app.worker import Claim, execute, claim, finish
from fastapi.testclient import TestClient
from app.main import app

@pytest.mark.parametrize('rounds', [0, -1, 1000001, True, 1.5])
def test_invalid_rounds(rounds):
    with pytest.raises(ValueError):
        execute(Claim(uuid.uuid4(), uuid.uuid4(), 'cpu_hash', {'rounds': rounds}))

def test_cpu_job():
    client = TestClient(app, headers={'X-API-Key': 'test-only-key'})
    r = client.post('/jobs', json={'job_type': 'cpu_hash', 'payload': {'rounds': 2}})
    assert r.status_code == 201
    c = claim(job_id=uuid.UUID(r.json()['id']))
    result = execute(c)
    assert result['digest'] == hashlib.sha256(hashlib.sha256(b'flowforge').digest()).hexdigest()
    assert finish(c, result=result)
    assert client.get('/jobs/' + r.json()['id']).json()['result'] == result
