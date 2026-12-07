from time import perf_counter
from fastapi import Response
from prometheus_client import Counter, Histogram, CollectorRegistry, generate_latest, CONTENT_TYPE_LATEST, REGISTRY
from prometheus_client.core import GaugeMetricFamily
from sqlalchemy import text
from app.database import engine

REQUESTS = Counter('flowforge_http_requests', 'HTTP requests', ['method', 'route', 'status'])
LATENCY = Histogram('flowforge_http_request_duration_seconds', 'HTTP request duration', ['method', 'route'])

async def observe(request, call_next):
    start = perf_counter()
    status = 500
    try:
        response = await call_next(request)
        status = response.status_code
        return response
    finally:
        route = getattr(request.scope.get('route'), 'path', 'unmatched')
        if route != '/metrics':
            REQUESTS.labels(request.method, route, str(status)).inc()
            LATENCY.labels(request.method, route).observe(perf_counter() - start)

class QueueCollector:
    def collect(self):
        jobs = GaugeMetricFamily('flowforge_jobs', 'Current jobs by status', labels=['status'])
        attempts = GaugeMetricFamily('flowforge_finished_attempts', 'Retained finished attempts by outcome', labels=['outcome'])
        with engine.connect() as conn:
            counts = dict(conn.execute(text('SELECT status, count(*) FROM jobs GROUP BY status')).all())
            outcomes = dict(conn.execute(text("SELECT CASE WHEN error IS NULL THEN 'success' ELSE 'error' END, count(*) FROM job_attempts WHERE finished_at IS NOT NULL GROUP BY 1")).all())
        for status in ('PENDING','RUNNING','RETRY_WAIT','COMPLETED','FAILED','CANCELLED'):
            jobs.add_metric([status], counts.get(status, 0))
        for outcome in ('success','error'):
            attempts.add_metric([outcome], outcomes.get(outcome, 0))
        yield jobs
        yield attempts

def metrics():
    registry = CollectorRegistry()
    registry.register(QueueCollector())
    return Response(generate_latest(REGISTRY) + generate_latest(registry), media_type=CONTENT_TYPE_LATEST)
