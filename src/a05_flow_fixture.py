"""Matched authored extraction, cargo, connected workshops and recovery."""
from infrastructure_fixture import PLAN
from economics_fixture import make_scenario, DISRUPTION
import engine as e

WOOD=(4,)*5+(1,)*15+(0,)*9
ORDER_CARGO='offer-007-c'

def run(disrupted=False):
    raw=make_scenario(interrupted=False)
    raw.update(title='Working Lands • Freight to Workshop Recovery',turns=len(WOOD),drought_turns=[],
               colonies=True,market=True,resources=True,affordance_profile=1,infrastructure={'shock_turns':[21]},
               route_disruptions=[{'turn':9,'edge':DISRUPTION}] if disrupted else [],
               contract_terms=[{'food':4,'timber':8}])
    c=e.prepare(raw);w=e.start(c);rows=[]
    for i,wanted_wood in enumerate(WOOD):
        n=i+1;ds={}
        for s in e.SEATS:
            order,target,effort=PLAN[i] if s=='a' and i<len(PLAN) else ('none','',0)
            if (s,n)==('c',7):order,target,effort='offer_timber','a@4:8',0
            if (s,n)==('a',8):order,target,effort='accept',ORDER_CARGO,0
            if (s,n)==('a',9):order,target,effort='make_fuel','t-06-04',2
            workers=w['seats'][s]['workers']
            wood=min(wanted_wood if s=='a' else 4,workers-effort)
            ds[s]={'source':'scripted','attempts':[],'action':dict(order=order,target=target,effort=effort,
                farm=workers-wood-effort,wood=wood,priority='Authored supply and industry',
                statement='Matched authored route interruption; not a model output.')}
        t=e.record(c,w,ds,i);w=t['after'];rows.append(t)
    r=e.make_replay(c,{s:'Authored fixture' for s in e.SEATS},rows,'scripted')
    e.verify(r);return r


def summary(r):
    kinds={'cargo_dispatched','cargo_failed','cargo_delivered','service_fault','service_repaired','service_off','service_on',
           'mill_produced','joinery_produced','service_paid','road_worn','road_maintained','order_deferred'}
    return {'replay_sha256':r['replay_sha256'],'scenario_sha256':r['scenario_sha256'],
            'terminal_sha256':e.digest(r['turns'][-1]['after']),
            'events':[{'turn':t['turn'],'kind':x['kind'],'id':x['id'],'seat':x['seat']} for t in r['turns']
                       for x in t['events'] if x['kind'] in kinds and x['seat']=='a'],
            'end':{'timber':r['turns'][-1]['after']['seats']['a']['timber'],
                   **{k:r['turns'][-1]['after']['market']['workshops']['a'][k] for k in ('fuel','tools')}},
            'disrupted':bool(r['scenario']['route_disruptions'])}


if __name__=='__main__':
    import argparse,json
    from pathlib import Path
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path);a=p.parse_args()
    result=[]
    for disrupted in (False,True):
        r=run(disrupted);result.append(summary(r))
        if a.output:
            a.output.mkdir(parents=True,exist_ok=True)
            e.write(r,a.output/('scripted-a05-cargo-disrupted.json' if disrupted else 'scripted-a05-cargo-recovery.json'))
    print(json.dumps({'scope':'Authored, not neutral model behavior; timber barter cargo, not sea-freight industrial loads','cases':result},indent=2))
