"""Follow one recorded model-started feature up to four free actions. Exploratory only."""
from host_policy import studio_host_allowed
import argparse
from copy import deepcopy
import json
import os
from pathlib import Path
import socket
import subprocess
import time

import engine
import live
from feature_choice_pilot import ROOT,local_pins
from orders import interpret
from studio_timed_lease import acquire

MAX_CALLS=4
SEEDS=[78113,78130,78147,78164]
SECONDS=25


def traced_origin(orig_dir, orig_plan):
    original=json.loads((orig_dir/'receipt.json').read_text())
    plan=json.loads(orig_plan.read_text())
    if (original['plan_sha256']!=engine.digest(plan) or original['host']!='Mac-Studio.local'
            or len(original['samples'])!=len(plan['sessions'])
            or any(not all(trial[k]==expected[k] for k in ('case','model','seed'))
                   for trial,expected in zip(original['samples'],plan['sessions']))):
        raise ValueError('Original session roster does not match prior registration')
    rows=[r for r in original['samples'] if r['model']=='qwen2.5' and r['status']=='valid_choice'
          and r['action']['order'] in ('plant','plant_cycle')]
    if not rows:
        raise ValueError('No recorded Qwen planting branch to follow')
    chosen=min(rows,key=lambda r:plan['cases'][r['case']]['round'])
    case=plan['cases'][chosen['case']]
    replay=json.loads((orig_dir/f"control-qwen2.5-{chosen['case']}.json").read_text())
    engine.verify(replay)
    state=replay['turns'][-1]
    act=chosen['action']; seat=case['seat']; field='field-'+act['target']
    if (replay['replay_sha256']!=chosen['counterfactual_replay'] or state['turn']!=case['round']
            or state['decisions'][seat]['action']!=act
            or state['after']['fields'].get(field,{}).get('seat')!=seat
            or not any(e['kind']=='field_planted' and e['seat']==seat and e.get('tile')==act['target']
                       for e in state['events'])):
        raise ValueError('Plant decision is not attached to a verified original field')
    return {'root_replay':replay['replay_sha256'],'original_registration':original['plan_sha256'],
            'source_round':case['round'],'field':field,'seat':seat,
            'original_action_sha256':engine.digest(act),'original_qwen':plan['pins']['weights']['qwen2.5']},replay


def plan_for(origin, replay, pins):
    if pins['weights']['qwen2.5']!=origin['original_qwen']:
        raise ValueError('Change of model would break continuation')
    if replay['scenario']['turns']-origin['source_round']<MAX_CALLS:
        raise ValueError('Insufficient room for declared horizon')
    return {'purpose':'Conditioned on an observed Qwen planting. No preference estimate or independent game.',
            'selection':'Earliest Qwen planting among the previous preregistered batch; old samples unchanged.',
            'origin':origin,'pins':pins,'max_calls':MAX_CALLS,'seeds':SEEDS,'per_call_seconds':SECONDS,
            'interface':'Exact governor observation and entire legal model menu; no advice or plant reminder.',
            'peers':'Peer turns authored: no optional order, floor(2*n/3) basic farm, remainder wood.',
            'end':'Stop at same-field harvest, invalid response, or four calls. Do not retry; still report alternative outcomes.'}


def append_turn(cfg, before, prefix, seat, raw):
    i=len(prefix); obs=engine.observe(cfg,before,seat,i)
    a=interpret(engine.validate(json.loads(raw),obs),obs)
    ds={}
    for s in engine.SEATS:
        n=before['seats'][s]['workers']
        farm=2*n//3
        ds[s]={'source':'scripted','attempts':[],'action':{'order':'none','target':'','farm':farm,'wood':n-farm,'effort':0,
                  'priority':'','statement':'Contrasted peer policy only; not model-generated.'}}
    ds[seat]['action']=a
    return a,engine.record(cfg,before,ds,i)


