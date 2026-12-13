import json, os, subprocess, time, uuid
from pathlib import Path
import httpx
from flowforge_sdk import FlowForge

def compose(*args):
    return subprocess.check_output(['docker','compose',*args], text=True).strip()

def wait(fn, timeout=180):
    start=time.monotonic()
    while time.monotonic()-start < timeout:
        try:
            value=fn()
            if value: return value
        except httpx.HTTPError:
            pass
        time.sleep(2)
    raise TimeoutError('Condition not reached')

def main():
    if os.getenv('FLOWFORGE_FAILURE_LAB') != 'local-only':
        raise SystemExit('Set FLOWFORGE_FAILURE_LAB=local-only on an idle local stack')
    report={}
    path=Path('benchmarks/day19/recovery.json')
    path.parent.mkdir(parents=True,exist_ok=True)
    with FlowForge(os.environ['FLOWFORGE_API_KEY']) as api:
        def submit(payload, **kw):
            return api.submit(payload,idempotency_key=uuid.uuid4().hex,**kw)['id']
        def status(j,s):
            row=api.get(j)
            return row if row['status']==s else None
        def record(name,j,start):
            report[name]={'job':api.get(j),'attempts':api.attempts(j),'elapsed_seconds':time.monotonic()-start}
            path.write_text(json.dumps(report,indent=2)+'\n')
        try:
            counts=api.stats()
            assert not any(counts.get(s,0) for s in ('PENDING','RUNNING','RETRY_WAIT')), 'Queue must be idle'
            compose('up','-d','--no-deps','--scale','worker=1','worker')
            j=submit({'delay_seconds':40},max_attempts=3)
            wait(lambda:status(j,'RUNNING'))
            start=time.monotonic()
            compose('kill','-s','SIGKILL','worker')
            compose('up','-d','--no-deps','worker')
            wait(lambda:status(j,'COMPLETED'))
            history=api.attempts(j)
            assert len(history)>=2 and history[0]['error']=='Lease expired' and history[-1]['error'] is None
            record('worker_crash',j,start)
            start=time.monotonic()
            j=submit({'delay_seconds':40})
            wait(lambda:status(j,'COMPLETED'))
            assert len(api.attempts(j))==1
            record('heartbeat',j,start)
            start=time.monotonic()
            j=submit({'simulate_failure':True},max_attempts=3)
            wait(lambda:status(j,'FAILED'))
            assert len(api.attempts(j))==3
            record('retry_exhaustion',j,start)
            assert any(x['id']==j for x in api.request('GET','/jobs/dead-letter/list',params={'limit':100}))
            start=time.monotonic()
            replay=api.request('POST',f'/jobs/{j}/replay')['id']
            assert replay!=j
            wait(lambda:status(replay,'FAILED'))
            record('dead_letter_replay',replay,start)
            key=uuid.uuid4().hex
            start=time.monotonic()
            a=api.submit({'message':'duplicate'},idempotency_key=key)
            b=api.submit({'message':'duplicate'},idempotency_key=key)
            assert a['id']==b['id']
            wait(lambda:status(a['id'],'COMPLETED'))
            assert len(api.attempts(a['id']))==1
            record('idempotency',a['id'],start)
            j=submit({'delay_seconds':40},max_attempts=3)
            wait(lambda:status(j,'RUNNING'))
            start=time.monotonic()
            compose('restart','db')
            wait(lambda:status(j,'COMPLETED'))
            record('database_restart',j,start)
            print(json.dumps(report,indent=2))
        finally:
            compose('up','-d','db')
            compose('up','-d','--no-deps','--scale','worker=5','worker')

if __name__=='__main__': main()
