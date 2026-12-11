"""Authored paired finite crop-crew exercising real decisions and resume."""
from host_policy import studio_host_allowed
import argparse
import json
from pathlib import Path
import socket

import engine
from farm_work_orders import START, CANCEL
from orders import interpret

ARMS=('follow','pause','cancel','decline','unfunded')


def scenario():
    raw=engine.scenario_state(engine.load_config())
    raw.update(title='An Existing Crop • Optional Field Crew', turns=7, drought_turns=[4],
               extended=True, farm_work_orders=True, affordance_profile=3,
               study_target_order='mirrored_study_v1')
    raw['founding']['food']=14
    return engine.prepare(raw)


def run(arm):
    if arm not in ARMS:raise ValueError('Unknown authored arm')
    c=scenario();w=engine.start(c);rows=[]
    for i in range(c['turns']):
        now=i+1;ds={}
        for s in engine.SEATS:
            o=engine.observe(c,w,s,i)
            labor=o['own']['workers']
            order,target,effort,farm=('none','',0,7)
            if s=='a':
                if now==1:
                    tile=o['targets']['plant'][0]
                    fid='field-'+tile
                    order,target,effort='plant',tile,2
                    if arm=='unfunded':farm=0
                elif now==2 and arm!='decline':
                    order,target,effort=START,fid,2
                    if arm=='unfunded':farm=0
                elif now==3:
                    order,effort='granary',3
                    if arm=='pause':farm=0
                elif now==4 and arm=='cancel':
                    order,target=CANCEL,fid
                elif now==(6 if arm=='pause' else 5) and arm in ('follow','pause'):
                    order,target,effort='harvest',fid,1
            raw={'order':order,'target':target,'farm':farm,'wood':labor-farm-effort,'effort':effort,
                 'priority':'Authored fixture','statement':'Predeclared test order; not a model action.'}
            ds[s]={'source':'scripted','attempts':[],'action':engine.validate(interpret(raw,o),o)}
        t=engine.record(c,w,ds,i);w=t['after'];rows.append(t)
    replay=engine.make_replay(c,{s:'Authored fixture' for s in engine.SEATS},rows,'scripted',
                              {'purpose':'matched finite field crew construction'})
    engine.verify(replay)
    for cut in (2,3,4):
        resumed=engine.resume(c,rows[:cut])
        if resumed!=rows[cut]['before']:raise AssertionError(f'Resume before round {cut+1} differs from the recorded state')
        if engine.record(c,resumed,rows[cut]['decisions'],cut)!=rows[cut]:raise AssertionError(f'Replaying round {cut+1} after resume differs')
    return replay


def evidence(replay):
    return {'replay_sha256':replay['replay_sha256'],
            'events':[{**e,'round':t['turn']} for t in replay['turns'] for e in t['events']
                      if e['seat']=='a' and e['kind'].startswith('field_')]}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('out',type=Path)
    a=p.parse_args()
    if not studio_host_allowed():raise RuntimeError('Mac Studio only')
    a.out.mkdir(mode=0o700,parents=True,exist_ok=False)
    shelf={}
    for arm in ARMS:
        r=run(arm)
        shelf[arm]=evidence(r)
        engine.write(r,a.out/(arm+'.json'))
    engine.write(shelf,a.out/'receipt.json')
    print(json.dumps(shelf,sort_keys=True))


if __name__=='__main__':main()
