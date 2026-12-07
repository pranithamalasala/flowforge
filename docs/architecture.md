# FlowForge architecture — implemented local prototype

```mermaid
stateDiagram-v2
    [*] --> PENDING
    PENDING --> RUNNING: eligible claim
    RETRY_WAIT --> RUNNING: backoff elapsed
    RUNNING --> COMPLETED: valid lease and success
    RUNNING --> RETRY_WAIT: error or expired lease, attempts remain
    RUNNING --> FAILED: attempts exhausted
    PENDING --> CANCELLED
    RETRY_WAIT --> CANCELLED
    FAILED --> [*]
    COMPLETED --> [*]
    CANCELLED --> [*]
```

Replay creates a separate PENDING job; the original FAILED record remains unchanged.

```mermaid
sequenceDiagram
    participant C as Client
    participant A as API
    participant D as PostgreSQL
    participant W as Worker
    C->>A: POST /jobs
    A->>D: Insert with optional idempotency key
    D-->>A: Job record
    A-->>C: Job UUID
    W->>D: Lock eligible row, set lease and attempt
    D-->>W: Commit claim
    Note over W: Execute outside transaction
    W->>D: Renew lease every 5 seconds while running
    W->>D: Validate token and lease, commit outcome
    C->>A: GET /jobs/id
    A->>D: Read state
    A-->>C: Status and result
```

## Source map

- `app/jobs.py`: submission validation, request hash, conflict handling, queries, cancellation and replay.
- `app/models.py` and `migrations/`: durable jobs and attempt records.
- `app/worker.py`: claim, execute, renew, finish, recover. Claims order by descending priority, then availability and UUID. Each worker runs one handler at a time; idle polling is 0.5 seconds. Lease duration is 30 seconds. Recovery processes up to 100 expired jobs per iteration.
- `app/security.py`: constant-time API key comparison and locked process-local fixed-window rate limit.
- `app/metrics.py`: HTTP counter/histogram and database-backed status and finished-attempt gauges.
- `flowforge_sdk/`: HTTP client and CLI; `tools/benchmark.py`: concurrent submission and polling.

Retries transition directly from RETRY_WAIT to RUNNING when eligible. Backoff is min(60, 2**attempts) seconds multiplied by random jitter between 0.8 and 1.0. Fencing protects database completion, not external side effects.
