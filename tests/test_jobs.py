import uuid
from concurrent.futures import ThreadPoolExecutor
from fastapi.testclient import TestClient
from app.main import app

client = TestClient(
    app,
    headers={"X-API-Key": "test-only-key"}
)

BODY = {
    "job_type": "echo",
    "payload": {"message": "hello"}
}


def test_submit_and_read():
    r = client.post("/jobs", json=BODY)
    assert r.status_code == 201

    job = r.json()

    assert job["status"] == "PENDING"
    assert job["attempts"] == 0
    assert client.get(r.headers["location"]).json() == job


def test_missing():
    assert client.get(
        f"/jobs/{uuid.uuid4()}"
    ).status_code == 404


def test_invalid():
    assert client.post(
        "/jobs",
        json={**BODY, "max_attempts": 0}
    ).status_code == 422


def test_unknown_handler():
    assert client.post(
        "/jobs",
        json={**BODY, "job_type": "arbitrary_code"}
    ).status_code == 422


def test_idempotency():
    headers = {"Idempotency-Key": str(uuid.uuid4())}

    first = client.post(
        "/jobs", json=BODY, headers=headers
    )

    second = client.post(
        "/jobs", json=BODY, headers=headers
    )

    assert first.status_code == 201
    assert second.status_code == 200
    assert first.json()["id"] == second.json()["id"]

    assert client.post(
        "/jobs",
        json={**BODY, "priority": 5},
        headers=headers
    ).status_code == 409


def test_concurrent_submission():
    headers = {"Idempotency-Key": str(uuid.uuid4())}

    with ThreadPoolExecutor(max_workers=8) as pool:
        responses = list(
            pool.map(
                lambda _: client.post(
                    "/jobs", json=BODY, headers=headers
                ),
                range(8)
            )
        )

    assert sorted(
        r.status_code for r in responses
    ) == [200] * 7 + [201]

    assert len({
        r.json()["id"] for r in responses
    }) == 1


def test_list_limit():
    r = client.get("/jobs?limit=1")

    assert r.status_code == 200
    assert len(r.json()) <= 1


# NEW BATCH STATUS TESTS

def test_batch_status_multiple_jobs():
    job_ids = []

    for _ in range(3):
        r = client.post("/jobs", json=BODY)

        assert r.status_code == 201
        job_ids.append(r.json()["id"])

    r = client.post(
        "/jobs/batch-status",
        json={"job_ids": job_ids}
    )

    assert r.status_code == 200

    statuses = r.json()["statuses"]

    assert len(statuses) == 3

    for job_id in job_ids:
        assert statuses[job_id] == "PENDING"


def test_batch_status_missing_job():
    missing_id = str(uuid.uuid4())

    r = client.post(
        "/jobs/batch-status",
        json={"job_ids": [missing_id]}
    )

    assert r.status_code == 200
    assert r.json()["statuses"] == {}


def test_batch_status_empty_list():
    r = client.post(
        "/jobs/batch-status",
        json={"job_ids": []}
    )

    assert r.status_code == 422


def test_batch_status_limit():
    job_ids = [
        str(uuid.uuid4()) for _ in range(101)
    ]

    r = client.post(
        "/jobs/batch-status",
        json={"job_ids": job_ids}
    )

    assert r.status_code == 422


def test_batch_status_invalid_uuid():
    r = client.post(
        "/jobs/batch-status",
        json={"job_ids": ["invalid-id"]}
    )

    assert r.status_code == 422


def test_batch_status_unauthorized():
    unauthorized_client = TestClient(app)

    r = unauthorized_client.post(
        "/jobs/batch-status",
        json={"job_ids": [str(uuid.uuid4())]}
    )

    assert r.status_code == 401


def test_batch_status_duplicate_ids():
    r = client.post("/jobs", json=BODY)

    assert r.status_code == 201

    job_id = r.json()["id"]

    r = client.post(
        "/jobs/batch-status",
        json={"job_ids": [job_id, job_id]}
    )

    assert r.status_code == 200
    assert len(r.json()["statuses"]) == 1
    assert r.json()["statuses"][job_id] == "PENDING"


def test_batch_timing_completed():
    from app.worker import claim, finish
    r = client.post('/jobs', json=BODY)
    assert r.status_code == 201
    job_id = r.json()['id']
    assert client.post('/jobs/batch-timing', json={'job_ids': [job_id]}).json() == {'timings': {}}
    c = claim(job_id=uuid.UUID(job_id))
    assert c is not None
    assert finish(c, result={'ok': True})
    r = client.post('/jobs/batch-timing', json={'job_ids': [job_id, str(uuid.uuid4())]})
    assert r.status_code == 200
    from datetime import datetime
    t = r.json()['timings']
    assert set(t) == {job_id}
    row = t[job_id]
    assert datetime.fromisoformat(row['created_at']) <= datetime.fromisoformat(row['first_started_at']) <= datetime.fromisoformat(row['finished_at'])


def test_batch_timing_validation():
    assert client.post('/jobs/batch-timing', json={'job_ids': []}).status_code == 422
    assert TestClient(app).post('/jobs/batch-timing', json={'job_ids': [str(uuid.uuid4())]}).status_code == 401
