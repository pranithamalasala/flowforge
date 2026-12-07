import httpx
from flowforge_sdk import FlowForge

def test_sdk_submit():
    def handler(request):
        assert request.headers['X-API-Key']=='test'
        assert request.headers['Idempotency-Key']=='unique'
        assert request.url.path=='/jobs'
        return httpx.Response(201,json={'id':'abc'})
    with FlowForge('test') as api:
        api.client.close()
        api.client=httpx.Client(base_url='http://test',headers={'X-API-Key':'test'},transport=httpx.MockTransport(handler))
        assert api.submit({'message':'hi'},idempotency_key='unique')['id']=='abc'

def test_percentile():
    from tools.benchmark import percentile
    assert percentile([1,2,3,4],.95)==4
    assert percentile([], .5) is None
