"""Authored compound chains, with matched interruption/refusal controls."""
from pathlib import Path
from copy import deepcopy
import engine as e
from economics_fixture import make_scenario
from infrastructure_fixture import PLAN as INDUSTRY, ROAD, COLONY

START=40
A='t-06-04'; C='t-06-11'
CARGO='offer-007-c'
ROUTES={
    'completed':False,'interrupted':True,
}


def simulate(raw,plan,desired,kind):
    cfg=e.prepare(raw);w=e.start(cfg);records=[]
    for i in range(cfg['turns']):
        ts={}
        for s in e.SEATS:
            k,x,eff=plan.get(i+1,{}).get(s,('none','',0))
            n=w['seats'][s]['workers'];eff=min(eff,n);wood=min(n-eff,desired(i+1,s,w,eff))
            ts[s]={'source':'scripted','attempts':[],'action':dict(
                       order=k,target=x,effort=eff,wood=wood,farm=n-eff-wood,
                       priority='Authored causal chain',
                       statement='Scripted acceptance path, not a model decision.')}
        row=e.record(cfg,w,ts,i);records.append(row);w=row['after']
    out=e.make_replay(cfg,{s:'Authored integration fixture' for s in e.SEATS},records,'scripted',
             {'machine':'reference-host.local','purpose':'causal cross-ledger consequences','case':kind})
    e.verify(out);return out


def freight(case,seed=132422):
    interrupted=ROUTES[case]; c=make_scenario(seed,False)
    c.update(title='Freight after a fictional service shock',turns=32,
             drought_turns=[],market=True,colonies=True,affordance_profile=2,
             infrastructure={'shock_turns':[22]},
             terrain_overrides={e.tile_id(x,y):'plains' for x in (6,17) for y in range(5,11)},
             contract_terms=[{'food':6,'timber':8}],
             route_disruptions=[{'turn':9,'edge':ROAD}] if interrupted else [])
    c['founding']['timber']=START
    plan={t:{'a':o} for t,o in enumerate(INDUSTRY[:7],1)}
    plan[7]['c']=('offer_timber','a@6:8',0)
    plan[8]={'a':('accept',CARGO,0)}
    for t,o in enumerate(INDUSTRY[7:20],9):plan[t]={'a':o}
    plan[23]={'a':('maintain_road',ROAD,1)}
    plan[24]={'a':('repair_hub','hub-a',2)}
    plan[25]={'a':('make_fuel',A,2)}
    plan[26]={'a':('maintain_road',ROAD,1)}
    return simulate(c,plan,lambda t,s,w,eff:0 if s=='a' else 4,'freight-'+case)


def partner(case,seed=132422):
    if case not in ('honored','missed'):raise ValueError('Unknown covenant case')
    c=e.scenario_state(e.load_config())
    c.update(title='Known partners and committed emergency meals',seed=seed,turns=16,
             extended=True,civic=True,society=True,ecology=True,welfare=True,diplomacy=True,affordance_profile=2,
             covenant_terms=[{'food':4,'turns':2}],drought_turns=[5])
    plan={
      1:{'a':('scout','t-06-06',1)},
      2:{'a':('scout','t-06-09',1),'c':('reserve_meals',C,0)},
      3:{'a':('offer_covenant','c@4:2',0),'c':('contribute_food',C,0)},
      4:{'c':('accept_covenant','covenant-003-a',0)},
      5:{'a':('honor_covenant','covenant-003-a',0)} if case=='honored' else {},
      6:{'a':('honor_covenant','covenant-003-a',0)},
    }
    def wood(t,s,w,eff):
        return max(0,w['seats'][s]['workers']-eff-{1:0,2:0,3:8,4:6,5:3}.get(t,8)) if s=='c' else 3
    return simulate(c,plan,wood,'agreement-'+case)


if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser();p.add_argument('--output-dir',type=Path);p.add_argument('--seed',type=int,default=132422);a=p.parse_args()
    for name,kind,r in ([(k,'freight',freight(k,a.seed)) for k in ROUTES]+
                        [(k,'agreement',partner(k,a.seed)) for k in ('honored','missed')]):
        if a.output_dir:
            a.output_dir.mkdir(exist_ok=True,parents=True);e.write(r,a.output_dir/f'{kind}-{name}-{a.seed}.json')
        print(kind,name,r['replay_sha256'])
        for t in r['turns']:
            for x in t['events']:
                if x['kind'].startswith(('cargo_','road_','service_','mill_','joinery_','order_deferred','covenant_',
                                         'household_reserve_release')):
                    print(t['turn'],x['seat'],x['kind'],x.get('deltas'),x.get('reason'),
                          t['after']['seats']['a']['timber'])
