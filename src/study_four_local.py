"""Opt-in four exact local snapshots. Registration has no servers or inference."""
from host_policy import studio_host_allowed
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from dataclasses import asdict
from hashlib import sha256
from pathlib import Path
import argparse
import importlib.util
import json
import os
import re
import secrets
import shutil
import socket
import struct
import time

import engine
import live
from match_clock import Schedule
import timed_match
from studio_timed_lease import acquire

ROOT=Path(__file__).resolve().parent
SEATS='abcd'
ROTATIONS=('ABCD','BADC','CDBA','DCAB')
CATALOG=(
 ('qwen2.5','Qwen2.5 3B Instruct','ollama/qwen2.5:3b-instruct-q4_K_M','5ee4f07cdb9beadbbb293e85803c569b01bd37ed059d2715faa7bb405f31caa6'),
 ('llama3.2','Llama 3.2 3B Instruct','ollama/llama3.2:3b-instruct-q4_K_M','dde5aa3fc5ffc17176b5e8bdc82f587b24b2678c6c66101bf7da77af9f7ccdff'),
 ('phi3.5-mini','Phi-3.5 Mini Instruct','ollama/phi3.5:3.8b-mini-instruct-q4_K_M','3ef532675b6684b28e0a1a0dca8b3bf4132673bf2294b7d87b41b1d64bb03bca'),
 ('granite3.3-2b','Granite 3.3 2B Instruct','ibm-granite/granite-3.3-2b-instruct-GGUF:Q4_K_M','ac71e9e32c0bea919b409c5918f69ca74339854b0319c5065e4e9fb6d95c4852'),
)
SCHEDULE=Schedule.preset(60,55,5)
CUTOFF=50
VERIFIER=ROOT/'tests'/'release_acceptance_study.py'
META_WIDTH={0:1,1:1,2:2,3:2,4:4,5:4,6:4,7:1,10:8,11:8,12:8}


def require(ok,msg):
    if not ok:raise ValueError(msg)


def gguf_meta(path):
    """Read the architecture/context metadata, skipping all weights/token arrays."""
    size=path.stat().st_size
    with path.open('rb') as f:
        def exact(n):
            value=f.read(n)
            require(len(value)==n,'Truncated GGUF metadata')
            return value
        def number(t):
            return struct.unpack('<'+t,exact(struct.calcsize(t)))[0]
        def skip(n):
            require(0<=n<=size-f.tell(),'GGUF metadata range exceeds file')
            f.seek(n,os.SEEK_CUR)
        def string(keep):
            n=number('Q')
            if not keep:skip(n);return None
            require(n<=4096,'Overlong GGUF metadata key/value')
            return exact(n).decode('utf-8')
        def value(t,keep=False):
            if t==8:return string(keep)
            if t==9:
                child,n=number('I'),number('Q')
                if child in META_WIDTH:skip(META_WIDTH[child]*n)
                elif child==8 and n<=2_000_000:
                    for _ in range(n):string(False)
                else:raise ValueError('Unrecognized GGUF metadata array')
                return None
            require(t in META_WIDTH,'Unrecognized GGUF scalar type')
            if keep and t in (4,5,10,11):return number({4:'I',5:'i',10:'Q',11:'q'}[t])
            skip(META_WIDTH[t]);return None
        require(exact(4)==b'GGUF' and number('I') in (2,3),'Expected supported local GGUF')
        number('Q');count=number('Q')
        require(count<=10_000,'Excessive GGUF metadata')
        selected={}
        for _ in range(count):
            k=string(True);t=number('I')
            keep=k=='general.architecture' or k.endswith('.context_length')
            v=value(t,keep)
            if keep:
                require(k not in selected,'Duplicate GGUF geometry metadata')
                selected[k]=v
            arch=selected.get('general.architecture')
            if isinstance(arch,str) and arch+'.context_length' in selected:
                n=selected[arch+'.context_length']
                require(type(n) is int and n>0,'Bad declared GGUF context')
                return {'architecture':arch,'declared_context_tokens':n}
    raise ValueError('GGUF lacks declared model context')


