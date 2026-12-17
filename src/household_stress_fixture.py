"""Held-out matched worlds: consent, shelter, and depleted household/arrival stock."""
from pathlib import Path
import engine as e

SEEDS=(601234,721418)
CASES=('stable','shock','reserves','crowded')
MIGRANT='resident-a-0001'
REQUEST='move-a-c-004'
HOST='t-06-11'
PLAN={
    1:{'a':('scout','t-06-06',1),'c':('council_fund','council-c',0)},
    2:{'a':('scout','t-06-09',1),'c':('council_propose','council-c@open_access',0)},
    3:{'c':('contribute_food',HOST,0)},
    4:{'a':('propose_migration',MIGRANT+'@c',1)},
    5:{'c':('build_sanitation',HOST,2)},
    6:{'c':('council_enact','council-c-002',2)},
    7:{'c':('accept_migration',REQUEST+'@c-hearth',0)},
    9:{'c':('establish_garden',HOST,2)},
    10:{'c':('tend_garden',HOST,2)},
    11:{'c':('tend_garden',HOST,2)},
}

def config(seed,case):
    raw=e.scenario_state(e.load_config())
    raw.update(title='Matched household relief and dated relocation',seed=seed,turns=61,
        drought_turns=([8] if case in ('shock','reserves') else [])+[19,31,42,54],extended=True,society=True,
        civic=True,ecology=True,welfare=True,institutions=True,generations=True,vital_records=True,
        mobility=True,diplomacy=True,migration=True)
    return raw


def run(seed,case):
    c=e.prepare(config(seed,case));w=e.start(c);records=[]
    for i in range(c['turns']):
        turn=i+1;rows={}
        for s in e.SEATS:
            kind,target,effort=PLAN.get(turn,{}).get(s,('none','',0))
            if case=='reserves' and s=='c' and turn==4:kind,target='reserve_meals',HOST
            workers=w['seats'][s]['workers'];effort=min(effort,workers)
            desired=({1:0,2:0,3:8,4:8,5:8,6:5,7:3,8:4,9:6}.get(turn,8) if s=='c' else 8)
            if case=='crowded' and s=='c' and turn==8:desired=6
            farm=min(desired,workers-effort)
            rows[s]={'source':'scripted','attempts':[],'action':dict(order=kind,target=target,effort=effort,
                farm=farm,wood=workers-effort-farm,priority='Authored household migration stress',
                statement='Matched authored rule check, not model output.')}
        t=e.record(c,w,rows,i);records.append(t);w=t['after']
    r=e.make_replay(c,{s:'Authored household stress fixture' for s in e.SEATS},records,'scripted',
          {'machine':'reference-host.local','purpose':'post-consent food reserves and lived headcount over age transitions',
           'seed':seed,'case':case})
    e.verify(r);return r


def summarize(r):
    t=r['turns'][7];a=t['after']
    moves=a['migration']['requests'].get(REQUEST,{})
    ev=lambda k,s='c':[e for e in t['events'] if e['seat']==s and e['kind']==k]
    meal=ev('meals')[0]
    return {'case':r['runtime']['case'],'seed':r['runtime']['seed'],'replay':r['replay_sha256'],
            'host_harvest_index':t['harvest'],'arrival_status':moves.get('status'),'arrival_fee':moves.get('host_food_paid',0),
            'reasons':moves.get('reason'),'failure_codes':moves.get('failure_codes',[]),
            'arrival_public_meals':meal['public_food'],'arrival_unfed':meal['unfed'],
            'arrival_population':a['seats']['c']['population'],'arrival_civil_workers':a['seats']['c']['workers'],
            'arrival_open_shelter':a['seats']['c']['open_lodging'],'arrival_food_left':a['seats']['c']['food'],
            'arrival_welfare_strain':{x:q['strain'] for x,q in a['welfare']['c']['cohorts'].items()},
            'arrival_public_reserve':a['civic']['reserves']['c']['food'],
            'final_population':r['turns'][-1]['after']['seats']['c']['population']}


if __name__=='__main__':
    import argparse,json
    p=argparse.ArgumentParser();p.add_argument('--seed',type=int,choices=SEEDS);p.add_argument('--case',choices=CASES)
    p.add_argument('--output-dir',type=Path);a=p.parse_args();out=[]
    for seed in (a.seed,) if a.seed else SEEDS:
        for case in (a.case,) if a.case else CASES:
            r=run(seed,case);out.append(summarize(r))
            if a.output_dir:
                a.output_dir.mkdir(parents=True,exist_ok=True);e.write(r,a.output_dir/f'household-{seed}-{case}.json')
    print(json.dumps(out,indent=2,sort_keys=True))
