import argparse
import json
import math
import os
import time
import uuid
from datetime import datetime
from pathlib import Path

from concurrent.futures import ThreadPoolExecutor
from flowforge_sdk import FlowForge
import httpx


def percentile(values, p):
    if not values:
        return None

    return sorted(values)[
        max(0, math.ceil(len(values) * p) - 1)
    ]


def timing_summary(timings):
    queue, execution, total, created, finished = [], [], [], [], []
    for row in timings.values():
        c, s, a, e = [datetime.fromisoformat(row[k]) for k in
                     ('created_at', 'first_started_at', 'final_started_at', 'finished_at')]
        queue.append((s-c).total_seconds()*1000)
        execution.append((e-a).total_seconds()*1000)
        total.append((e-c).total_seconds()*1000)
        created.append(c)
        finished.append(e)
    def stats(values):
        return {f'p{int(p*100)}': percentile(values,p) for p in (.5,.95,.99)}
    span = (max(finished)-min(created)).total_seconds() if created else None
    return {'samples': len(total), 'queue_wait_ms': stats(queue),
            'final_attempt_ms': stats(execution), 'end_to_end_ms': stats(total),
            'db_window_seconds': span,
            'db_completed_per_second': len(total)/span if span and span > 0 else None}


def main():
    p = argparse.ArgumentParser()

    p.add_argument('--jobs', type=int, default=20)
    p.add_argument('--concurrency', type=int, default=4)
    p.add_argument('--timeout', type=float, default=60)
    p.add_argument('--url', default='http://127.0.0.1:8000')
    p.add_argument('--delay', type=float, default=0.1)

    p.add_argument('--output', type=Path)
    p.add_argument('--workers', type=int, help='Worker count label; does not scale Docker')
    p.add_argument('--workload', choices=['echo', 'cpu_hash'], default='echo')
    p.add_argument('--rounds', type=int, default=100000)
    a = p.parse_args()
    if not 1 <= a.rounds <= 1000000:
        p.error('Invalid rounds')

    if (
        not 1 <= a.jobs <= 1000
        or not 1 <= a.concurrency <= 32
        or not math.isfinite(a.timeout)
        or a.timeout <= 0
        or not 0 <= a.delay <= 120
    ):
        p.error('Invalid benchmark bounds')

    key = os.environ.get('FLOWFORGE_API_KEY')
    run = uuid.uuid4().hex

    if not key:
        p.error('Set FLOWFORGE_API_KEY first')

    start = time.monotonic()

    with FlowForge(key, a.url) as api:

        # Submit jobs concurrently
        def submit(i):
            t = time.monotonic()

            try:
                job = api.submit(
                    {
                        'message': f'benchmark-{run}-{i}',
                        'delay_seconds': a.delay,
                        **({'rounds': a.rounds} if a.workload == 'cpu_hash' else {})
                    },
                    job_type=a.workload,
                    idempotency_key=f'{run}-{i}'
                )

                latency = (time.monotonic() - t) * 1000

                return job, latency, None

            except httpx.HTTPError as e:
                return None, None, str(e)

        with ThreadPoolExecutor(
            max_workers=a.concurrency
        ) as pool:
            results = list(
                pool.map(submit, range(a.jobs))
            )

        submission_seconds = time.monotonic() - start

        pending = {
            str(r[0]['id'])
            for r in results
            if r[0]
        }

        accepted = len(pending)
        completed_ids = []
        completed = 0
        failed = 0
        poll_errors = 0
        batch_requests = 0
        missing_statuses = 0

        deadline = time.monotonic() + a.timeout

        # Efficient batch status monitoring
        while pending and time.monotonic() < deadline:

            job_ids = list(pending)

            # Process up to 100 IDs per request
            for i in range(0, len(job_ids), 100):

                if time.monotonic() >= deadline:
                    break

                batch = job_ids[i:i + 100]

                try:
                    batch_requests += 1

                    response = api.batch_status(batch)

                    statuses = response['statuses']

                except httpx.HTTPError:
                    poll_errors += 1
                    continue

                for job_id in batch:

                    status = statuses.get(job_id)

                    if status is None:
                        missing_statuses += 1
                        continue

                    if status in (
                        'COMPLETED',
                        'FAILED',
                        'CANCELLED'
                    ):
                        pending.remove(job_id)

                        if status == 'COMPLETED':
                            completed_ids.append(job_id)
                        completed += status == 'COMPLETED'
                        failed += status != 'COMPLETED'

            if pending:
                remaining = deadline - time.monotonic()

                if remaining > 0:
                    time.sleep(min(0.5, remaining))

        elapsed = time.monotonic() - start
        timings = {}
        timing_errors = 0
        for i in range(0, len(completed_ids), 100):
            try:
                timings.update(api.batch_timing(completed_ids[i:i+100])['timings'])
            except httpx.HTTPError:
                timing_errors += 1


    latencies = [
        r[1]
        for r in results
        if r[1] is not None
    ]

    # Generate benchmark report
    report = {
        'run_id': run,
        'workload': a.workload,
        'rounds': a.rounds if a.workload == 'cpu_hash' else None,
        'workers_label': a.workers,
        'database_timing': timing_summary(timings),
        'timing_errors': timing_errors,
        'missing_timings': completed - len(timings),
        'requested': a.jobs,
        'delay_seconds': a.delay,
        'concurrency': a.concurrency,
        'accepted': accepted,

        'submission_errors': [
            r[2]
            for r in results
            if r[2]
        ],

        'submission_seconds': submission_seconds,

        'accepted_per_second':
            accepted / submission_seconds,

        'submission_latency_ms': {
            f'p{int(p * 100)}': percentile(latencies, p)
            for p in (0.5, 0.95, 0.99)
        },

        'completed': completed,
        'failed_or_cancelled': failed,
        'unresolved': len(pending),
        'poll_errors': poll_errors,

        'batch_requests': batch_requests,
        'missing_statuses': missing_statuses,

        'elapsed_seconds': elapsed,

        'observed_completed_per_second':
            completed / elapsed
    }

    text = json.dumps(report, indent=2)
    print(text)
    if a.output:
        a.output.parent.mkdir(parents=True, exist_ok=True)
        a.output.write_text(text + '\n', encoding='utf-8')
    if completed != a.jobs or poll_errors or missing_statuses or timing_errors or len(timings) != completed:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