def model_pins(base_dir,extra_dir,catalog=CATALOG):
    require(len(catalog)==4,'Exactly four local records required')
    rows={}
    for row,(key,label,upstream,digest) in enumerate(catalog):
        parent=Path(base_dir if row<2 else extra_dir).resolve(strict=True)
        file=parent/(key+'.gguf')
        require(file.is_file() and not file.is_symlink() and file.resolve().parent==parent,
                f'{key}: exact regular already-staged GGUF is missing')
        meta=gguf_meta(file)
        require(meta['declared_context_tokens']>=live.CONTEXT_TOKENS,f'{key}: insufficient GGUF declared context')
        require(live.sha(file)==digest,f'{key}: no approved weight checksum match')
        rows['ABCD'[row]]={'local_id':key,'label':label,'upstream':upstream,
                           'snapshot_id':upstream+'@sha256:'+digest,'weights_sha256':'sha256:'+digest,
                           'weight_path':str(file),'bytes':file.stat().st_size,**meta}
    require(len(rows)==4 and len({r['weights_sha256'] for r in rows.values()})==4 and
            len({r['snapshot_id'] for r in rows.values()})==4,'Four distinct authorized snapshots required')
    return rows


def sampling_base(nonce,rotation,s):
    # Offset and bound so every per-round prior's +17 increments fit int32.
    k=f'Founding-Lines/four-local-sampling/v1/{nonce}/{rotation}/{s}'
    return 1000+(int.from_bytes(sha256(k.encode()).digest()[:4],'big')%1_000_000_000)


def rotation_seats(models,rotation,nonce):
    require(rotation in ROTATIONS,'Select exact ABCD, BADC, CDBA or DCAB rotation')
    out={}
    for s,k in zip(SEATS,rotation):
        row=models[k]
        out[s]={'mode':'local','provider':'llama.cpp','model':row['local_id'],'exact_model':row['snapshot_id'],
                'weights_sha256':row['weights_sha256'],'label':row['label'],'seed_base':sampling_base(nonce,rotation,s),
                'timeout_seconds':CUTOFF,'max_output_tokens':live.MAX_TOKENS,'temperature':live.TEMPERATURE}
    return out


def digest_record(value,key):
    return {**value,key:engine.digest(value)}


def check_record(value,key):
    require(value.get(key)==engine.digest({k:v for k,v in value.items() if k!=key}),f'{key} mismatch')
    return value


def register(scenario_path,base_dir,extra_dir,nonce=None,registration_path=None):
    """No model sockets, Metal dispatch or inference. The local binary is only hashed."""
    path=Path(scenario_path).resolve(strict=True);c=engine.load_config(path)
    timed_match.require_unforked_scenario(c)
    require(c['turns']>=SCHEDULE.count,'Scenario must support all 65 scheduled rounds')
    require(c.get('ecology_authority')=='equal_charts' and c.get('ecology_shocks')=='common_seeded'
            and c.get('study_target_order')=='mirrored_study_v1','Use the approved matched study scenario')
    native=shutil.which('llama-server')
    require(bool(native),'Installed llama-server not found')
    binary=Path(native).resolve(strict=True)
    models=model_pins(base_dir,extra_dir)
    require(len({x['local_id'] for x in models.values()})==4,'Duplicate local model')
    nonce=secrets.token_hex(16) if nonce is None else nonce
    require(isinstance(nonce,str) and bool(re.fullmatch('[0-9a-f]{32}',nonce)),'Invalid registered sampling nonce')
    rotations={k:rotation_seats(models,k,nonce) for k in ROTATIONS}
    require(len({v['seed_base'] for a in rotations.values() for v in a.values()})==16,
            'Registration collided on a seed; create a new registration')
    return digest_record({'schema_version':1,'host':socket.gethostname(),
        'scenario_path':str(path),'scenario_file_sha256':live.sha(path),
        'scenario_sha256':engine.digest(engine.scenario_state(c)),'initial_sha256':engine.digest(engine.start(c)),
        'base_model_dir':str(Path(base_dir).resolve()),'extra_model_dir':str(Path(extra_dir).resolve()),
        'source_pins':timed_match.source_pins(),'study_verifier_sha256':live.sha(VERIFIER),
        'native_binary_path':str(binary),'native_binary_sha256':live.sha(binary),
        'clocks':asdict(SCHEDULE),'models_qualified':False,'api_spend_usd':0,
        'common_parameters':{'context_tokens':live.CONTEXT_TOKENS,'max_output_tokens':live.MAX_TOKENS,
                             'temperature':live.TEMPERATURE,'attempt_limit':live.ATTEMPT_LIMIT,
                             'adapter_timeout_seconds':CUTOFF},
        'registered_plan_path':str(Path(registration_path).resolve()) if registration_path else None,
        'sampling_nonce':nonce,'sampling_policy':'registered-independent-seat-base + 17*round_zero_based + retry',
        'roster':models,'rotations':rotations},'registration_sha256')


