from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)

def test_metrics_queue():
    response = client.get('/metrics')
    assert response.status_code == 200
    assert 'flowforge_jobs{status="CANCELLED"}' in response.text
    assert 'flowforge_finished_attempts' in response.text

def test_metrics_http():
    client.get('/health')
    response = client.get('/metrics')
    assert 'flowforge_http_requests_total{method="GET",route="/health",status="200"}' in response.text
    assert 'flowforge_http_request_duration_seconds_bucket' in response.text
