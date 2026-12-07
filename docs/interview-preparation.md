# Interview preparation (personal study notes)

## Resume bullets — use only if you can explain the implementation

- Built a PostgreSQL-backed distributed job processing prototype using FastAPI and Docker, implementing concurrent job claims, priority scheduling, renewable leases, retries and dead-letter replay.
- Added idempotent submission, API-key authentication, a Python SDK/CLI and Prometheus/Grafana monitoring; validated 25 automated tests across two local suites.
- Benchmarked 1, 3 and 5 worker configurations, completing 70/70 jobs across four local runs with peak observed submission throughput of 57.29 jobs/s.

## Questions to practice without AI

1. Why PostgreSQL rather than Redis? Explain durable state and transactions, then discuss polling cost.
2. Can two workers claim the same row simultaneously? Trace the row lock and commit in `claim()`.
3. What if a worker crashes after claiming? Trace lease expiry, `recover()` and retry budget.
4. What if a stale worker finishes after recovery? Explain the token and expiry checks in `finish()`.
5. Why is execution at least once rather than exactly once? Describe a crash after an external side effect but before completion commit.
6. What if two clients submit the same idempotency key? Explain the unique constraint, conflict handling and request hash; different content returns 409.
7. Why did five workers not achieve five times the throughput? Discuss the two-second benchmark polling interval and lightweight workload; distinguish hypotheses from measurements.
8. How does cancellation race with claiming? Both use row locks; cancellation is restricted to waiting jobs.
9. What does the heartbeat do? It renews the lease every five seconds while the handler runs; it does not guarantee the handler stops if renewal fails.
10. What would you change for production? Explain shared rate limiting, tenant isolation, secret management, HA, retention and controlled performance testing.

## Independent practice

Reimplement the claim query, retry transition and idempotent submission from a blank file. Draw the lifecycle from memory. Demonstrate a failed job, replay, scheduled job and lease recovery locally using disposable data. Explain each test's assertion. Verify the latest GitHub Actions run before claiming CI passes.