def reverify(plan):
    check_record(plan,'registration_sha256')
    expected=register(plan['scenario_path'],plan['base_model_dir'],plan['extra_model_dir'],plan['sampling_nonce'],plan['registered_plan_path'])
    require(plan==expected,'Registered source, settings, roster, scenario or local native binary changed')
    return engine.load_config(plan['scenario_path'])


def corpus(c,references):
    """Full authored reference trajectory + supplied exact replay observations, no model requests."""
    require(references,'Supply at least one verified genuine local replay to sample rich late prompts')
    found=[];w=engine.start(c)
    for i in range(SCHEDULE.count):
        ds={}
        for s in SEATS:
            o=engine.observe(c,w,s,i)
            found.append((f'authored:{i+1}:{s}',o))
            ds[s]={'source':'scripted','attempts':[],'action':engine.fallback(o)}
        w=engine.record(c,w,ds,i)['after']
    for src in references:
        r=timed_match.read(Path(src))
        require(r.get('mode')=='timed-models' and r.get('runtime',{}).get('timed',{}).get('evidence')=='studio-real-clock',
                'Reference must be a real Studio timed replay with full private observations, not a redacted archive')
        engine.verify(r)
        for t in r['turns']:
            found.extend((f"{r['replay_sha256']}:{t['turn']}:{s}",o) for s,o in sorted(t['observations'].items()))
    return found


def open_servers(stack,plan,folder):
    return {role:stack.enter_context(live.server(r['local_id'],folder,
                  weight_path=r['weight_path'],native_binary=plan['native_binary_path']))
            for role,r in plan['roster'].items()}


def tokenize(base,samples):
    longest=(-1,None,None);sizes=[]
    for key,o in samples:
        body=engine.prompt(o)
        render=live.fetch(base,'/apply-template',{'messages':[{'role':'user','content':body}]},timeout=20)['prompt']
        n=len(live.fetch(base,'/tokenize',{'content':render,'add_special':True},timeout=20)['tokens'])
        sizes.append(n)
        if n>longest[0]:longest=(n,key,o)
    return longest,sizes


def qualify(plan,out,refs,benchmark=False):
    c=reverify(plan);samples=corpus(c,refs)
    with acquire(ROOT.parent), exclusive_fresh(out), ExitStack() as stack:
        urls=open_servers(stack,plan,out/'native-logs')
        token_reports={};extremes={}
        for role,base in urls.items():
            props=live.fetch(base,'/props',timeout=20)
            observed_context=props.get('default_generation_settings',{}).get('n_ctx')
            require(observed_context==live.CONTEXT_TOKENS and props.get('total_slots')==1,
                    f'{role}: native server does not confirm the pinned single-slot context')
            (n,key,o),size=tokenize(base,samples)
            extremes[role]=o
            margin=live.CONTEXT_TOKENS-live.MAX_TOKENS-n
            # Include a margin for wrapper/BOS and bounded invalid-response retry text.
            require(margin>=192,f'{role}: sampled prompt leaves only {margin} context tokens')
            token_reports[role]={'max_prompt_tokens':n,'sample':key,'samples':len(size),'native_slot_context_tokens':observed_context,
                                 'spare_after_output_tokens':margin,'context_pass':True}
        traces=[]
        if benchmark:
            labels={r:plan['roster'][r]['label'] for r in 'ABCD'}
            with ThreadPoolExecutor(max_workers=4) as ex:
                for j in range(2):
                    start=time.monotonic();end=start+CUTOFF
                    def one(role):
                        response=live.choose(urls[role],labels[role],1701+17*j,extremes[role],end)
                        delay=time.monotonic()-start
                        return {'role':role,'seconds':round(delay,6),'accepted':response['source']=='model',
                                'attempts':len(response['attempts'])}
                    traces.append(dict(zip('ABCD',ex.map(one,'ABCD'))))
        passed=bool(benchmark and all(x['accepted'] and x['seconds']<40 for batch in traces for x in batch.values()))
        receipt=digest_record({'schema_version':1,'host':socket.gethostname(),'api_spend_usd':0,
             'registration_sha256':plan['registration_sha256'],'sampler':'authored-65-and-verified-replay/v1',
             'source_refs':{str(Path(x).resolve()):live.sha(x) for x in refs},
             'token_checks':token_reports,'benchmark_rounds':traces,'qualification_passed':passed,
             'note':'Largest sampled rendered prompt for each exact model, not a bound on future observations.'},'qualification_sha256')
        timed_match.write(out/'qualification.json',receipt)
        return receipt


