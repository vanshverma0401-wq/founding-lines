"""A capped, private choice pilot on two preregistered states. Not a match or causal study."""
from host_policy import studio_host_allowed
import argparse
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import time

import engine
import live
from orders import interpret
from studio_timed_lease import acquire

ROOT = Path(__file__).resolve().parent
MODELS = {x[0]:x[1] for x in live.MODELS.values()}
REFERENCE = 'dd60e0f61a2e4411448e646357f93ec16fa72437dbc6e897cab4e36d502193f2'
KINDS = ('accept', 'harvest')
OUTCOMES = ('trade_cleared','cargo_dispatched','freight_dispatched','cargo_delivered','freight_delivered','field_harvested','expanded','order_deferred')
LIMIT = 4


def load_replay(path):
    r = json.loads(path.read_text())
    if r['replay_sha256'] != REFERENCE:
        raise ValueError('Use the sealed refreshed 30-minute reference, not another replay')
    engine.verify(r)
    return r


def choose_cases(r):
    """Choose earliest and latest dual-opportunity state for one predetermined seat."""
    seat='d'
    options=[t for t in r['turns'] if not t['observations'][seat].get('governor_inactive')
             and all(t['observations'][seat]['targets'].get(k) for k in KINDS)]
    if len(options)<2:
        raise ValueError('Need two distinct dual-opportunity states in the same seat')
    return [(seat,t['turn']) for t in (options[0],options[-1])]


def probe_state(r, seat, turn):
    i=turn-1
    cfg=engine.prepare(r['scenario'])
    record=r['turns'][i]
    before=r['turns'][i-1]['after'] if i else r['initial']
    obs=record['observations'][seat]
    if engine.observe(cfg,before,seat,i)!=obs:
        raise ValueError('Pinned observation cannot be reproduced')
    if not all(obs['targets'].get(k) for k in KINDS):
        raise ValueError('Required targets missing')
    return cfg, before, record, obs


def resolve_choice(r, seat, turn, response):
    cfg,before,t,obs=probe_state(r,seat,turn)
    raw=engine.validate(json.loads(response),obs)
    action=interpret(raw,obs)
    acts={k:deepcopy(d['action']) for k,d in t['decisions'].items()}
    acts[seat]=action
    after,events=engine.resolve(cfg,deepcopy(before),acts,turn-1)
    return {'action':action,'next_state_sha256':engine.digest(after),
            'same_turn_events':[e for e in events if e['kind'] in OUTCOMES
                                and seat in (e.get('seat'),e.get('peer'),e.get('target_seat'))]}


def observed_case(r, seat, turn):
    _,_,t,obs=probe_state(r,seat,turn)
    return {'seat':seat,'turn':turn,'own_food':obs['own']['food'],
            'observation_sha256':engine.digest(obs),'prompt_sha256':engine.digest(engine.prompt(obs)),
            'controls_sha256':engine.digest(live.inference_controls(obs)),
            'targets':{k:obs['targets'][k] for k in KINDS},
            'reference_order':t['decisions'][seat]['action']['order']}


def register(r, file_sha, pins, presentation='reference', prior=None):
    if engine.digest({k:v for k,v in r.items() if k!='replay_sha256'})!=r['replay_sha256']:
        raise ValueError('Unsealed input')
    model_order=('llama3.2','qwen2.5')
    cases=[observed_case(r,s,t) for s,t in choose_cases(r)]
    sessions=[{'model':m,'case':i,'seed':81403+17*i} for m in model_order
              for i in (range(2) if m=='llama3.2' else range(1,-1,-1))]
    if presentation != 'reference':
        if (not prior or prior['sessions']!=sessions or prior['cases']!=cases
                or prior['reference_file_sha256']!=file_sha
                or prior['pins']['weights']!=pins['weights'] or prior['pins']['native_sha256']!=pins['native_sha256']):
            raise ValueError('Presentation comparison would not have matched controls')
        for row in cases:
            cfg,before,_,obs=probe_state(r,row['seat'],row['turn'])
            displayed=shown_observation(cfg,before,obs,presentation)
            row['presented_prompt_sha256']=engine.digest(engine.prompt(displayed))
            if row['presented_prompt_sha256']==row['prompt_sha256']:
                raise ValueError('Treatment prompt unchanged')
    return {'presentation':presentation,'mode':'one-step pilot; peers held to recorded actions, no model ranking or causal claim',
            'reference':r['replay_sha256'],'reference_file_sha256':file_sha,
            'max_generation_calls':LIMIT,'cases':cases,'sessions':sessions,'pins':pins,
            'parameters':{'temperature':live.TEMPERATURE,'n_predict':live.MAX_TOKENS,'per_call_seconds':25},
            'outcome_policy':'Score visible offers/harvests, selected action, parse failure and same-turn effects separately. A skip is not an error. A dispatch is not a delivery.'}


