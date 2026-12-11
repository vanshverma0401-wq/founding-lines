"""Free one-decision probes at late-stage feature states, verifying real outcomes separately."""
from host_policy import studio_host_allowed
import argparse
from copy import deepcopy
import json
import os
from pathlib import Path
import socket
import subprocess

import engine
import live
from feature_choice_pilot import ROOT, local_pins
from orders import interpret
import resident_mentorship_fixture as mentors
import town_services_fixture as towns
from trade_response_pilot import LIMIT, SECONDS, run


def candidates():
    return [
        prepare('repair', towns.fixture(), 20, 'a', 'repair_shelter_wing',
                towns.FIRST, 'town_shelter_repaired'),
        prepare('mentor', mentors.run(mentors.SEEDS[0],'completed'), 18, 'c', 'work_mentorship',
                mentors.MENTORSHIP, 'mentorship_completed'),
    ]


def prepare(name,replay,round_n,seat,order,target,event):
    cfg=engine.prepare({**replay['scenario'],'choice_text_v2':True,'bounded_choice_notes':True})
    w=engine.start(cfg);prefix=[]
    for i,t in enumerate(replay['turns'][:round_n-1]):
        one=engine.record(cfg,w,deepcopy(t['decisions']),i)
        if one['after']!=t['after']:
            raise ValueError('Retrofitted note policy changed authored state')
        prefix.append(one);w=one['after']
    obs=engine.observe(cfg,w,seat,round_n-1)
    if target not in obs['targets'].get(order,[]):
        raise ValueError('Requested focal option is not actually shown')
    proof=engine.record(cfg,w,deepcopy(replay['turns'][round_n-1]['decisions']),round_n-1)
    if not any(e['seat']==seat and e['kind']==event for e in proof['events']):
        raise ValueError('Late-stage option is not mechanically completable')
    scope={'name':name,'round':round_n,'seat':seat,'focal_order':order,'focal_target':target,
           'actual_completion_event':event,'source_replay_sha256':replay['replay_sha256'],
           'prefix_sha256':prefix[-1]['checkpoint_sha256']}
    return (cfg,{'source':replay,'prefix':prefix,'scope':scope},obs)


def resolve(raw,input_row):
    cfg,item,o=input_row
    scope=item['scope']; seat=scope['seat']; i=scope['round']-1
    before=engine.resume(cfg,item['prefix'])
    action=interpret(engine.validate(json.loads(raw),o),o)
    choices=deepcopy(item['source']['turns'][i]['decisions'])
    choices[seat]['action']=action
    actual=engine.record(cfg,before,choices,i)
    r=engine.make_replay(cfg,{s:'Scenario continuation' for s in engine.SEATS},item['prefix']+[actual],
                         'scripted',{'purpose':'Separate one native model choice mechanically replayed; other choices remain authored.'})
    engine.verify(r)
    # Only a matching focal action can earn a focal completion; an authored peer
    # or unrelated course of action on this round does not inflate the result.
    owned=[e for e in actual['events'] if e['seat']==seat]
    selected=action['order']==scope['focal_order'] and action['target']==scope['focal_target']
    complete=selected and any(e['kind']==scope['actual_completion_event'] for e in owned)
    return action,r,[{'kind':'outcome_classification','selected_focal':selected,'completed_focal':complete,
                      'recorded_own_events':owned}]


def register(pins):
    cases=[]
    for cfg,item,o in candidates():
        cases.append({**item['scope'],'obs_sha256':engine.digest(o),'prompt_sha256':engine.digest(engine.prompt(o)),
                      'controls_sha256':engine.digest(live.inference_controls(o)),
                      'listed_order_names':[k for k,t in o['targets'].items() if t],
                      'authored_prefix_not_model_actions':len(item['prefix'])})
    sessions=[{'model':m,'case':i,'seed':32411+i*107} for m,order in
              (('llama3.2',(0,1)),('qwen2.5',(1,0))) for i in order]
    return {'scope':'Two fixed late-stage test positions, not a balanced incidence or preference study',
            'explicit_limits':'Starting/paying prior stages was authored. Do not call any model completion autonomous lifecycle use.',
            'generation_cap':LIMIT,'seconds_per_call':SECONDS,'pins':pins,'cases':cases,'sessions':sessions,
            'scoring':'All invalid or timed out retained; report selected focal and actual matching completion separately.'}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('mode',choices=('register','run'))
    p.add_argument('plan',type=Path)
    p.add_argument('--output',type=Path)
    a=p.parse_args()
    if not studio_host_allowed() or subprocess.check_output(['git','status','--porcelain'],cwd=ROOT,text=True).strip():
        p.error('Use a pinned clean Studio checkout')
    os.umask(0o077);plan=register(local_pins())
    if a.mode=='register':
        with a.plan.open('x') as file:json.dump(plan,file,indent=2,sort_keys=True)
        print(engine.digest(plan))
    else:
        if not a.output or json.loads(a.plan.read_text())!=plan:
            p.error('Exact previous registration and unused output required')
        with a.plan.with_suffix('.consumed').open('x') as file:file.write(engine.digest(plan)+'\n')
        run(plan,a.output,cases_fn=candidates,resolve_fn=resolve)


if __name__=='__main__':
    main()
