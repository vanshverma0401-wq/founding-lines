"""Authored economy and interruption patterns; not a neutral/model trial."""
from copy import deepcopy
import engine as e

FARM='t-07-04'
DRY='t-05-11'
SUSPENDED='t-18-04'
DISRUPTION='t-06-04@t-06-05'


def make_scenario(seed=448931, interrupted=True):
    c=e.scenario_state(e.load_config())
    c.update(title='Economic openings • authored charter and crop',seed=seed,turns=36,drought_turns=[3,12,21],
             extended=True,civic=True,society=True,diplomacy=True,
             contract_terms=[{'food':2,'timber':1},{'food':4,'timber':2},{'food':6,'timber':3}],
             route_disruptions=[{'turn':5,'edge':DISRUPTION}] if interrupted else [],
             economic_play={'public_land_charts':[
                 {'parties':['a','c'],'path':[e.tile_id(6,y) for y in range(4,12)]},
                 {'parties':['b','d'],'path':[e.tile_id(17,y) for y in range(4,12)]},
             ]})
    return c


STEPS={
    1:{'a':('plant_cycle',FARM,2,6),'c':('plant_cycle',DRY,2,6),
       'b':('plant_cycle',SUSPENDED,2,6)},
    2:{'a':('reserve_meals','t-06-04',0,6),'b':('none','',0,0),'c':('offer_timber','a@2:1',0,8)},
    3:{'a':('counter_barter','offer-002-c@4:2',0,7),'b':('stop_cycle','field-'+SUSPENDED,0,8)},
    4:{'c':('accept','offer-003-a',0,8),'b':('tend','field-'+SUSPENDED,2,8)},
    5:{'b':('tend','field-'+SUSPENDED,2,8)},
    6:{'b':('harvest','field-'+SUSPENDED,1,7),'a':('offer_food','c@6:3',0,8)},
    7:{'c':('accept','offer-006-a',0,7)},
}


def run(seed=448931,interrupted=True):
    c=e.prepare(make_scenario(seed,interrupted)); w=e.start(c); records=[]
    for i in range(c['turns']):
        decisions={}
        for s in e.SEATS:
            workers=w['seats'][s]['workers']
            order,target,effort,want=STEPS.get(i+1,{}).get(s,('none','',0,8))
            farm=min(want,workers-effort);wood=workers-farm-effort
            decisions[s]={'action':{'order':order,'target':target,'farm':farm,'wood':wood,'effort':effort,
                                     'priority':'Authored economy mechanics','statement':'Fixture, not model preference.'},
                          'attempts':[],'source':'scripted'}
        row=e.record(c,w,decisions,i)
        records.append(row);w=row['after']
    replay=e.make_replay(c,{s:'Authored economic fixture' for s in e.SEATS},records,'scripted',
                         {'machine':'reference-host.local','purpose':'same-turn agricultural work plus commerce; single stock settlement'})
    e.verify(replay)
    return replay


if __name__=='__main__':
    import argparse
    from pathlib import Path
    ap=argparse.ArgumentParser();ap.add_argument('--seed',type=int,default=448931)
    ap.add_argument('--no-interruption',action='store_true');ap.add_argument('--output',type=Path)
    opts=ap.parse_args();r=run(opts.seed,not opts.no_interruption); print(r['replay_sha256'])
    if opts.output:
        e.write(r,opts.output)
    for t in r['turns']:
        for ev in t['events']:
            if ev['kind'] in ('field_harvested','offer_posted','cargo_dispatched','cargo_delivered','cargo_failed'):
                print(t['turn'],ev['seat'],ev['kind'],ev.get('food',ev.get('food_delivered')),ev.get('cargo'),ev.get('eta_turn'))
