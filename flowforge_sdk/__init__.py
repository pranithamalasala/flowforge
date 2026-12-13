import httpx

class FlowForge:
    def __init__(self, api_key, base_url='http://127.0.0.1:8000', timeout=10):
        self.client = httpx.Client(base_url=base_url, headers={'X-API-Key': api_key}, timeout=timeout)
    def __enter__(self): return self
    def __exit__(self, *args): self.client.close()
    def request(self, method, path, **kwargs):
        response = self.client.request(method, path, **kwargs)
        response.raise_for_status()
        return response.json()
    def submit(self, payload, job_type='echo', idempotency_key=None, **options):
        headers = {'Idempotency-Key': idempotency_key} if idempotency_key else {}
        return self.request('POST', '/jobs', json={'job_type':job_type,'payload':payload,**options}, headers=headers)
    def get(self, job_id): return self.request('GET', f'/jobs/{job_id}')
    def stats(self): return self.request('GET', '/jobs/stats')
    def cancel(self, job_id): return self.request('POST', f'/jobs/{job_id}/cancel')
    def attempts(self, job_id): return self.request('GET', f'/jobs/{job_id}/attempts')

    def batch_status(self, job_ids):
        return self.request(
            'POST',
            '/jobs/batch-status',
            json={'job_ids': [str(j) for j in job_ids]}
        )

    def batch_timing(self, job_ids):
        return self.request("POST", "/jobs/batch-timing", json={"job_ids": [str(j) for j in job_ids]})
