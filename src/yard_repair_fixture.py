"""Scripted paid freight substitute for a shocked fictional supply workshop."""
from host_policy import studio_host_allowed
import argparse
from copy import deepcopy
import json
from pathlib import Path
import socket

import engine
from infrastructure import YARD_REPAIR
from orders import interpret
from workshop_freight_fixture import BASE, config as freight_config

ARMS=('repair','refuse-repair','no-freight','later-shock')
HUB='hub-b'; HOME='t-13-03'; TOWN='post-t-14-03'; ROAD='t-13-03@t-14-03'
B={
    1:('make_fuel',HOME,2),6:('expand','t-14-03',2),
    7:('colonize',TOWN+'@b-hearth',3),8:('work_colony',TOWN,2),9:('work_colony',TOWN,2),
    10:('make_tools',HOME,3),11:('build_road',ROAD,2),12:('work_road',ROAD,2),15:('work_road',ROAD,2),
    16:('make_tools',HOME,3),17:('make_fuel',HOME,2),18:('install_hub','home-b',3),
    19:('maintain_road',ROAD,1),20:('install_mill',TOWN,2),21:('make_fuel',HOME,2),
    23:(YARD_REPAIR,HUB,3),24:('maintain_road',ROAD,1),25:(YARD_REPAIR,HUB,3),
    27:('maintain_road',ROAD,1),
}


def run(arm,drought=()):
    """drought: optional rounds of scenario drought layered on the same shock (default none)."""
    if arm not in ARMS:raise ValueError('Unknown authored arm')
    raw=engine.scenario_state(freight_config('held'))
    raw.update(title='Industrial Recovery • Received Yard Timber',turns=28,colonies=True,
               infrastructure={'shock_turns':[22,26] if arm=='later-shock' else [22],'yard_repair':True})
    raw['terrain_overrides']['t-14-03']='plains'
    if drought:raw['drought_turns']=sorted(drought)
    c=engine.prepare(raw);w=engine.start(c);rows=[]
    for i in range(c['turns']):
        now=i+1;ds={}
        for s in engine.SEATS:
            o=engine.observe(c,w,s,i);n=o['own']['workers']
            planned=B.get(now,BASE.get(now,{}).get(s,('none','',0))) if s=='b' else BASE.get(now,{}).get(s,('none','',0))
            if s=='b' and (now==25 and arm=='refuse-repair' or now==14 and arm=='no-freight'):
                planned=('none','',0)
            order,k,eff=planned;wood=min(n-eff,3)
            a=dict(order=order,target=k,effort=eff,wood=wood,farm=n-eff-wood,
                   priority='Authored industrial recovery',statement='Fictional scripted check, no inference.')
            try:
                a=engine.validate(interpret(a,o),o)
            except ValueError as e:
                raise ValueError(f'{now}/{s} {order} {k}: {e}') from e
            ds[s]={'source':'scripted','attempts':[],'action':a}
        t=engine.record(c,w,ds,i);rows.append(t);w=t['after']
    r=engine.make_replay(c,{s:'Authored fixture' for s in engine.SEATS},rows,'scripted',
                           {'purpose':'compound chartered freight interruption and industrial restoration'})
    engine.verify(r)
    for cut in (16,22,24,25,26):
        resumed=engine.resume(c,rows[:cut])
        if resumed!=rows[cut]['before']:raise AssertionError(f'Resume before round {cut+1} differs from the recorded state')
        if engine.record(c,resumed,rows[cut]['decisions'],cut)!=rows[cut]:raise AssertionError(f'Replaying round {cut+1} after resume differs')
    return r


def extract(r):
    return {'replay_sha256':r['replay_sha256'],
            'events':[dict(e,round=t['turn']) for t in r['turns'] for e in t['events']
              if e['kind'].startswith(('freight_','workshop_freight')) or
                 e['seat']=='b' and e.get('module')=='infrastructure']}


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('out',type=Path);a=p.parse_args()
    if not studio_host_allowed():raise RuntimeError('Mac Studio only')
    a.out.mkdir(parents=True,exist_ok=False,mode=0o700)
    proof={}
    for arm in ARMS:
        r=run(arm);proof[arm]=extract(r)
        engine.write(r,a.out/(arm+'.json'))
    engine.write(proof,a.out/'receipt.json')
    print(json.dumps(proof,sort_keys=True))


if __name__=='__main__':
    main()
