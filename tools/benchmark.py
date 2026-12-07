import argparse, json, math, os, time, uuid
from concurrent.futures import ThreadPoolExecutor
from flowforge_sdk import FlowForge
import httpx

def percentile(values,p):
    return sorted(values)[max(0,math.ceil(len(values)*p)-1)] if values else None

def main():
    p=argparse.ArgumentParser(); p.add_argument('--jobs',type=int,default=20); p.add_argument('--concurrency',type=int,default=4); p.add_argument('--timeout',type=float,default=60); p.add_argument('--url',default='http://127.0.0.1:8000'); a=p.parse_args()
    if not 1<=a.jobs<=1000 or not 1<=a.concurrency<=32 or a.timeout<=0: p.error('Invalid benchmark bounds')
    key=os.environ.get('FLOWFORGE_API_KEY'); run=uuid.uuid4().hex
    if not key: p.error('Set FLOWFORGE_API_KEY first')
    start=time.monotonic()
    with FlowForge(key,a.url) as api:
        def submit(i):
            t=time.monotonic()
            try: return api.submit({'message':f'benchmark-{run}-{i}'},idempotency_key=f'{run}-{i}'),(time.monotonic()-t)*1000,None
            except httpx.HTTPError as e: return None,None,str(e)
        with ThreadPoolExecutor(max_workers=a.concurrency) as pool: results=list(pool.map(submit,range(a.jobs)))
        submission_seconds=time.monotonic()-start
        pending={r[0]['id'] for r in results if r[0]}; accepted=len(pending); completed=failed=0; poll_errors=0
        deadline=time.monotonic()+a.timeout
        while pending and time.monotonic()<deadline:
            for job_id in list(pending):
                if time.monotonic()>=deadline: break
                try: status=api.get(job_id)['status']
                except httpx.HTTPError: poll_errors+=1; continue
                if status in ('COMPLETED','FAILED','CANCELLED'):
                    pending.remove(job_id); completed+=status=='COMPLETED'; failed+=status!='COMPLETED'
            if pending: time.sleep(2)
    elapsed=time.monotonic()-start; latencies=[r[1] for r in results if r[1] is not None]
    print(json.dumps({'requested':a.jobs,'accepted':accepted,'submission_errors':[r[2] for r in results if r[2]],'submission_seconds':submission_seconds,'accepted_per_second':accepted/submission_seconds,'submission_latency_ms':{f'p{int(p*100)}':percentile(latencies,p) for p in (.5,.95,.99)},'completed':completed,'failed_or_cancelled':failed,'unresolved':len(pending),'poll_errors':poll_errors,'elapsed_seconds':elapsed,'observed_completed_per_second':completed/elapsed},indent=2))
if __name__=='__main__': main()