def local_pins():
    native=Path(shutil.which('llama-server') or '/nonexistent').resolve(strict=True)
    weights={}
    for model in MODELS:
        path=ROOT.parent/'models'/f'{model}.gguf'
        manifest=json.loads(path.with_name(f'{model}-manifest.json').read_text())
        expected=next(x['digest'] for x in manifest['layers'] if x['mediaType'].endswith('.model'))
        actual=live.sha(path)
        if expected!='sha256:'+actual:
            raise ValueError(f'{model}: weights do not match manifest')
        weights[model]={'path':str(path),'sha256':actual}
    return {'commit':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
            'runner_sha256':live.sha(Path(__file__)),'engine_sha256':live.sha(ROOT/'engine.py'),
            'native':str(native),'native_sha256':live.sha(native),'weights':weights}


def shown_observation(cfg, before, obs, presentation):
    if presentation == 'reference':
        return obs
    if presentation != 'choice-details-v3':
        raise ValueError('Unknown presentation')
    import affordances
    shaped=deepcopy(obs)
    affordances.observe({**cfg,'affordance_profile':3},before,shaped)
    if ({k:v for k,v in shaped.items() if k!='affordances'}!=
            {k:v for k,v in obs.items() if k!='affordances'}
            or live.inference_controls(shaped)!=live.inference_controls(obs)):
        raise ValueError('Presentation changed the state, legal actions or grammar')
    return shaped


def execute(r, plan, out):
    def save():
        live.atomic({'host':socket.gethostname(),'registration_sha256':engine.digest(plan),
                     'max_generation_calls':LIMIT,'rows':rows},out/'receipt.json')
    os.umask(0o077)
    out.mkdir(mode=0o700,parents=False,exist_ok=False)
    rows=[]
    save()
    with acquire(ROOT.parent):
        for model in ('llama3.2','qwen2.5'):
            with live.server(model,out/'local-logs',weight_path=plan['pins']['weights'][model]['path'],
                             native_binary=plan['pins']['native']) as base:
                for trial in (x for x in plan['sessions'] if x['model']==model):
                    c=plan['cases'][trial['case']]
                    cfg,before,_,obs=probe_state(r,c['seat'],c['turn'])
                    shown=shown_observation(cfg,before,obs,plan['presentation'])
                    row={**trial,'status':'started','utc':live.utc()}
                    rows.append(row);save()
                    deadline=time.monotonic()+plan['parameters']['per_call_seconds']
                    try:
                        rendered=live.fetch(base,'/apply-template',{'messages':[{'role':'user','content':engine.prompt(shown)}]},
                                            timeout=min(5,deadline-time.monotonic()))['prompt']
                        row.update(rendered_prompt_sha256=engine.digest(rendered),status='generation_requested')
                        save()
                        response=live.fetch(base,'/completion',{'prompt':rendered,**live.inference_controls(obs),
                                  'stream':False,'n_predict':live.MAX_TOKENS,'seed':trial['seed'],
                                  'temperature':live.TEMPERATURE,'cache_prompt':False},
                                  timeout=max(0.1,deadline-time.monotonic()))['content']
                        row['model_output']=response
                        row.update(resolve_choice(r,c['seat'],c['turn'],response),status='valid_choice')
                    except Exception as e:
                        # Do not substitute an action or retry; the sample remains in the denominator.
                        row.update(status='no_valid_choice',reason=f'{type(e).__name__}: {str(e)[:220]}')
                    save()
    if len(rows)!=LIMIT:
        raise ValueError('Missing registered samples')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('action',choices=('register','run'))
    p.add_argument('reference',type=Path)
    p.add_argument('registration',type=Path)
    p.add_argument('--out',type=Path)
    p.add_argument('--presentation',choices=('reference','choice-details-v3'),default='reference')
    p.add_argument('--baseline',type=Path)
    args=p.parse_args()
    if not studio_host_allowed():
        p.error('Studio only')
    if subprocess.check_output(['git','status','--porcelain'],cwd=ROOT,text=True).strip():
        p.error('Use a clean exact source revision')
    r=load_replay(args.reference)
    plan=register(r,live.sha(args.reference),local_pins(),args.presentation,
                  json.loads(args.baseline.read_text()) if args.baseline else None)
    os.umask(0o077)
    if args.action=='register':
        with args.registration.open('x') as f: json.dump(plan,f,indent=2,sort_keys=True)
        print(engine.digest(plan))
    else:
        if not args.out or json.loads(args.registration.read_text())!=plan:
            p.error('Provide a fresh receipt folder and matching prior registration')
        # Registration can only be consumed once even if interrupted, regardless of --out.
        with args.registration.with_suffix('.consumed').open('x') as f: f.write(engine.digest(plan)+'\n')
        execute(r,plan,args.out)


if __name__=='__main__':
    main()
