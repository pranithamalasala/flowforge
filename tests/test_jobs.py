import uuid
from concurrent.futures import ThreadPoolExecutor
from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app, headers={"X-API-Key": "test-only-key"})
BODY = {"job_type": "echo", "payload": {"message": "hello"}}

def test_submit_and_read():
    r = client.post("/jobs", json=BODY)
    assert r.status_code == 201
    job = r.json()
    assert job["status"] == "PENDING"
    assert job["attempts"] == 0
    assert client.get(r.headers["location"]).json() == job

def test_missing():
    assert client.get(f"/jobs/{uuid.uuid4()}").status_code == 404

def test_invalid():
    assert client.post("/jobs", json={**BODY, "max_attempts": 0}).status_code == 422

def test_unknown_handler():
    assert client.post("/jobs", json={**BODY, "job_type": "arbitrary_code"}).status_code == 422

def test_idempotency():
    headers = {"Idempotency-Key": str(uuid.uuid4())}
    first = client.post("/jobs", json=BODY, headers=headers)
    second = client.post("/jobs", json=BODY, headers=headers)
    assert first.status_code == 201
    assert second.status_code == 200
    assert first.json()["id"] == second.json()["id"]
    assert client.post("/jobs", json={**BODY, "priority": 5}, headers=headers).status_code == 409

def test_concurrent_submission():
    headers = {"Idempotency-Key": str(uuid.uuid4())}
    with ThreadPoolExecutor(max_workers=8) as pool:
        responses = list(pool.map(lambda _: client.post("/jobs", json=BODY, headers=headers), range(8)))
    assert sorted(r.status_code for r in responses) == [200]*7 + [201]
    assert len({r.json()["id"] for r in responses}) == 1

def test_list_limit():
    r = client.get("/jobs?limit=1")
    assert r.status_code == 200
    assert len(r.json()) <= 1
