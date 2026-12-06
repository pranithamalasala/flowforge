from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from sqlalchemy import select, func
from sqlalchemy.orm import Session
from app.database import engine
from app.models import Job, Attempt
from app.worker import claim, finish, recover, execute
from uuid import uuid4


def make_job(max_attempts=2):
    with Session(engine) as s, s.begin():
        j = Job(id=uuid4(), job_type='echo', payload={'message':'hello'}, max_attempts=max_attempts, request_hash='test')
        s.add(j)
        return j.id


def status(id):
    with Session(engine) as s:
        return s.get(Job,id).status


def expire(id, field):
    with Session(engine) as s, s.begin():
        j = s.get(Job,id)
        setattr(j, field, s.scalar(select(func.now())) - timedelta(seconds=1))


def test_atomic_claim():
    id = make_job()
    with ThreadPoolExecutor(max_workers=8) as pool:
        claims = list(pool.map(lambda _: claim(job_id=id), range(8)))
    assert sum(c is not None for c in claims) == 1
    c = next(c for c in claims if c)
    assert finish(c, execute(c))
    assert status(id) == 'COMPLETED'
    assert not finish(c, {})


def test_retry_and_terminal_failure():
    id = make_job()
    c = claim(job_id=id)
    assert finish(c, error='test')
    assert status(id) == 'RETRY_WAIT'
    assert claim(job_id=id) is None
    expire(id, 'available_at')
    c2 = claim(job_id=id)
    assert c2.token != c.token
    assert not finish(c, {})
    assert finish(c2, error='test again')
    assert status(id) == 'FAILED'
    with Session(engine) as s:
        assert s.get(Attempt,(id,2)).finished_at is not None


def test_expired_lease_recovery():
    id = make_job()
    c = claim(job_id=id)
    expire(id, 'lease_until')
    assert not finish(c, {})
    assert recover(id) == 1
    assert status(id) == 'RETRY_WAIT'
    expire(id, 'available_at')
    c2 = claim(job_id=id)
    assert not finish(c, {})
    assert finish(c2, execute(c2))
    assert status(id) == 'COMPLETED'


def test_expired_final_attempt():
    id = make_job(1)
    claim(job_id=id)
    expire(id, 'lease_until')
    assert recover(id) == 1
    assert status(id) == 'FAILED'