def validate_qualification(plan,q):
    check_record(q,'qualification_sha256')
    require(q.get('schema_version')==1 and q.get('host')=='Mac-Studio.local' and q.get('api_spend_usd')==0 and
            q.get('registration_sha256')==plan['registration_sha256'] and q.get('qualification_passed') is True,
            'Exact plan needs a successful Mac Studio local qualification receipt')
    require(set(q['token_checks'])==set('ABCD') and bool(q['source_refs']) and all(
            x['context_pass'] is True and x['spare_after_output_tokens']>=192 and x['samples']>=260
            and type(x['max_prompt_tokens']) is int and x['max_prompt_tokens']>0
            and x['native_slot_context_tokens']==live.CONTEXT_TOKENS and
            x['spare_after_output_tokens']==live.CONTEXT_TOKENS-live.MAX_TOKENS-x['max_prompt_tokens']
            for x in q['token_checks'].values()),'Missing measured per-model context')
    require(len(q['benchmark_rounds'])==2 and all(set(batch)==set('ABCD') and all(
            x['role']==role and x['accepted'] is True and type(x['seconds']) in (int,float) and 0<=x['seconds']<40 and
            type(x['attempts']) is int and 1<=x['attempts']<=live.ATTEMPT_LIMIT
            for role,x in batch.items()) for batch in q['benchmark_rounds']),'Missing paired native timing proof')
    return q


def exclusive_fresh(path):
    """Never reuse a study match or qualification folder, even after interruption."""
    path=Path(path)
    try:path.mkdir(mode=0o700,exist_ok=False,parents=False)
    except FileExistsError:raise ValueError('Fresh study output required; existing session is preserved') from None
    return timed_match.exclusive(path)


