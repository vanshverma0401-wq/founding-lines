"""One-shot paid-free local behavior check on matched authored offer opportunities."""
from host_policy import studio_host_allowed
import argparse
import json
import os
from pathlib import Path
import socket
import subprocess
import time

import engine
from feature_choice_pilot import ROOT, MODELS, local_pins
import live
from orders import interpret
from barter_collateral_fixture import row, choose, reconcile
from studio_timed_lease import acquire
from trade_value_fixture import candidates, PRICES, RECIPIENT, OFFER, receipt

SEED=28831
LIMIT=4
SECONDS=25
KINDS={'cargo_dispatched','cargo_delivered','barter_declined','barter_countered',
       'barter_collateral_released','offer_expired','order_deferred'}


def registration(pins):
    controls=receipt()
    cases=[]
    for price,(cfg,posted,o) in zip(PRICES,candidates()):
        q=o['affordances']['barter_offers'][OFFER]
        if not all(any(z['price']==price and z['response']==k and
                       (bool(z['delivery']) if k=='accept' else bool(z['escrow_returns']))
                       for z in controls['cases']) for k in ('accept','decline_barter','none')):
            raise ValueError('Scripted branch not mechanically valid')
        cases.append({'price':price,'seat':RECIPIENT,'round':o['turn'],'offer':OFFER,
                      'shown':q,'other_targets':o['targets'],
                      'opening_own':o['own'],'observation':engine.digest(o),
                      'rules':engine.digest(engine.scenario_state(cfg)),
                      'prefix':posted['checkpoint_sha256'],
                      'prompt':engine.digest(engine.prompt(o)),
                      'grammar':engine.digest(live.inference_controls(o)),
                      'scripted_controls':{x['response']:x['replay_sha256'] for x in controls['cases'] if x['price']==price}})
    q,m='qwen2.5','llama3.2'
    return {'meaning':'Exploratory offered price plus complementary counterquote. Not a pure price effect, strategy ranking, or full match.',
            'cases':cases,'pins':pins,'seconds_cap_per_call':SECONDS,'generation_cap':LIMIT,
            'sessions':[{'model':m,'case':0,'seed':SEED},{'model':m,'case':1,'seed':SEED},
                        {'model':q,'case':1,'seed':SEED},{'model':q,'case':0,'seed':SEED}],
            'generation':{'temperature':live.TEMPERATURE,'max_tokens':live.MAX_TOKENS,'retry':False},
            'peer_followup':'All other choices are scripted unchanged; the model chooses one action. Outcomes then advance deterministically.',
            'outcomes':'Report all called observations and statuses; acceptance, declined, countered or alternative; offer-linked dispatch/delivery checked separately. Nothing chosen is not a provider error.'}


def resolve(model_output, case):
    cfg,posted,o=case
    action=interpret(engine.validate(json.loads(model_output),o),o)
    choices={s:choose(posted['after'],s) for s in engine.SEATS}
    # This replay mechanic is scripted at the engine boundary, but the original
    # model output and native interface are preserved separately in the receipt.
    choices[RECIPIENT]['action']=action
    first=engine.record(cfg,posted['after'],choices,1)
    reconcile(first)
    history=[posted,first]
    for i in range(2,cfg['turns']):
        q=row(cfg,history[-1]['after']);reconcile(q);history.append(q)
    replay=engine.make_replay(cfg,{s:'Single choice counterfactual' for s in engine.SEATS},history,'scripted')
    engine.verify(replay)
    events=[{'round':t['turn'],**e} for t in history[1:] for e in t['events']
            if e['kind'] in KINDS and (
            OFFER in (e.get('offer'),e.get('cargo')) or
            (e['kind']=='order_deferred' and e['seat']==RECIPIENT and t['turn']==2))]
    return action,replay,events


def run(plan,out,*,cases_fn=candidates,resolve_fn=resolve):
    out.mkdir(exist_ok=False,mode=0o700)
    samples=[]
    def save():
        live.atomic({'host':socket.gethostname(),'plan_sha256':engine.digest(plan),'samples':samples},out/'receipt.json')
    save()
    cases=cases_fn()
    with acquire(ROOT.parent):
        for model in ('llama3.2','qwen2.5'):
            with live.server(model,out/'local-logs',weight_path=plan['pins']['weights'][model]['path'],
                             native_binary=plan['pins']['native']) as base:
                for session in (s for s in plan['sessions'] if s['model']==model):
                    _,_,o=cases[session['case']]
                    sample={**session,'status':'started'};samples.append(sample);save()
                    start=time.monotonic()
                    try:
                        prompt=live.fetch(base,'/apply-template',{'messages':[{'role':'user','content':engine.prompt(o)}]},timeout=6)['prompt']
                        sample['rendered_prompt_sha256']=engine.digest(prompt)
                        sample['status']='generation_requested';save()
                        seconds=SECONDS-(time.monotonic()-start)
                        if seconds<=0:
                            raise TimeoutError('No time left before generation')
                        response=live.fetch(base,'/completion',{'prompt':prompt,**live.inference_controls(o),
                                            'seed':session['seed'],'temperature':live.TEMPERATURE,
                                            'n_predict':live.MAX_TOKENS,'stream':False,'cache_prompt':False},
                                            timeout=seconds)['content']
                        sample['model_output']=response
                        sample['seconds']=round(time.monotonic()-start,4)
                        if sample['seconds']>SECONDS:
                            raise TimeoutError('Late output; not resolved')
                    except Exception as e:
                        sample.update(status='delivery_error',reason=f'{type(e).__name__}: {str(e)[:220]}')
                        save();continue
                    try:
                        action,replay,events=resolve_fn(response,cases[session['case']])
                    except Exception as e:
                        sample.update(status='invalid_or_resolution_error',reason=f'{type(e).__name__}: {str(e)[:220]}')
                        save();continue
                    engine.write(replay,out/f'control-{model}-{session["case"]}.json')
                    sample.update(status='valid_choice',action=action,counterfactual_replay=replay['replay_sha256'],events=events)
                    save()
    if len(samples)!=LIMIT:
        raise ValueError('Missing registered trials')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('mode',choices=('register','run'))
    p.add_argument('plan',type=Path)
    p.add_argument('--output',type=Path)
    a=p.parse_args()
    if not studio_host_allowed():
        p.error('Studio only; local inference')
    if subprocess.check_output(['git','status','--porcelain'],cwd=ROOT,text=True).strip():
        p.error('Pin clean source before registration or inference')
    os.umask(0o077)
    plan=registration(local_pins())
    if a.mode=='register':
        with a.plan.open('x') as f: json.dump(plan,f,sort_keys=True,indent=2)
        print(engine.digest(plan))
    else:
        if not a.output or json.loads(a.plan.read_text())!=plan:
            p.error('Require exact prior registration and fresh output location')
        with a.plan.with_suffix('.consumed').open('x') as f: f.write(engine.digest(plan)+'\n')
        run(plan,a.output)


if __name__=='__main__':
    main()
