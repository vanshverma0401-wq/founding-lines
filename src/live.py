"""Four independent local policy seats, append-safe by completed turn."""
from host_policy import studio_host_allowed
import argparse
from contextlib import ExitStack, contextmanager
from datetime import datetime, timezone
import fcntl
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import socket
from urllib.error import URLError
import sys
import time

ROOT=Path(__file__).resolve().parent
BASE=ROOT.parent
sys.path.append(str(BASE))
from match import fetch
import engine
import politics
from orders import OrderTargetError, interpret, model_grammar

IDS=('a','b','c','d')
MODELS={
 'a':('qwen2.5','Qwen2.5 3B Instruct',1701),
 'b':('llama3.2','Llama 3.2 3B Instruct',2711),
 'c':('llama3.2','Llama 3.2 3B Instruct',3727),
 'd':('qwen2.5','Qwen2.5 3B Instruct',4733),
}
TEMPERATURE=.25
MAX_TOKENS=256
ATTEMPT_LIMIT=3
CONTEXT_TOKENS=16384

class TimeCap(Exception):
    pass


@contextmanager
def server(model, logs, *, weight_path=None, native_binary=None):
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0)); port=sock.getsockname()[1]
    base=f'http://127.0.0.1:{port}'
    logs.mkdir(exist_ok=True,parents=True)
    logfile=logs/f'{model}-{time.time_ns()}.log'
    with open(logfile,'w') as log:
        proc=subprocess.Popen([str(native_binary or 'llama-server'),'-m',
                               str(weight_path if weight_path is not None else BASE/'models'/f'{model}.gguf'),
                               '--host','127.0.0.1',
                               '--port',str(port),'-ngl','99','-c',str(CONTEXT_TOKENS),'-np','1','--no-webui'],
                              stdout=log,stderr=log)
        try:
            for _ in range(180):
                if proc.poll() is not None: raise RuntimeError(f'{model} server exited; see {logfile.name}')
                try:
                    if fetch(base,'/health',timeout=1).get('status')=='ok': break
                except (URLError, TimeoutError): pass
                time.sleep(.25)
            else: raise RuntimeError(f'{model} server failed readiness checks')
            yield base
        finally:
            if proc.poll() is None:
                proc.terminate()
                try: proc.wait(timeout=8)
                except subprocess.TimeoutExpired: proc.kill();proc.wait()


def utc():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def sha(p):
    h=sha256()
    with open(p,'rb') as f:
        for chunk in iter(lambda:f.read(8<<20),b''): h.update(chunk)
    return h.hexdigest()


def atomic(obj,path):
    path.parent.mkdir(exist_ok=True,parents=True)
    temp=path.with_suffix(path.suffix+'.tmp')
    with open(temp,'w') as fp:
        json.dump(obj,fp,ensure_ascii=False,indent=2,sort_keys=True)
        fp.write('\n');fp.flush()
    temp.replace(path)


@contextmanager
def exclusive(path):
    lock=path.with_suffix('.lock')
    lock.parent.mkdir(exist_ok=True,parents=True)
    with open(lock,'a') as f:
        try: fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError: raise RuntimeError('A live runner already owns this output')
        yield


def inference_controls(obs):
    if obs.get('order_targets_version'):
        return {'grammar':model_grammar(obs,engine.allowed_orders(obs))}
    return {'json_schema':engine.action_schema(obs)}


def founding_retry_note(obs,error):
    import founding_choice
    return founding_choice.retry_note(obs,error)


