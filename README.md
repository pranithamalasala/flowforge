
# FlowForge

A distributed background job processing platform built with Python, FastAPI, PostgreSQL, and Redis.

## Problem

Long-running tasks should not block HTTP requests.

FlowForge will allow applications to submit jobs, process them asynchronously, and monitor their execution.

## Planned Features

- REST API for job submission and status tracking
- Durable job storage using PostgreSQL
- Multiple background workers
- Atomic job claiming
- Automatic retries with exponential backoff
- Worker crash recovery using leases
- Idempotent job submission
- Logging, metrics, and monitoring
- Automated testing and CI/CD

## Tech Stack

- Python 3.12
- FastAPI
- PostgreSQL
- Redis
- SQLAlchemy
- Docker
- pytest
- GitHub Actions

## Job Lifecycle

PENDING -> RUNNING -> COMPLETED

If execution fails:

RUNNING -> RETRY_SCHEDULED -> PENDING

After the retry limit:

RUNNING -> FAILED

## Engineering Goals

- At-least-once job execution
- Safe concurrent job claiming
- Recovery after worker crashes
- Measurable throughput and latency
- Reliable automated testing

## Status

Planning phase. Implementation has not started.

## License

MIT
