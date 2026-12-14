# FlowForge

![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-Backend-009688?logo=fastapi&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-4169E1?logo=postgresql&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)
![Tests](https://img.shields.io/badge/Tests-25%20Passed-brightgreen)
![Prometheus](https://img.shields.io/badge/Monitoring-Prometheus-E6522C?logo=prometheus&logoColor=white)
![Grafana](https://img.shields.io/badge/Dashboard-Grafana-F46800?logo=grafana&logoColor=white)

A distributed background job processing engine built with Python, FastAPI, and PostgreSQL, designed for concurrent execution, fault tolerance, and reliable asynchronous task processing.

FlowForge implements atomic job claiming, renewable leases, fencing tokens, idempotent submissions, automatic retries, and operational observability through independently scalable workers.

## Performance Highlights

| Metric | Result |
|---|---:|
| Job submissions accepted | 1,000 |
| Benchmark concurrency | 10 |
| Observed job completions/sec | 19.67 |
| Submission errors | 0 |
| Automated tests passed | 25 |
| P95 final-attempt duration | 54.05 ms |
| P95 end-to-end duration | 40.81 s |

Results are from local development benchmarks using demo workloads. They are not production capacity guarantees.

## Why FlowForge?

Long-running operations can block synchronous APIs, increase response latency, and negatively affect user experience.

FlowForge separates job submission from execution, allowing applications to accept requests over HTTP while background workers process tasks asynchronously.

The system addresses several distributed computing challenges:

- Concurrent job processing without conflicting job claims.
- Worker crash detection and automatic job recovery.
- Duplicate submission prevention through idempotency.
- Controlled retries for transient failures.
- Protection against stale worker state transitions.
- Operational visibility into job execution and failures.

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

PostgreSQL acts as the durable source of truth for job state, scheduling, attempts, and execution metadata.

Workers claim eligible jobs using `FOR UPDATE SKIP LOCKED`, execute outside the claim transaction, and use renewable leases and fencing tokens to protect state transitions.

Workers can be scaled independently of the API service.

For implementation details, see [Architecture Documentation](docs/architecture.md).

## Job Lifecycle

```mermaid
stateDiagram-v2
    [*] --> PENDING

    PENDING --> RUNNING: Worker claims job
    PENDING --> CANCELLED: Cancellation

    RUNNING --> COMPLETED: Successful execution
    RUNNING --> RETRY_WAIT: Retryable failure
    RUNNING --> FAILED: Terminal failure
    RUNNING --> PENDING: Expired lease recovery

    RETRY_WAIT --> RUNNING: Retry becomes eligible
    RETRY_WAIT --> CANCELLED: Cancellation

    COMPLETED --> [*]
    FAILED --> [*]
    CANCELLED --> [*]
```

## Core Features

### Distributed Job Processing

- Asynchronous background execution.
- Concurrent, independently scalable workers.
- Atomic job claiming with PostgreSQL row-level locking.
- Priority-based job scheduling.
- Delayed job execution.

### Reliability and Fault Tolerance

- Renewable worker leases.
- Heartbeat-based lease renewal.
- Expired-lease recovery.
- Fencing tokens for stale-worker protection.
- Exponential retry backoff with jitter.
- Idempotent job submission.
- Persistent execution attempt history.
- Failed-job listing and replay.
- Cancellation of waiting jobs.

### Security

- API-key authentication.
- Process-local rate limiting.
- Environment-based secret configuration.

### Observability

- Prometheus metrics.
- Grafana monitoring dashboard.
- Structured application logs.
- Job execution and retry tracking.
- Health and readiness endpoints.

### Developer Experience

- REST API with interactive Swagger documentation.
- Python SDK.
- Command-line interface.
- Concurrent benchmark utility.
- Automated tests.
- GitHub Actions CI configuration.
- Docker Compose development environment.

## Technology Stack

| Component | Technology |
|---|---|
| Programming language | Python 3.12 |
| Backend framework | FastAPI |
| Database | PostgreSQL 16 |
| Database migrations | Alembic |
| Concurrency control | PostgreSQL row-level locking |
| Containerization | Docker, Docker Compose |
| Monitoring | Prometheus, Grafana |
| Testing | pytest |
| CI configuration | GitHub Actions |
| Developer interfaces | REST API, Python SDK, CLI |

## Local Quickstart

### Prerequisites

- Docker and Docker Compose
- Python 3.12
- Linux-compatible shell or WSL
- OpenSSL

### 1. Clone the repository

```bash
git clone https://github.com/pranithamalasala/flowforge.git
cd flowforge
```

### 2. Configure environment variables

On a fresh checkout, generate a local API key.

Do not overwrite an existing `.env` file.

```bash
umask 077

if [ ! -f .env ]; then
  printf 'FLOWFORGE_API_KEY=%s\nFLOWFORGE_RATE_LIMIT=120\n' "$(openssl rand -hex 32)" > .env
fi
```

Ensure `.env` and `.venv/` are ignored by Git.

### 3. Start the database and API

```bash
docker compose up -d --build db api
```

### 4. Apply database migrations

```bash
docker compose exec api alembic upgrade head
```

### 5. Start workers and monitoring

```bash
docker compose up -d --scale worker=3
```

### 6. Access the services

| Service | Local URL |
|---|---|
| Swagger UI | http://127.0.0.1:8000/docs |
| Health endpoint | http://127.0.0.1:8000/health |
| Readiness endpoint | http://127.0.0.1:8000/ready |
| Prometheus | http://127.0.0.1:9090 |
| Grafana | http://127.0.0.1:3000 |

Grafana's initial default credentials are `admin/admin` on a fresh instance. Change the password before further use.

In Swagger UI, authorize using the API key generated in `.env`.

## API Reference

All `/jobs` routes require the `X-API-Key` header.

An optional `Idempotency-Key` header on submission prevents duplicate job records for the same request.

| Method | Endpoint | Description |
|---|---|---|
| POST | `/jobs` | Submit a background job |
| GET | `/jobs` | List jobs |
| GET | `/jobs/stats` | Retrieve queue statistics |
| GET | `/jobs/{id}` | Retrieve job status and result |
| GET | `/jobs/{id}/attempts` | Retrieve execution attempt history |
| POST | `/jobs/{id}/cancel` | Cancel a waiting job |
| GET | `/jobs/dead-letter/list` | List failed jobs |
| POST | `/jobs/{id}/replay` | Create a new job from a failed job |

Interactive API documentation is available through Swagger UI.

## Python SDK and CLI

Create a Python virtual environment and install dependencies.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

Load environment variables.

```bash
set -a
source .env
set +a
```

Submit a background job.

```bash
python -m flowforge_sdk submit "Hello FlowForge"
```

Inspect queue statistics.

```bash
python -m flowforge_sdk stats
```

Retrieve a specific job using its returned UUID.

```bash
python -m flowforge_sdk get JOB_ID
```

## Reliability Engineering

### Atomic Job Claiming

Multiple workers can poll the same PostgreSQL database concurrently.

`FOR UPDATE SKIP LOCKED` allows workers to skip rows already locked by other transactions, reducing contention during job claiming.

Execution takes place outside the claim transaction.

### Worker Crash Recovery

Workers maintain renewable leases while executing jobs.

If a worker crashes or stops renewing its lease, expired-lease recovery allows the job to become eligible for processing again.

### Fencing Tokens

Fencing tokens protect job state transitions against stale workers attempting to update jobs after losing ownership.

### Idempotency

Clients can provide an idempotency key to prevent duplicate job records when retrying submissions.

Submission idempotency does not guarantee exactly-once execution of external side effects.

### Retry Mechanism

Retryable failures are handled through exponential backoff with jitter.

This reduces immediate repeated execution attempts and helps distribute retry traffic over time.

### Failed Jobs and Replay

Terminally failed jobs remain available for inspection.

Attempt history supports debugging, while the replay endpoint creates a new job from a failed job.

## Observability

FlowForge provides operational visibility through Prometheus, Grafana, structured logs, and job execution history.

Monitoring capabilities include:

- Job state distribution.
- Execution and retry activity.
- Queue statistics.
- Application metrics.
- Health and readiness checks.

Prometheus collects application metrics, while Grafana provides a dashboard for visualization.

## Testing

FlowForge uses pytest to validate backend behavior, reliability mechanisms, worker behavior, and SDK functionality.

Run tests against a disposable development or test database, not production data.

### Backend tests

```bash
docker compose exec api python -m pytest -q
```

### SDK tests

```bash
python -m pytest tests/test_sdk.py -q
```

### Reported Results

| Test category | Passed |
|---|---:|
| Backend tests | 23 |
| SDK tests | 2 |
| Total | 25 |

Backend and SDK tests passed in separate local runs.

GitHub Actions CI is configured. Remote CI results have not yet been independently verified.

## Performance Benchmarking

FlowForge includes a concurrent benchmark utility for evaluating job submission and processing behavior.

### Run a small benchmark

```bash
python -m tools.benchmark --jobs 20 --concurrency 3
```

### Run a larger benchmark

```bash
python -m tools.benchmark --jobs 1000 --concurrency 10
```

### 1,000-Job Local Benchmark

| Metric | Observed result |
|---|---:|
| Requested jobs | 1,000 |
| Accepted submissions | 1,000 |
| Submission concurrency | 10 |
| Submission errors | 0 |
| Total submission duration | 8.05 s |
| Observed completions/sec | 19.67 |
| P50 final-attempt duration | 40.11 ms |
| P95 final-attempt duration | 54.05 ms |
| P99 final-attempt duration | 63.80 ms |
| P50 end-to-end duration | 23.31 s |
| P95 end-to-end duration | 40.81 s |
| P99 end-to-end duration | 42.42 s |

Final-attempt duration and end-to-end duration measure different parts of the job lifecycle. End-to-end duration includes time spent waiting for execution.

### Worker Scaling Smoke Benchmarks

| Workers | Jobs | P95 Submission | Submissions/s | Observed Completions/s |
|---:|---:|---:|---:|---:|
| 1 | 20 | 45.66 ms | 52.41 | 7.24 |
| 3 | 20 | 51.41 ms | 57.29 | 7.32 |
| 5 | 20 | 60.98 ms | 46.97 | 7.44 |

Earlier smoke benchmarks reported 70/70 completed jobs across four runs.

These results demonstrate local execution behavior under the tested workloads. They do not establish linear worker scalability or production throughput.

See [Benchmark Documentation](docs/final-benchmark-results.md) for additional results.

## Engineering Trade-offs

| Design decision | Rationale | Limitation |
|---|---|---|
| PostgreSQL-backed queue | Durable state and transactional job claiming | Database contention under heavy workloads |
| Renewable leases | Recovery from interrupted execution | Expired leases may result in repeated execution |
| Fencing tokens | Protection against stale state updates | Cannot guarantee exactly-once external side effects |
| Independent workers | Flexible execution capacity | Scaling depends on workload and database capacity |
| Process-local rate limiting | Simple request throttling | Limits are not globally coordinated across API replicas |

For additional discussion, see [Design Trade-offs](docs/design-tradeoffs.md).

## Reliability Guarantees and Limitations

- At-least-once execution semantics.
- Exactly-once external side effects are not guaranteed.
- PostgreSQL is a single point of failure in the current local topology.
- Rate limiting is process-local.
- Current handlers are intended for demonstration workloads.
- No production deployment or multi-tenant isolation is claimed.
- Local benchmarks should not be interpreted as production capacity estimates.

## Future Improvements

- Distributed rate limiting.
- PostgreSQL high-availability configuration.
- Multi-tenant job isolation.
- Additional workload-specific benchmarks.
- More comprehensive failure-injection testing.
- Production deployment and operational hardening.

## Documentation

- [System Architecture](docs/architecture.md)
- [Benchmark Results](docs/final-benchmark-results.md)
- [Engineering Design Trade-offs](docs/design-tradeoffs.md)

## Author

**Malasala Jasmita Sri Pranitha**

B.Tech Information Technology | Software Engineering | Backend Development | Distributed Systems

[GitHub](https://github.com/pranithamalasala)
