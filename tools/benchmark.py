import argparse
import json
import math
import os
import time
import uuid

from concurrent.futures import ThreadPoolExecutor
from flowforge_sdk import FlowForge
import httpx


def percentile(values, p):
    if not values:
        return None

    return sorted(values)[
        max(0, math.ceil(len(values) * p) - 1)
    ]


def main():
    p = argparse.ArgumentParser()

    p.add_argument('--jobs', type=int, default=20)
    p.add_argument('--concurrency', type=int, default=4)
    p.add_argument('--timeout', type=float, default=60)
    p.add_argument('--url', default='http://127.0.0.1:8000')
    p.add_argument('--delay', type=float, default=0.1)

    a = p.parse_args()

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
                        'delay_seconds': a.delay
                    },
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

                        completed += status == 'COMPLETED'
                        failed += status != 'COMPLETED'

            if pending:
                remaining = deadline - time.monotonic()

                if remaining > 0:
                    time.sleep(min(0.5, remaining))

    elapsed = time.monotonic() - start

    latencies = [
        r[1]
        for r in results
        if r[1] is not None
    ]

    # Generate benchmark report
    report = {
        'run_id': run,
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

    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()