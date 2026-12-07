# Design decisions and limitations

| Decision | Benefit | Trade-off |
|---|---|---|
| PostgreSQL queue | Durable transactional state and fewer dependencies | Polling and database contention; single database failure domain |
| SKIP LOCKED | Concurrent claims without waiting on locked candidates | Strict global FIFO is not guaranteed |
| Renewable leases | Recovery after worker crashes | Duplicate execution remains possible |
| Lease token fencing | Reject stale completion writes | Does not fence external systems |
| Retry with jitter | Reduces synchronized retries | Permanent errors also consume retry budget |
| Shared API key | Simple local authentication | No tenant isolation, per-user authorization or key rotation workflow |
| Process-local rate limit | Simple request protection | Not shared across API replicas |
| Database-backed metrics | Aggregate queue visibility | Scrapes query the database; retained-attempt gauge is not a true monotonic counter |

Additional limitations: demo handlers, no hard cancellation of running work, replay requests can create multiple new jobs, no retention policy or production backup/failover setup, no verified cloud deployment. Local database credentials are development-only. Health, readiness and metrics are not protected by the jobs router's API key. Production deployment requires TLS, secret management, restricted metrics access and operational hardening.

Future work: controlled load testing, handler-level idempotency, retention, distributed rate limiting, tenant authorization, graceful shutdown and production deployment with backups and alerting.
