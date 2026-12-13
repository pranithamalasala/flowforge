import json
import uuid
import httpx

from flowforge_sdk import FlowForge


def test_sdk_submit():

    def handler(request):
        assert request.headers['X-API-Key'] == 'test'
        assert request.headers['Idempotency-Key'] == 'unique'
        assert request.url.path == '/jobs'

        return httpx.Response(
            201,
            json={'id': 'abc'}
        )

    with FlowForge('test') as api:
        api.client.close()

        api.client = httpx.Client(
            base_url='http://test',
            headers={'X-API-Key': 'test'},
            transport=httpx.MockTransport(handler)
        )

        assert api.submit(
            {'message': 'hi'},
            idempotency_key='unique'
        )['id'] == 'abc'


def test_percentile():
    from tools.benchmark import percentile

    assert percentile([1, 2, 3, 4], .95) == 4
    assert percentile([], .5) is None


# NEW SDK BATCH STATUS TEST

def test_sdk_batch_status():

    job_id = str(uuid.uuid4())

    def handler(request):

        assert request.method == 'POST'
        assert request.url.path == '/jobs/batch-status'
        assert request.headers['X-API-Key'] == 'test'

        body = json.loads(request.content)

        assert body == {
            'job_ids': [job_id]
        }

        return httpx.Response(
            200,
            json={
                'statuses': {
                    job_id: 'COMPLETED'
                }
            }
        )

    with FlowForge('test') as api:

        api.client.close()

        api.client = httpx.Client(
            base_url='http://test',
            headers={'X-API-Key': 'test'},
            transport=httpx.MockTransport(handler)
        )

        result = api.batch_status([job_id])

        assert result['statuses'][job_id] == 'COMPLETED'


def test_sdk_batch_timing():
    job_id = str(uuid.uuid4())
    def handler(request):
        assert request.method == 'POST'
        assert request.url.path == '/jobs/batch-timing'
        assert json.loads(request.content) == {'job_ids': [job_id]}
        return httpx.Response(200, json={'timings': {}})
    with FlowForge('test') as api:
        api.client.close()
        api.client = httpx.Client(base_url='http://test', transport=httpx.MockTransport(handler))
        assert api.batch_timing([job_id]) == {'timings': {}}


def test_timing_summary():
    from tools.benchmark import timing_summary
    result = timing_summary({'a': {'created_at': '2026-01-01T00:00:00+00:00',
        'first_started_at': '2026-01-01T00:00:01+00:00',
        'final_started_at': '2026-01-01T00:00:02+00:00',
        'finished_at': '2026-01-01T00:00:03+00:00'}})
    assert result['queue_wait_ms']['p50'] == 1000
    assert result['final_attempt_ms']['p95'] == 1000
    assert result['end_to_end_ms']['p99'] == 3000
    assert result['db_completed_per_second'] == 1/3
    assert timing_summary({})['samples'] == 0
