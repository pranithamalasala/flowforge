import argparse, json, os
from . import FlowForge

def main():
    p=argparse.ArgumentParser(); p.add_argument('--url',default='http://127.0.0.1:8000')
    sub=p.add_subparsers(dest='command',required=True)
    sub.add_parser('stats'); s=sub.add_parser('submit'); s.add_argument('message')
    for name in ('get','cancel','attempts'): sub.add_parser(name).add_argument('id')
    a=p.parse_args(); key=os.environ.get('FLOWFORGE_API_KEY')
    if not key: p.error('Set FLOWFORGE_API_KEY first')
    with FlowForge(key,a.url) as api:
        result=api.submit({'message':a.message}) if a.command=='submit' else api.stats() if a.command=='stats' else getattr(api,a.command)(a.id)
        print(json.dumps(result,indent=2))
if __name__=='__main__': main()