def summary(row,field,seat):
    f=row['after']['fields'].get(field,{})
    e=[x for x in row['events'] if x['seat']==seat]
    matching=[x for x in e if x['kind']=='field_harvested'
              and (x.get('field')==field or x.get('tile')==f.get('tile'))]
    return {'own_event_kinds':[x['kind'] for x in e],'field_status':f.get('status'),
            'field_work':f.get('work_done'),'field_work_required':f.get('work_required'),'completed_same_field':bool(matching)}


def run(blob, source, out):
    out.mkdir(mode=0o700,exist_ok=False)
    rows=[]; prefix=deepcopy(source['turns']);cfg=engine.prepare(source['scenario'])
    before=engine.resume(cfg,prefix); origin=blob['origin']; s=origin['seat']
    def save():
        live.atomic({'plan_sha256':engine.digest(blob),'host':socket.gethostname(),'rows':rows},out/'receipt.json')
    save()
    with acquire(ROOT.parent),live.server('qwen2.5',out/'local-logs',
         weight_path=blob['pins']['weights']['qwen2.5']['path'],native_binary=blob['pins']['native']) as url:
        for seed in blob['seeds']:
            o=engine.observe(cfg,before,s,len(prefix))
            q={'turn':o['turn'],'seed':seed,'status':'started','observation_sha256':engine.digest(o),
               'prompt_sha256':engine.digest(engine.prompt(o)),'target_visible_actions':[k for k,v in o['targets'].items() if origin['field'] in v]}
            rows.append(q);save();t=time.monotonic()
            try:
                p=live.fetch(url,'/apply-template',{'messages':[{'role':'user','content':engine.prompt(o)}]},timeout=6)['prompt']
                q['status']='generation_requested';save()
                ans=live.fetch(url,'/completion',{'prompt':p,**live.inference_controls(o),'seed':seed,'n_predict':live.MAX_TOKENS,
                  'temperature':live.TEMPERATURE,'stream':False,'cache_prompt':False},timeout=SECONDS-(time.monotonic()-t))['content']
                q['model_output']=ans
                if time.monotonic()-t>SECONDS:
                    raise TimeoutError('Late response not resolved')
                a,row=append_turn(cfg,before,prefix,s,ans)
                outcome=summary(row,origin['field'],s)
            except Exception as e:
                q.update(status='no_valid_choice',reason=f'{type(e).__name__}: {str(e)[:220]}');save();break
            prefix.append(row);before=row['after']
            q.update(status='valid_choice',action=a,checkpoint_sha256=row['checkpoint_sha256'],outcome=outcome)
            save()
            if outcome['completed_same_field']:
                break
    replay=engine.make_replay(cfg,{s:'Single-seat continuation evidence' for s in engine.SEATS},prefix,'scripted',
                             {'purpose':'Exact simulator playback; native focal output attribution retained in separate receipt'})
    engine.verify(replay)
    engine.write(replay,out/'exact-counterfactual.json')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('mode',choices=('register','run'))
    p.add_argument('prior_output',type=Path)
    p.add_argument('prior_registration',type=Path)
    p.add_argument('registration',type=Path)
    p.add_argument('--output',type=Path)
    a=p.parse_args()
    if not studio_host_allowed() or subprocess.check_output(['git','status','--porcelain'],cwd=ROOT,text=True).strip():
        p.error('Use exact clean Studio source')
    os.umask(0o077)
    origin,r=traced_origin(a.prior_output,a.prior_registration)
    blob=plan_for(origin,r,local_pins())
    if a.mode=='register':
        with a.registration.open('x') as f:json.dump(blob,f,indent=2,sort_keys=True)
        print(engine.digest(blob))
    else:
        if not a.output or json.loads(a.registration.read_text())!=blob:
            p.error('Use exact saved registration and new output')
        with a.registration.with_suffix('.consumed').open('x') as f:f.write(engine.digest(blob)+'\n')
        run(blob,r,a.output)


if __name__=='__main__':
    main()
