from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError
from app.main import app, engine

client = TestClient(app, headers={"X-API-Key": "test-only-key"})

def test_health():
    response = client.get('/health')
    assert response.status_code == 200
    assert response.json() == {'status': 'ok'}

def test_database_ready():
    response = client.get('/ready')
    assert response.status_code == 200
    assert response.json() == {'status': 'ready'}

def test_database_unavailable(monkeypatch):
    def fail():
        raise OperationalError('SELECT 1', {}, Exception('unavailable'))
    monkeypatch.setattr(engine, 'connect', fail)
    assert client.get('/ready').status_code == 503
