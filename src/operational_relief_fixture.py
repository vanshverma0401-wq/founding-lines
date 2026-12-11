"""Authored blocked civilian relief/ordinary/decline contrast; no inference."""
from host_policy import studio_host_allowed
from copy import deepcopy
import argparse
import json
from pathlib import Path
import socket

import engine
from orders import interpret
from transport_fixture import CONFIG, PLAN

CHOICES={'relief':'accept_relief','ordinary':'accept_freight','decline':'decline_freight'}
ID='freight-008-a'
N=17


def setup(blocked=True):
    raw=engine.scenario_state(engine.load_config(engine.ROOT/'scenario-completion.json'))
    ports=deepcopy(CONFIG)
    ports['reserve_freight']=True
    if not blocked:ports['disruptions']=[]
    raw.update(title='The Riven Crossing • Rainfall and Relief',turns=N,drought_turns=[15],
               society=True,civic=True,market=True,revenue=True,affordance_profile=3,transport=ports)
    return engine.prepare(raw)


def steps(choice,blocked=True):
    c=setup(blocked);w=engine.start(c);rs=[]
    for i in range(c['turns']):
        now=i+1;ds={}
        for s in engine.SEATS:
            obs=engine.observe(c,w,s,i);n=obs['own']['workers']
            order,target,effort=PLAN.get(now,{}).get(s,('none','',0))
            farm=n-3-effort
            if s=='b':
                if now==9:order,target=CHOICES[choice],ID
                if now==13:order,target='set_customs','customs-25'
                if now==14:order,target='ration_policy','reserve_first'
                if now in (12,13,14):farm=0
                if now==15:order,target,farm='reserve_meals',obs['home'],min(n,6)
                if now==16:order,target='ration_policy','balanced'
                if now==16:farm=n
            ds[s]={'source':'scripted','attempts':[],'action':engine.validate(interpret(
                dict(order=order,target=target,effort=effort,farm=farm,wood=n-farm-effort,
                     priority='Authored compound supply check',statement='Not a model decision.'),obs),obs)}
        t=engine.record(c,w,ds,i);w=t['after'];rs.append(t)
    r=engine.make_replay(c,{s:'Authored fixture' for s in engine.SEATS},rs,'scripted',
                            {'purpose':'paired household relief, disruptions and real customs'})
    engine.verify(r)
    for cut in (9,11,14,15):
        prior=engine.resume(c,rs[:cut])
        if prior!=rs[cut]['before']:raise AssertionError(f'Resume before round {cut+1} differs from the recorded state')
        if engine.record(c,prior,rs[cut]['decisions'],cut)!=rs[cut]:raise AssertionError(f'Replaying round {cut+1} after resume differs')
    return r


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('out',type=Path)
    args=parser.parse_args()
    if not studio_host_allowed():raise RuntimeError('Mac Studio only')
    args.out.mkdir(mode=0o700,parents=True,exist_ok=False)
    receipt={}
    for tag,choice,blocked in [('blocked-relief','relief',True),('blocked-ordinary','ordinary',True),
                                ('blocked-decline','decline',True),('clear-relief','relief',False)]:
        r=steps(choice,blocked)
        engine.write(r,args.out/(tag+'.json'))
        receipt[tag]={'replay_sha256':r['replay_sha256'],
                      'events':[{**e,'round':t['turn']} for t in r['turns'] for e in t['events']
                                if e['kind'] in ('freight_dispatched','freight_held','freight_declined','freight_delivered',
                                                 'customs_assessed','freight_relief_admitted','household_reserve_release')
                                or t['turn'] in (14,15,16) and e['seat']=='b' and e['kind'] in ('meals','household_workforce')]}
    engine.write(receipt,args.out/'receipt.json')
    print(json.dumps(receipt,sort_keys=True))


if __name__=='__main__':
    main()
