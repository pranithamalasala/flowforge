# FlowForge

A PostgreSQL-backed distributed background job processing system built with FastAPI and Python. Submit work over HTTP, execute it asynchronously with independently scalable workers, and inspect job state, retries and operational metrics.

## Architecture

```mermaid
flowchart LR
    C[Client / Python SDK / CLI] --> A[FastAPI]
    A --> D[(PostgreSQL 16)]
    W1[Worker 1] <--> D
    W2[Worker 2] <--> D
    W3[Worker N] <--> D
    P[Prometheus] -->|Scrape metrics| A
    G[Grafana] -->|Query| P
```

PostgreSQL is the durable source of truth. Workers claim eligible jobs using `FOR UPDATE SKIP LOCKED`, execute outside the claim transaction, and use renewable leases and fencing tokens to protect state transitions. See [architecture](docs/architecture.md).

## Features

- Priority queue, delayed scheduling and idempotent submission.
- Concurrent workers, heartbeat, expired-lease recovery and exponential retry backoff with jitter.
- Attempt history, failed-job listing, replay and cancellation of waiting jobs.
- API-key authentication and process-local rate limiting.
- Prometheus metrics, Grafana dashboard, structured logs and GitHub Actions CI configuration.
- Python SDK, CLI and concurrent benchmark utility.

## Local quickstart

Requires Docker Compose, Python 3.12 and a Linux-compatible shell. On a fresh checkout only, create a local secret (do not overwrite an existing `.env`):

```bash
umask 077
if [ ! -f .env ]; then
  printf 'FLOWFORGE_API_KEY=%s\nFLOWFORGE_RATE_LIMIT=120\n' "$(openssl rand -hex 32)" > .env
fi
```

Ensure `.env` and `.venv/` are ignored by Git. Start the database and API, apply migrations, then start workers and monitoring:

```bash
docker compose up -d --build db api
docker compose exec api alembic upgrade head
docker compose up -d --scale worker=3
```

| Interface | Local URL |
|---|---|
| Swagger UI | http://127.0.0.1:8000/docs |
| Health / readiness | http://127.0.0.1:8000/health and /ready |
| Prometheus | http://127.0.0.1:9090 |
| Grafana | http://127.0.0.1:3000 |

Grafana's initial default credentials are admin/admin on a fresh instance; change the password. In Swagger, authorize using the API key from `.env`.

## SDK and CLI

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
set -a; source .env; set +a
python -m flowforge_sdk submit "Hello FlowForge"
python -m flowforge_sdk stats
# Replace JOB_ID with the returned UUID
python -m flowforge_sdk get JOB_ID
```

## API

All `/jobs` routes require `X-API-Key`. Optional `Idempotency-Key` on submission prevents duplicate job records for the same request.

| Method | Route | Purpose |
|---|---|---|
| POST | /jobs | Submit |
| GET | /jobs | List |
| GET | /jobs/stats | Queue counts |
| GET | /jobs/{id} | Status and result |
| GET | /jobs/{id}/attempts | Attempt history |
| POST | /jobs/{id}/cancel | Cancel waiting job |
| GET | /jobs/dead-letter/list | Failed jobs |
| POST | /jobs/{id}/replay | Create a new job from a failed job |

## Testing and benchmarks

Run against a disposable development/test database, not production data:

```bash
docker compose exec api python -m pytest -q
python -m pytest tests/test_sdk.py -q
python -m tools.benchmark --jobs 20 --concurrency 3
```

Reported local results: 23 backend tests and 2 SDK tests passed in separate runs; 70/70 benchmark jobs completed across four runs. CI is configured; remote CI outcome has not yet been verified.

| Workers | Jobs | P95 submission | Submissions/s | Observed completions/s |
|---:|---:|---:|---:|---:|
| 1 | 20 | 45.66 ms | 52.41 | 7.24 |
| 3 | 20 | 51.41 ms | 57.29 | 7.32 |
| 5 | 20 | 60.98 ms | 46.97 | 7.44 |

These are small local echo-job smoke benchmarks, not production capacity estimates. See [results](docs/final-benchmark-results.md).

## Reliability and scope

At-least-once execution, not exactly-once external side effects. Demo handlers only; no production deployment or multi-tenant isolation is claimed. PostgreSQL is a single point of failure in this local topology. See [design trade-offs](docs/design-tradeoffs.md).