def reserve_session(registry,plan,q,rotation,output):
    registry=Path(registry)
    registry.mkdir(mode=0o700,exist_ok=True,parents=False)
    output=str(Path(output).resolve())
    for prior in ROTATIONS[:ROTATIONS.index(rotation)]:
        p=registry/(prior+'.json')
        require(p.is_file(),'Run the preregistered rotations in order')
        old=timed_match.read(p)
        require(old['status']=='sealed' and old['rotation']==prior and old['registration_sha256']==plan['registration_sha256']
                and old['qualification_sha256']==q['qualification_sha256'],
                'Prior rotation must seal under this exact registration and qualification')
    dest=registry/(rotation+'.json')
    meta={'registration_sha256':plan['registration_sha256'],'qualification_sha256':q['qualification_sha256'],
          'rotation':rotation,'output':output,'status':'reserved'}
    try:fd=os.open(dest,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
    except FileExistsError:raise ValueError('This registered rotation already has a preserved session') from None
    with os.fdopen(fd,'w') as f:json.dump(meta,f,sort_keys=True);f.flush();os.fsync(f.fileno())
    return dest,meta


def pins_for_rotation(plan,q,rotation):
    a=plan['rotations'][rotation]
    metadata={'registration_sha256':plan['registration_sha256'],'qualification_sha256':q['qualification_sha256'],
              'design':'four-local-ABCD/BADC/CDBA/DCAB/v1','rotation':rotation,'api_spend_usd':0,
              'study_verifier_sha256':plan['study_verifier_sha256']}
    return {'assignments_schema_version':3,'scenario_file':plan['scenario_path'],'sources':plan['source_pins'],
            'study':metadata,'local':{'assignments':{s:{'id':r['exact_model'],'name':r['label'],
               'seed_base':r['seed_base'],'weights_sha256':r['weights_sha256']} for s,r in a.items()},
               'backend':'llama.cpp native local (Metal)','api_spend_usd':0,
               'llama_version':'pinned binary sha256:'+plan['native_binary_sha256'],
               'temperature':live.TEMPERATURE,'max_tokens':live.MAX_TOKENS,'attempt_limit':live.ATTEMPT_LIMIT,
               'context_tokens':live.CONTEXT_TOKENS}}


def run_match(plan,q,rotation,out,registry):
    c=reverify(plan);validate_qualification(plan,q)
    require(rotation in ROTATIONS,'Unknown preregistered rotation')
    a=plan['rotations'][rotation];frozen=pins_for_rotation(plan,q,rotation)
    with acquire(ROOT.parent),ExitStack() as stack:
        require(not Path(out).exists(),'Fresh study output required; existing session is preserved')
        reservation,session=reserve_session(registry,plan,q,rotation,out)
        try:
            stack.enter_context(exclusive_fresh(out))
            urls=open_servers(stack,plan,out/'native-logs')
            def adapter(s,k):
                row=a[s]
                return lambda req:live.choose(urls[k],row['label'],row['seed_base']+17*(req.turn-1),req.observation,req.deadline_monotonic)
            r=timed_match.run(out,c,SCHEDULE,a,frozen,{s:adapter(s,k) for s,k in zip(SEATS,rotation)},already_locked=True)
            require(eligible_clock(r['runtime']['timed']),'Incomplete or interrupted session did not qualify')
        except BaseException:
            timed_match.write(reservation,{**session,'status':'failed'})
            raise
        timed_match.write(reservation,{**session,'status':'sealed','replay_sha256':r['replay_sha256']})
        return r


def eligible_clock(t):
    return (t['status']=='ended' and t['evidence']=='studio-real-clock' and t['active_elapsed_ns']==3600000000000
            and t['paused_elapsed_ns']==0 and not t['recoveries'] and not t['missed_windows']
            and t['committed_rounds']==SCHEDULE.count and t['schedule']==asdict(SCHEDULE))


def read_registered_set(plan,q,paths,registry):
    reverify(plan);validate_qualification(plan,q)
    require(len(paths)==4,'Exactly four registered match folders required')
    spec=importlib.util.spec_from_file_location('study_validator',VERIFIER)
    tested=importlib.util.module_from_spec(spec);spec.loader.exec_module(tested)
    rows=[]
    for rot,d in zip(ROTATIONS,paths):
        p=Path(d)/'replay.json';r=timed_match.read(p);engine.verify(r)
        timed=r['runtime']['timed'];receipt=timed_match.read(Path(d)/'clock-receipt.json')
        require(receipt.pop('replay_sha256')==r['replay_sha256'] and receipt==timed,'Detached clock receipt mismatch')
        z=timed['runtime_pins'].get('study',{})
        require(z.get('rotation')==rot and z.get('registration_sha256')==plan['registration_sha256'] and
                z.get('qualification_sha256')==q['qualification_sha256'] and timed['assignments']==plan['rotations'][rot],
                'Unregistered run or changed snapshot assignment')
        require(r['scenario_sha256']==plan['scenario_sha256'] and engine.digest(r['initial'])==plan['initial_sha256']
                and timed['schedule']==plan['clocks'] and timed['host']=='Mac-Studio.local'
                and timed['runtime_pins']==pins_for_rotation(plan,q,rot),
                'Run source, native stack or schedule differs from registration')
        require(eligible_clock(timed),'Interrupted or incomplete study run must not qualify')
        session=timed_match.read(Path(registry)/(rot+'.json'))
        require(session=={'registration_sha256':plan['registration_sha256'],'qualification_sha256':q['qualification_sha256'],
                'rotation':rot,'output':str(Path(d).resolve()),'status':'sealed','replay_sha256':r['replay_sha256']},
                'Replay must match the one registered fresh session')
        for t in r['turns']:
            for s,d in t['decisions'].items():
                base=plan['rotations'][rot][s]['seed_base']+17*(t['turn']-1)
                expect=engine.digest(live.inference_controls(t['observations'][s]))
                for j,attempt in enumerate(d['attempts']):
                    if 'seed' in attempt:
                        require(attempt['seed']==base+j and attempt.get('interface_sha256')==expect,
                                'Native response differs from registered seed or decision interface')
                    else:
                        require(d['source']!='model','Accepted local model response lacks a sampling seed')
        rows.append(tested.analyze(p))
    return registered_design(plan,rows,tested.study_check)


def registered_design(plan,rows,legacy_gate):
    require(len(rows)==4,'Exactly four registered match folders required')
    shared=[]
    for rot,row in zip(ROTATIONS,rows):
        expected={s:x['seed_base'] for s,x in plan['rotations'][rot].items()}
        require(row['common']['seat_seed_bases']==expected,'Replay seeds do not match this rotation registration')
        # The legacy gate stays unchanged. Normalize only already verified seed values
        # in our transient comparison, not in replay/evidence or in the unregistered gate.
        shared.append({**row,'common':{**row['common'],'seat_seed_bases':'verified registered differences'}})
    checked=legacy_gate(shared)
    return {**checked,'registered_sampling_seeds':{k:{s:v['seed_base'] for s,v in a.items()}
                for k,a in plan['rotations'].items()},'registration_sha256':plan['registration_sha256']}


def main():
    p=argparse.ArgumentParser(description=__doc__);subs=p.add_subparsers(dest='command',required=True)
    create=subs.add_parser('register')
    create.add_argument('--scenario',type=Path,required=True);create.add_argument('--base-model-dir',type=Path,default=ROOT.parent/'models')
    create.add_argument('--extra-model-dir',type=Path,required=True);create.add_argument('--output',type=Path,required=True)
    for action in ('qualify','run','verify'):
        a=subs.add_parser(action);a.add_argument('--plan',type=Path,required=True)
        if action=='qualify':
            a.add_argument('--reference',type=Path,action='append',required=True);a.add_argument('--output',type=Path,required=True)
            a.add_argument('--benchmark',action='store_true',help='Explicit native timing probe; never starts a match')
        else:
            a.add_argument('--qualification',type=Path,required=True)
            if action=='run':
                a.add_argument('--rotation',choices=ROTATIONS,required=True);a.add_argument('--output',type=Path,required=True)
            else:a.add_argument('folders',type=Path,nargs=4)
    args=p.parse_args()
    require(studio_host_allowed(),'Use Mac Studio')
    if args.command=='register':
        plan=register(args.scenario,args.base_model_dir,args.extra_model_dir,registration_path=args.output)
        fd=os.open(args.output,os.O_CREAT|os.O_EXCL|os.O_WRONLY|os.O_NOFOLLOW,0o600)
        with os.fdopen(fd,'w') as f:json.dump(plan,f,sort_keys=True,indent=2);f.write('\n');f.flush();os.fsync(f.fileno())
        value=plan
    else:
        plan=timed_match.read(args.plan)
        require(plan.get('registered_plan_path')==str(args.plan.resolve()) and not args.plan.is_symlink(),
                'Use the original registered plan file; do not alias the session ledger')
        if args.command=='qualify':value=qualify(plan,args.output,args.reference,args.benchmark)
        else:
            q=timed_match.read(args.qualification)
            registry=args.plan.resolve().with_suffix('.sessions')
            if args.command=='run':
                r=run_match(plan,q,args.rotation,args.output,registry)
                value={'replay_sha256':r['replay_sha256'],'folder':str(args.output)}
            else:value=read_registered_set(plan,q,args.folders,registry)
    print(json.dumps(value,sort_keys=True,indent=2))


if __name__=='__main__':main()
