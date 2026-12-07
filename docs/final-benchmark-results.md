# Local benchmark results — December 7, 2026

Reported from the developer's WSL/Docker terminal. All runs used concurrency 3 and the benchmark's default lightweight echo payload. Hardware and resource utilization were not recorded.

| Workers | Requested / completed | Submission seconds | Accepted/s | P50 ms | P95 ms | P99 ms | Total seconds | Observed completed/s |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 3 | 10/10 | 0.9501 | 10.52 | 44.08 | 810.51 | 810.51 | 3.1949 | 3.13 |
| 1 | 20/20 | 0.3816 | 52.41 | 32.91 | 45.66 | 60.82 | 2.7606 | 7.24 |
| 3 | 20/20 | 0.3491 | 57.29 | 36.92 | 51.41 | 53.86 | 2.7336 | 7.32 |
| 5 | 20/20 | 0.4258 | 46.97 | 44.38 | 60.98 | 62.38 | 2.6891 | 7.44 |

All four runs reported zero submission errors, failed/cancelled jobs, unresolved jobs and polling errors. This is 70 completed jobs in total. The 20-job comparison shows approximately 2.7% higher observed completion throughput with five versus one worker, not linear scaling.

The benchmark measures client-side successful submission latency using nearest-rank percentiles. Completion throughput divides completed jobs by wall time including submission and status polling. Polling sleeps two seconds between unfinished sweeps, so it can dominate lightweight jobs. The 10-job P95 and P99 both select the maximum observation. The initial run's high tail latency has not been diagnosed.

For replication, scale workers with `docker compose up -d --scale worker=1` (then 3 and 5), wait for startup, run `python -m tools.benchmark --jobs 20 --concurrency 3`, and allow at least 60 seconds between runs to avoid rate-limit interference. Future tests should repeat runs, warm up, use controlled nonzero handler delays, record resource usage and measure server-side completion timestamps. No production capacity claim is supported.
