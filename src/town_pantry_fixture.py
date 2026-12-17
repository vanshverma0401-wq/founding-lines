"""Actual founded town, physical harvest, paid buffer and drought service."""
from copy import deepcopy
from pathlib import Path
import engine as e

HOME='t-06-04'
TILE='t-06-05'
SITE='post-'+TILE
FIELD='field-'+TILE
ROAD='t-06-04@t-06-05'
SEEDS=(448931,768202)
CASES=('funded','held','road_obstructed','unstocked')
PLAN={
 1:('scout','t-06-06',1),2:('expand',TILE,2),3:('colonize',SITE+'@a-hearth',3),
 4:('work_colony',SITE,2),5:('work_colony',SITE,2),6:('plant',TILE,2),
 7:('tend',FIELD,2),8:('tend',FIELD,2),9:('harvest',FIELD,1),
 10:('establish_town_pantry',SITE,2),11:('stock_town_pantry',SITE+'@'+FIELD,1),
 12:('stock_town_pantry',SITE+'@'+FIELD,1),
 13:('reserve_meals',HOME,0),14:('build_road',ROAD,2),15:('work_road',ROAD,2),
 16:('work_road',ROAD,2),17:('open_town_supply',SITE,1),
 21:('maintain_road',ROAD,1),
}


def run(seed,case):
    if case not in CASES:raise ValueError('Unknown pantry case')
    raw=e.scenario_state(e.load_config(e.ROOT/'scenario-completion.json'))
    raw.update(title='From scouting to a funded store and real relief',seed=seed,turns=25,drought_turns=[18,19,20,21,22],
               extended=True,civic=True,society=True,colonies=True,town_pantry=True,
               terrain_overrides={TILE:'plains'},route_disruptions=[{'turn':19,'edge':ROAD}])
    plan=deepcopy(PLAN)
    if case=='held':plan[17]=('none','',1)
    if case=='road_obstructed':plan[21]=('none','',1)
    if case=='unstocked':
        plan[11]=('none','',1);plan[12]=('none','',1)
    cfg=e.prepare(raw);world=e.start(cfg);rows=[]
    for i in range(cfg['turns']):
        t=i+1;ds={}
        for s in e.SEATS:
            order,target,effort=plan.get(t,('none','',0)) if s=='a' else ('none','',0)
            n=world['seats'][s]['workers']
            desired=({15:3,16:3,17:1,18:5,19:6,20:8,21:7,22:8}.get(t,8) if s=='a' else 8)
            farm=min(n-effort,desired)
            ds[s]={'source':'scripted','attempts':[],'action':dict(order=order,target=target,effort=effort,
                farm=farm,wood=n-farm-effort,priority='Authored funded town supply',
                statement='Scripted proof of a local physical supply chain, not model behavior.')}
        row=e.record(cfg,world,ds,i);rows.append(row);world=row['after']
    r=e.make_replay(cfg,{s:'Authored local pantry' for s in e.SEATS},rows,'scripted',
                   {'machine':'reference-host.local','case':case})
    e.verify(r);return r


if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output-dir',type=Path,required=True);a=p.parse_args()
    a.output_dir.mkdir(parents=True,exist_ok=True)
    for seed in SEEDS:
        for case in CASES:
            r=run(seed,case);f=a.output_dir/f'town-pantry-{seed}-{case}.json';e.write(r,f);print(f.name,r['replay_sha256'])
