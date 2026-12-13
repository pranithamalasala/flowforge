import hashlib
import logging
import random
import threading
import time
import uuid
from dataclasses import dataclass
from datetime import timedelta
from sqlalchemy import select, func, text
from sqlalchemy.orm import Session
from app.database import engine
from app.models import Job, Attempt

log = logging.getLogger(__name__)

@dataclass(frozen=True)
class Claim:
    id: uuid.UUID
    token: uuid.UUID
    kind: str
    payload: dict


def claim(lease_seconds=30, job_id=None):
    with Session(engine) as s, s.begin():
        q = select(Job).where(text("status IN ('PENDING','RETRY_WAIT') AND attempts < max_attempts"), Job.available_at <= func.now())
        if job_id is not None:
            q = q.where(Job.id == job_id)
        job = s.scalar(q.order_by(Job.priority.desc(), Job.available_at, Job.id).limit(1).with_for_update(skip_locked=True))
        if job is None:
            return None
        now = s.scalar(select(func.clock_timestamp()))
        job.status = 'RUNNING'
        job.attempts += 1
        job.lease_token = uuid.uuid4()
        job.lease_until = now + timedelta(seconds=lease_seconds)
        s.add(Attempt(job_id=job.id, number=job.attempts))
        return Claim(job.id, job.lease_token, job.job_type, job.payload)


def transition(s, job, now, result=None, error=None):
    attempt = s.get(Attempt, (job.id, job.attempts))
    attempt.finished_at = now
    attempt.error = error
    job.lease_token = None
    job.lease_until = None
    if error is None:
        job.status = 'COMPLETED'
        job.result = result
    elif job.attempts >= job.max_attempts:
        job.status = 'FAILED'
    else:
        job.status = 'RETRY_WAIT'
        job.available_at = now + timedelta(seconds=min(60, 2 ** job.attempts) * random.uniform(0.8, 1.0))


def finish(claimed, result=None, error=None):
    with Session(engine) as s, s.begin():
        job = s.scalar(select(Job).where(Job.id == claimed.id).with_for_update())
        now = s.scalar(select(func.clock_timestamp()))
        if job is None or job.status != 'RUNNING' or job.lease_token != claimed.token or job.lease_until <= now:
            return False
        transition(s, job, now, result, error)
        return True


def renew(claimed, lease_seconds=30):
    with Session(engine) as s, s.begin():
        job = s.scalar(select(Job).where(Job.id == claimed.id).with_for_update())
        now = s.scalar(select(func.clock_timestamp()))
        if job is None or job.status != 'RUNNING' or job.lease_token != claimed.token or job.lease_until <= now:
            return False
        job.lease_until = now + timedelta(seconds=lease_seconds)
        return True


def heartbeat(claimed, stop):
    while not stop.wait(5):
        try:
            if not renew(claimed):
                log.warning('lease lost job=%s', claimed.id)
                return
        except Exception:
            log.exception('heartbeat failed job=%s', claimed.id)


def recover(job_id=None):
    with Session(engine) as s, s.begin():
        q = select(Job).where(text("status = 'RUNNING'"), Job.lease_until <= func.now())
        if job_id is not None:
            q = q.where(Job.id == job_id)
        jobs = list(s.scalars(q.order_by(Job.lease_until).limit(100).with_for_update(skip_locked=True)))
        now = s.scalar(select(func.clock_timestamp()))
        for job in jobs:
            transition(s, job, now, error='Lease expired')
        return len(jobs)


def execute(c):
    delay = c.payload.get('delay_seconds', 0)
    if type(delay) not in (int, float) or not 0 <= delay <= 120:
        raise ValueError('Invalid delay')
    if delay:
        time.sleep(delay)
    if c.payload.get('simulate_failure') is True:
        raise ValueError('Simulated handler failure')
    if c.kind == 'cpu_hash':
        rounds = c.payload.get('rounds', 100000)
        if type(rounds) is not int or not 1 <= rounds <= 1000000:
            raise ValueError('Invalid hash rounds')
        digest = b'flowforge'
        for _ in range(rounds):
            digest = hashlib.sha256(digest).digest()
        return {'digest': digest.hex(), 'rounds': rounds}
    if c.kind == 'echo':
        return {'echo': c.payload}
    if c.kind == 'generate_report':
        return {'report_id': c.payload.get('report_id'), 'demo': True}
    raise ValueError('Unknown handler')


def main():
    from app.logging_config import configure_logging
    configure_logging()
    next_recovery = 0.0
    idle = 0.05
    while True:
        try:
            if time.monotonic() >= next_recovery:
                recover()
                next_recovery = time.monotonic() + 2.0
            c = claim()
            if c is None:
                time.sleep(idle)
                idle = min(0.5, idle * 2)
                continue
            idle = 0.05
            log.info('claimed job=%s', c.id)
            stop = threading.Event()
            thread = threading.Thread(target=heartbeat, args=(c, stop), daemon=True)
            thread.start()
            try:
                result = execute(c)
            except Exception as exc:
                accepted = finish(c, error=type(exc).__name__ + ': handler failed')
            else:
                accepted = finish(c, result=result)
            finally:
                stop.set()
                thread.join()
            log.info('finished job=%s accepted=%s', c.id, accepted)
        except Exception:
            log.exception('worker iteration failed')
            time.sleep(2)

if __name__ == '__main__':
    main()
