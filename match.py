"""Run two independently hosted local models via llama.cpp's native endpoints."""
from src.host_policy import studio_host_allowed
import argparse
import json
import socket
import subprocess
import time
from contextlib import ExitStack, contextmanager
from pathlib import Path
from urllib.request import Request, build_opener, ProxyHandler
from urllib.error import URLError

from sim import ROOT, ACTION_SCHEMA, config, prompt, run, safe_action, validate, verify, write

OPEN=build_opener(ProxyHandler({}))
MODELS={'a':('qwen2.5','Qwen2.5 3B Instruct'), 'b':('llama3.2','Llama 3.2 3B Instruct')}
SEED=71


def fetch(base,path,data=None,timeout=120):
    req=Request(base+path,data=None if data is None else json.dumps(data).encode(),
                headers={'Content-Type':'application/json'})
    with OPEN.open(req,timeout=timeout) as response:
        return json.load(response)


@contextmanager
def server(m):
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0))
        port=sock.getsockname()[1]
    path=ROOT/'models'/f'{m}.gguf'
    if not path.exists(): raise FileNotFoundError(path)
    base=f'http://127.0.0.1:{port}'
    with open(ROOT/'models'/f'{m}-server.log','w') as log:
        p=subprocess.Popen(['llama-server','-m',str(path),'--host','127.0.0.1','--port',str(port),
                            '-ngl','99','-c','4096','-np','1','--no-webui'],stdout=log,stderr=log)
        try:
            for _ in range(160):
                if p.poll() is not None: raise RuntimeError(f'{m} server exited; check its log')
                try:
                    if fetch(base,'/health',timeout=1).get('status')=='ok':
                        break
                except (URLError,TimeoutError): pass
                time.sleep(.25)
            else: raise RuntimeError(f'{m} server did not become ready')
            yield base
        finally:
            if p.poll() is None:
                p.terminate()
                try: p.wait(timeout=8)
                except subprocess.TimeoutExpired:
                    p.kill();p.wait()


def policy(base,label):
    def act(o):
        attempts=[]; error=None
        for attempt in range(1,4):
            inp=prompt(o)
            if error:
                inp+=f'\nValidation feedback from your prior response: {error}. Return a fresh legal choice. Worker counts MUST sum to {o["own"]["labor"]}.'
            record={'input':inp,'seed':SEED+attempt-1}
            try:
                rendered=fetch(base,'/apply-template',{'messages':[{'role':'user','content':inp}]})['prompt']
                result=fetch(base,'/completion',{'prompt':rendered,'json_schema':ACTION_SCHEMA,
                    'stream':False,'n_predict':256,'temperature':0.25,'seed':record['seed'],'cache_prompt':False})
                record['rendered_prompt']=rendered; record['output']=result['content']
                action=validate(json.loads(result['content']),o)
            except (ValueError,TypeError,KeyError,URLError,TimeoutError) as exc:
                error=str(exc)[:300]; record['error']=error; attempts.append(record)
            else:
                attempts.append(record)
                print(f'{label} turn {o["turn"]}: accepted on attempt {attempt}',flush=True)
                return {'source':'model','action':action,'attempts':attempts}
        print(f'{label} turn {o["turn"]}: engine fallback',flush=True)
        return {'source':'fallback','action':safe_action(o),'attempts':attempts}
    return act


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--scenario',default=ROOT/'scenario.json')
    p.add_argument('--output',default=ROOT/'replays'/'local-models.json')
    p.add_argument('--swap',action='store_true')
    args=p.parse_args()
    c=config(args.scenario)
    models=( {'a':MODELS['b'],'b':MODELS['a']} if args.swap else MODELS )
    labels={s:entry[1] for s,entry in models.items()}
    digests={}
    for s,(m,_) in models.items():
        manifest=json.loads((ROOT/'models'/f'{m}-manifest.json').read_text())
        digests[s]=next(x['digest'] for x in manifest['layers'] if x['mediaType'].endswith('.model'))
    runtime={'machine':socket.gethostname(),'backend':'llama.cpp, local only','weight_digests':digests,
             'temperature':.25,'seed_base':SEED,'attempt_limit':3,'token_limit':256}
    if not studio_host_allowed(runtime['machine']): raise RuntimeError('Use the verified Mac Studio')
    with ExitStack() as stack:
        adapters={s:policy(stack.enter_context(server(m)),labels[s]) for s,(m,_) in models.items()}
        replay=run(c,adapters,labels,'local-models',runtime)
        verify(replay);write(replay,args.output)
    sources=[d['source'] for t in replay['turns'] for d in t['decisions'].values()]
    print(f'Verified {len(replay["turns"])} turns; {sources.count("model")} model actions, {sources.count("fallback")} fallbacks.')
    print(replay['replay_sha256'])

if __name__=='__main__': main()