def choose(base,label,seed,obs,deadline):
    controls=inference_controls(obs)
    original=engine.prompt(obs)
    tries=[]; last=None
    for retry in range(ATTEMPT_LIMIT):
        def left():
            remaining=deadline-time.monotonic()
            if remaining<=1: raise TimeCap('Reached run time cap')
            return min(50,max(1,remaining))
        note=founding_retry_note(obs,last) if last and 'founding_choice' in obs else ''
        body=original+(f'\nPrevious order was invalid: {last}.{note} Return a fresh legal order.' if last else '')
        trace={'input':body,'prompt':body,'seed':seed+retry,'model':label,'interface_sha256':engine.digest(controls)}
        # Runtime failures end the current uncommitted round. No substitute orders.
        rendered=fetch(base,'/apply-template',{'messages':[{'role':'user','content':body}]},timeout=left())['prompt']
        result=fetch(base,'/completion',{'prompt':rendered,**controls,'stream':False,
            'n_predict':MAX_TOKENS,'seed':trace['seed'],'temperature':TEMPERATURE,'cache_prompt':False},timeout=left())
        trace.update(rendered_prompt=rendered,output=result['content'])
        trace['timings']=result.get('timings')
        try:
            raw=engine.validate(json.loads(result['content']),obs)
            act=interpret(raw,obs) if obs.get('order_targets_version') else raw
        except (ValueError,TypeError,KeyError) as e:
            last=str(e)[:300];trace['error']=last
            trace['error_kind']='target' if isinstance(e,OrderTargetError) else 'schema'
            tries.append(trace)
        else:
            tries.append(trace)
            return {'source':'model','action':act,'raw_action':raw,'attempts':tries}
    return {'source':'fallback','action':engine.fallback(obs),'attempts':tries}


def governed_decisions(state,observations,assignments,urls,deadline,i):
    # An inactive charter is represented without touching a provider or pasting an order.
    return {s:(choose(urls[m],label,base+17*i,observations[s],deadline) if politics.is_active(state,s)
               else politics.inactive_decision(observations[s])) for s,(m,label,base) in assignments.items()}


FOUNDING_SEED_STEP=7919


def founding_decisions(c,f,assignments,urls,deadline):
    """Seats still choosing a home decide through the same model call as a season."""
    import founding_choice
    k=f['round']+1
    return {s:choose(urls[assignments[s][0]],assignments[s][1],assignments[s][2]+FOUNDING_SEED_STEP*k,
                     founding_choice.observe(c,f,s),deadline) for s in founding_choice.waiting(f)}


def opening(c,saved,records):
    """Config and state to continue from; the state is None while a founding choice is unfinished."""
    if 'founding_choice' not in c:return c,engine.resume(c,records)
    import founding_choice
    rounds=saved.setdefault('founding',[])
    if not founding_choice.resume(c,rounds)['complete']:
        if records:raise ValueError('Seasons are recorded before the founding choice finished')
        return c,None
    game=engine.found(c,rounds)
    return game,engine.resume(game,records)


def run_founding(c,rounds,decide,persist,deadline=None):
    """Replay recorded founding rounds, play the rest one committed round at a time, return the settled config."""
    import founding_choice
    f=founding_choice.resume(c,rounds)
    while not f['complete']:
        if deadline is not None and time.monotonic()>=deadline:raise TimeCap()
        row=founding_choice.record(c,f,decide(f))
        rounds.append(row);f=row['after'];persist()
        print(f"Founding round {row['round']}: settled={sorted(f['settled'])}, conflicts={len(row['resolution']['conflicts'])}, "
              f"fallbacks={sum(d['source']=='fallback' for d in row['decisions'].values())}",flush=True)
    return engine.found(c,rounds)


