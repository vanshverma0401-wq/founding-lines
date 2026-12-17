"""Authored scenario exercising timed roads, routed freight, and public reserves."""
from __future__ import annotations

import argparse
from pathlib import Path

import engine as e

EDGE = 't-06-04@t-06-05'
CANCELED = 't-17-10@t-17-11'
B_HOME = 't-17-04'
SCHEDULE = {
    1: {'a':('expand','t-06-05',2), 'b':('contribute_food',B_HOME,0),
        'c':('scout','t-06-09',1), 'd':('expand','t-17-10',2)},
    2: {'a':('build_road',EDGE,2), 'b':('reserve_hold',B_HOME,0),
        'c':('scout','t-06-06',1), 'd':('build_road',CANCELED,2)},
    3: {'a':('work_road',EDGE,2), 'c':('scout','t-06-04',1),
        'd':('cancel_road',CANCELED,0)},
    4: {'a':('work_road',EDGE,2), 'b':('reserve_meals',B_HOME,0)},
    5: {'a':('scout','t-06-06',1)},
    6: {'a':('scout','t-06-09',1), 'c':('scout','t-06-09',1)},
    7: {'a':('offer_food','c',0), 'c':('scout','t-06-06',1)},
    8: {'a':('maintain_road',EDGE,1), 'c':('accept','offer-007-a',0)},
    9: {'c':('scout','t-06-09',1)},
    10: {'a':('offer_food','c',0), 'c':('scout','t-06-06',1)},
    11: {'c':('accept','offer-010-a',0)},
}

def civic_fixture():
    config=e.scenario_state(e.load_config())
    config.update(title='Riven Vale · Roads, Freight and Reserves',extended=True,civic=True,
                  turns=34,drought_turns=[3,12],
                  route_disruptions=[{'turn':9,'edge':EDGE}])
    c=e.prepare(config)
    w=e.start(c)
    records=[]
    for i in range(c['turns']):
        active={}
        for seat in e.SEATS:
            order,target,effort = SCHEDULE.get(i+1,{}).get(seat,('none','',0))
            workers=w['seats'][seat]['workers']
            farm=0 if seat=='b' and i<4 else min(8,workers-effort)
            d={'farm':farm,'wood':workers-farm-effort,'effort':effort,'order':order,
               'target':target,'priority':'Authored civic fixture','statement':order.replace('_',' ').capitalize()}
            active[seat]={'source':'scripted','action':d,'attempts':[]}
        t=e.record(c,w,active,i)
        records.append(t)
        w=t['after']
    labels={s:'Scripted civic fixture' for s in e.SEATS}
    replay=e.make_replay(c,labels,records,'scripted',
                        {'machine':'reference-host.local','purpose':'engineering fixture (no live models)'})
    e.verify(replay)
    events=[x for row in replay['turns'] for x in row['events']]
    for kind,num in [('road_completed',1),('road_maintained',1),('road_canceled',1),
                     ('cargo_dispatched',2),('cargo_failed',1),('cargo_delivered',1),
                     ('public_contribution',1),('reserve_served',1)]:
        got=sum(x['kind']==kind for x in events)
        if got!=num:
            raise AssertionError(f'Expected {num} {kind}, got {got}; deferrals: ' +
                str([(row['turn'],x['seat'],x.get('reason')) for row in records
                     for x in row['events'] if x['kind'].endswith('_deferred')]))
    return replay

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,default=e.ROOT/'replays'/'scripted-civic.json')
    args=parser.parse_args()
    r=civic_fixture()
    e.write(r,args.output)
    print(f"{args.output.name} {r['replay_sha256']}")
