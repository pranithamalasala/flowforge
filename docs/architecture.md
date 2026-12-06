# FlowForge architecture — v0.1 proposal

Client -> FastAPI -> PostgreSQL <- Worker processes (planned)

PostgreSQL is the durable source of truth. Redis is deferred until a measured need arises.

## Planned lifecycle
PENDING -> RUNNING -> COMPLETED
RUNNING -> RETRY_WAIT -> PENDING (retryable failure with attempts remaining)
RUNNING -> FAILED (terminal failure or attempts exhausted)
Expired leases follow the same retry or failure rules.

## Proposed schema (not implemented yet)
Jobs: UUID id, job_type, JSONB payload, status, attempt_count, max_attempts,
available_at, lease_expires_at, lease_token, created_at, updated_at, result, last_error.
Attempts: job_id, attempt_number, worker_id, started_at, finished_at, outcome, error.
Use timezone-aware timestamps, status constraints, a foreign key, and unique (job_id, attempt_number).
Index eligible jobs by availability and expired running jobs by lease expiry.

## Reliability contract
Claim jobs atomically with short transactions and FOR UPDATE SKIP LOCKED.
Execute outside the claim transaction. Use lease tokens to fence stale completion updates.
At-least-once execution, not exactly-once side effects. Handlers must be idempotent.
Only registered, trusted job types will be accepted.

## Current milestone
Health and readiness endpoints, local PostgreSQL, container setup and smoke tests.
No job submission or worker implementation yet. Local development credentials only;
production authentication, secrets and deployment are future milestones.