def pins(config_file, planned, assignments=None, roster=None):
    assignments=MODELS if assignments is None else assignments
    model_ids={}
    for _,(model,_,_) in assignments.items():
        if roster is None:
            manifest=json.loads((BASE/'models'/f'{model}-manifest.json').read_text())
            claimed=next(x['digest'] for x in manifest['layers'] if x['mediaType'].endswith('.model'))
        else:
            claimed='sha256:'+roster[model]['sha256']
        actual='sha256:'+sha(BASE/'models'/f'{model}.gguf')
        if actual!=claimed: raise ValueError(f'Weights changed: {model}')
        model_ids[model]=actual
    return {'machine':socket.gethostname(),'backend':'llama.cpp native local (Metal)','api_spend_usd':0,
      'llama_version':subprocess.check_output(['llama-server','--version'],stderr=subprocess.STDOUT,text=True).splitlines()[0],
      'assignments':{s:{'id':m+':3b' if roster is None else roster[m]['snapshot'],'name':l,'seed_base':b,'weights_sha256':model_ids[m]} for s,(m,l,b) in assignments.items()},
      'engine_sha256':sha(ROOT/'engine.py'),'runner_sha256':sha(Path(__file__)),'scenario_file_sha256':sha(config_file),'transport_source_sha256':sha(BASE/'match.py'),
      'rules_source_pins':{x.name:sha(x) for x in sorted(ROOT.glob('*.py')) if x.name not in ('engine.py','live.py')},
      'temperature':TEMPERATURE,'context_tokens':CONTEXT_TOKENS,'max_tokens':MAX_TOKENS,'attempt_limit':ATTEMPT_LIMIT,'planned_turns':planned}


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--turns',type=int,required=True)
    p.add_argument('--output',required=True,type=Path)
    p.add_argument('--scenario',default=ROOT/'scenario.json',type=Path)
    p.add_argument('--wall-seconds',type=int,default=1200)
    p.add_argument('--resume',action='store_true')
    p.add_argument('--rotation',type=int,choices=range(4),default=0,help='Rotate the chosen snapshots across seats; the default pair is not a four-model study')
    p.add_argument('--seat-plan',type=Path,help='Assign installed local models to seats (or use relay.py if any manual providers)')
    p.add_argument('--model-roster',type=Path,help='Explicit roster of four already authorized local weight files, checksummed; never fetched')
    p.add_argument('--parent-replay',type=Path,help='Reuse the canonical committed prefix of the parent recorded by a scenario fork')
    p.add_argument('--stop-after-turns',type=int,help='Save a partial run at this turn to exercise restart')
    args=p.parse_args()
    if not 1<=args.turns<=100: p.error('turns must be between 1 and 100')
    if not studio_host_allowed(): p.error('Use Mac Studio')
    wall=time.monotonic(); deadline=wall+args.wall_seconds
    roster=None
    if args.seat_plan and (args.rotation or args.model_roster):
        p.error('Use either explicit seat assignment or the rotation/roster study')
    if args.seat_plan:
        from seat_plan import load
        plan=load(args.seat_plan)
        if any(v['mode']!='local' for v in plan['seats'].values()):
            p.error('Use relay.py for assignments that include ChatGPT or Claude by manual relay')
        model_labels={m:l for m,l,_ in MODELS.values()}
        models=[(v['model'],model_labels[v['model']]) for v in plan['seats'].values()]
    elif args.model_roster:
        from roster import load
        roster=load(args.model_roster,BASE/'models')
        models=[(k,v['label']) for k,v in roster.items()]
    else:models=[MODELS[s][:2] for s in IDS]
    assignments={s:(*models[(j+args.rotation)%len(IDS)],MODELS[s][2]) for j,s in enumerate(IDS)}
    labels={s:l for s,(_,l,_) in assignments.items()}
    c=engine.load_config(args.scenario)
    if c['turns']!=args.turns: p.error('Scenario turn count must equal --turns; save a separate scenario to change it')
    if args.parent_replay and args.resume:p.error('A saved resumed journal already contains its ancestor prefix')
    if c.get('lineage') and not (args.parent_replay or args.resume):p.error('This fork needs --parent-replay')
    if args.parent_replay and not c.get('lineage'):p.error('Parent replay is only accepted for an explicit fork')
    target=args.output.resolve()
    journal=target.with_suffix('.checkpoint.json')
    with exclusive(target):
        pin=pins(args.scenario,args.turns,assignments,roster);pin['seat_rotation']=args.rotation
        if roster is not None:pin['roster_file_sha256']=sha(args.model_roster)
        if args.seat_plan:pin['seat_plan']=plan
        if journal.exists():
            if not args.resume: p.error('Journal exists; use --resume or choose a different output')
            saved=json.loads(journal.read_text())
            if saved['pins']!=pin: raise ValueError('Frozen run pins do not match')
            records=saved['records']
            c,state=opening(c,saved,records)
            print(f'Resumed at {len(records)} complete turns',flush=True)
        else:
            if args.resume: p.error('No completed-turn checkpoint to resume')
            records=[]
            if args.parent_replay:
                from branching import branch
                parent=json.loads(args.parent_replay.read_text());ancestor=c['lineage']['committed_turn']
                expected,records=branch(parent,ancestor,[d for d in c['drought_turns'] if d>ancestor])
                if expected!=engine.scenario_state(c):raise ValueError('Fork does not match the verified model replay')
                for k in IDS:
                    if (parent['seats'][k]['policy']!=labels[k] or parent['runtime']['assignments'][k]!=pin['assignments'][k]):
                        raise ValueError('Seat model must remain identical for a continuation run')
            saved={'pins':pin,'started_utc':utc(),'records':records,'session_elapsed_seconds':0}
            c,state=opening(c,saved,records)
            atomic(saved,journal)
        prior=float(saved.get('session_elapsed_seconds',0))
        if state is None or len(records)<args.turns:
            try:
                with ExitStack() as stack:
                    urls={m:stack.enter_context(server(m,ROOT/'dist'/target.stem)) for m in sorted({x[0] for s,x in assignments.items() if state is None or politics.is_active(state,s)})}
                    if state is None:
                        def persist():
                            saved['session_elapsed_seconds']=prior+round(time.monotonic()-wall,3)
                            atomic(saved,journal)
                        c=run_founding(c,saved['founding'],lambda f:founding_decisions(c,f,assignments,urls,deadline),persist,deadline)
                        state=engine.resume(c,records)
                    for i in range(len(records),args.turns):
                        if time.monotonic()>=deadline or (args.stop_after_turns is not None and i>=args.stop_after_turns): raise TimeCap()
                        start=time.monotonic()
                        observations={s:engine.observe(c,state,s,i) for s in IDS}
                        decisions=governed_decisions(state,observations,assignments,urls,deadline,i)
                        turn=engine.record(c,state,decisions,i)
                        records.append(turn)
                        state=turn['after']
                        saved['session_elapsed_seconds']=prior+round(time.monotonic()-wall,3)
                        atomic(saved,journal)
                        print(f'Turn {i+1:02}: seconds={time.monotonic()-start:.2f}, retries={sum(max(0,len(d["attempts"])-1) for d in decisions.values())}, fallbacks={sum(d["source"]=="fallback" for d in decisions.values())}',flush=True)
            except TimeCap:
                print(f'Run cap: saved {len(records)} complete turns',flush=True)
            except Exception as exc:
                print(f'Stopped after {len(records)} complete turns: {type(exc).__name__}: {exc}',file=sys.stderr,flush=True)
                if not records: raise
        if state is None:
            print(f"Founding choice unfinished: saved {len(saved['founding'])} founding rounds; continue with --resume",flush=True)
            return 2
        d=[d for t in records for d in t['decisions'].values()]
        runtime={**pin,'branch_ancestor':c.get('lineage'),'inherited_turns':c.get('lineage',{}).get('committed_turn',0),'turns_completed':len(records),'complete':len(records)==args.turns,
                  'elapsed_seconds':round(prior+time.monotonic()-wall,3),'started_utc':saved['started_utc'],
                  'finished_utc':utc(),'decisions':len(d),'model_decisions':sum(x['source']=='model' for x in d),
                  'retries':sum(max(0,len(x['attempts'])-1) for x in d),'fallbacks':sum(x['source']=='fallback' for x in d)}
        if c.get('politics'):runtime['inactive_slots']=sum(x['source']=='inactive' for x in d)
        if 'founding_choice' in c:
            fd=[x for t in saved['founding'] for x in t['decisions'].values()]
            runtime.update(founding_rounds=len(saved['founding']),founding_decisions=len(fd),
                           founding_model_decisions=sum(x['source']=='model' for x in fd),
                           founding_retries=sum(max(0,len(x['attempts'])-1) for x in fd),
                           founding_fallbacks=sum(x['source']=='fallback' for x in fd))
        replay=engine.make_replay(c,labels,records,'local-models',runtime)
        engine.verify(replay)
        atomic(replay,target);atomic(runtime,target.with_suffix('.manifest.json'))
        print(json.dumps(runtime),flush=True)
        return 0 if runtime['complete'] else 2

if __name__=='__main__': raise SystemExit(main())
