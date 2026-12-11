"""Preregister one-shot harvest choices. No full match and no held-out inference."""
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
from feature_choice_pilot import ROOT,local_pins
from orders import interpret
from harvest_stakes_fixture import CONDITIONS,ROLE,SEEDS,case,changed,scenario,summarize
from trade_response_pilot import LIMIT,SECONDS,run


def inputs():
    cfg=engine.prepare({**engine.scenario_state(scenario(SEEDS['primary'])),
                        'choice_text_v2':True,'bounded_choice_notes':True})
    steps=[]
    for condition in CONDITIONS:
        authored=case(cfg,condition,'wait')
        steps.append((cfg,authored,authored['turns'][-1]['observations'][ROLE]))
    left,right=[x[2] for x in steps]
    if changed(left,right)!=[['own','food']] or live.inference_controls(left)!=live.inference_controls(right):
        raise ValueError('Harvest comparison changed menu or other observation fields')
    return steps


def register(pins):
    cases=[]
    for condition,(cfg,authored,obs) in zip(CONDITIONS,inputs()):
        outcomes={a:summarize(case(cfg,condition,a)['turns'][-1]) for a in ('harvest','scout','wait')}
        cases.append({'condition':condition,'round':obs['turn'],'seat':ROLE,'opening_food':obs['own']['food'],
                      'state_prefix':authored['turns'][-2]['checkpoint_sha256'],'observation_sha256':engine.digest(obs),
                      'prompt_sha256':engine.digest(engine.prompt(obs)),
                      'grammar_sha256':engine.digest(live.inference_controls(obs)),
                      'legal_menu_sha256':engine.digest(obs['targets']),'comparison_outcomes':outcomes})
    if (cases[0]['comparison_outcomes']['scout']['unserved_meals']!=2 or
        cases[0]['comparison_outcomes']['harvest']['unserved_meals']!=0 or
        cases[1]['comparison_outcomes']['scout']['unserved_meals']!=0):
        raise ValueError('Bad matched mechanics before model calls')
    sessions=[{'model':model,'case':i,'seed':92847}
              for model,order in [('llama3.2',(0,1)),('qwen2.5',(1,0))] for i in order]
    return {'meaning':'Exploratory fixed fresh-session change in own starting food. Not a ranking, study or efficacy claim.',
            'pins':pins,'scored_conditions':cases,'sessions':sessions,'seed':SEEDS['primary'],
            'held_out_unrun':SEEDS['held_out'],'generation_cap':LIMIT,'seconds_cap':SECONDS,
            'temperature':live.TEMPERATURE,'max_tokens':live.MAX_TOKENS,
            'scoring':'All four statuses. Exact order, allocation, whether harvest resolved and meals actually missed; same-turn commercial/food alternatives are free.'}


def resolve(raw,input_row):
    cfg,authored,obs=input_row
    prefix=authored['turns'][:-1]
    before=engine.resume(cfg,prefix)
    t=authored['turns'][-1]
    action=interpret(engine.validate(json.loads(raw),obs),obs)
    decisions=deepcopy(t['decisions']); decisions[ROLE]['action']=action
    result=engine.record(cfg,before,decisions,3)
    replay=engine.make_replay(cfg,{s:'Single choice counterfactual' for s in engine.SEATS},
                              prefix+[result],'scripted',{'purpose':'Separately recorded model choice inserted for deterministic mechanics only'})
    engine.verify(replay)
    stats=summarize(result)
    return action,replay,[{'kind':'mechanical_outcomes',**stats}]


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('mode',choices=('register','run'))
    p.add_argument('plan',type=Path)
    p.add_argument('--output',type=Path)
    a=p.parse_args()
    if not studio_host_allowed():
        p.error('Studio only')
    if subprocess.check_output(['git','status','--porcelain'],cwd=ROOT,text=True).strip():
        p.error('Use the exact clean source')
    os.umask(0o077)
    plan=register(local_pins())
    if a.mode=='register':
        with a.plan.open('x') as f: json.dump(plan,f,indent=2,sort_keys=True)
        print(engine.digest(plan))
    else:
        if not a.output or json.loads(a.plan.read_text())!=plan:
            p.error('Use the exact registered plan and new output')
        with a.plan.with_suffix('.consumed').open('x') as f: f.write(engine.digest(plan)+'\n')
        run(plan,a.output,cases_fn=inputs,resolve_fn=resolve)


if __name__=='__main__':
    main()
