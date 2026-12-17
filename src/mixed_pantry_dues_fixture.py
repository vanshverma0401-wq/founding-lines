"""Paired real town food, local token exchange and protected dues, without provider calls."""
from copy import deepcopy
from pathlib import Path
import json

import engine as e
import town_pantry_fixture as pantry

SEEDS=pantry.SEEDS
SITE=pantry.SITE

def run(seed, held=False):
    raw=e.scenario_state(e.load_config(e.ROOT/'scenario-completion.json'))
    raw.update(title='Food stays food: town pantry, exchange and dues',seed=seed,turns=25,
               drought_turns=[18,19,20,21,22],extended=True,civic=True,society=True,colonies=True,
               town_pantry=True,market=True,revenue=True,affordance_profile=3,
               terrain_overrides={pantry.TILE:'plains'},
               route_disruptions=[{'turn':19,'edge':pantry.ROAD}])
    plan=deepcopy(pantry.PLAN)
    if held:plan[17]=('none','',1)
    plan.update({18:('set_public_dues','dues-2',0),19:('market_bid','fuel@8',0)})
    cfg=e.prepare(raw);w=e.start(cfg);rows=[]
    for i in range(cfg['turns']):
        t=i+1;ds={}
        for s in e.SEATS:
            order,target,eff=plan.get(t,('none','',0)) if s=='a' else ('none','',0)
            if s=='c' and t==18:order,target,eff='make_fuel','t-06-11',2
            if s=='c' and t==20:order,target='market_ask','fuel@8'
            if s=='b' and t==18:order,target='open_town_supply',SITE
            if s=='b' and t==20:
                [target]=[k for k,v in w['market']['book'].items() if v['seat']=='a']
                order='market_cancel'
            n=w['seats'][s]['workers']
            desired=({15:3,16:3,17:1,18:5,19:6,20:8,21:7,22:8}.get(t,8) if s=='a' else 8)
            farm=min(n-eff,desired)
            ds[s]={'source':'scripted','attempts':[],'action':dict(order=order,target=target,effort=eff,
                farm=farm,wood=n-farm-eff,priority='Authored mixed-account check',
                statement='Authored game-market and town food check, no provider output.')}
        row=e.record(cfg,w,ds,i); rows.append(row);w=row['after']
    r=e.make_replay(cfg,{s:'Authored fixture' for s in e.SEATS},rows,'scripted',
                    {'machine':'reference-host.local','seed':seed,'arm':'held' if held else 'released'})
    e.verify(r)
    return r

if __name__=='__main__':
    import argparse,hashlib
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('output',type=Path);a=p.parse_args()
    a.output.mkdir(parents=True,exist_ok=True)
    summaries=[]
    for seed in SEEDS:
        for held in (False,True):
            r=run(seed,held); stem=f"mixed-pantry-dues-{seed}-{r['runtime']['arm']}.json"
            path=a.output/stem;e.write(r,path)
            summaries.append({**r['runtime'],'filename':stem,'file_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),
              'replay_sha256':r['replay_sha256'],'terminal_sha256':e.digest(r['turns'][-1]['after']),
              'account_events':[{'turn':t['turn'],**x} for t in r['turns'] for x in t['events'] if
                  (x['seat']=='a' and x['kind'] in ('meals','town_pantry_stocked','town_pantry_dispatched',
                   'town_pantry_supply_blocked','public_dues','household_reserve_release') and t['turn']>=10)
                  or x['kind'] in ('market_filled','town_pantry_deferred')
                  or x['kind']=='order_deferred' and x['seat']=='b' and t['turn']==20]})
    print(json.dumps({'cases':summaries},sort_keys=True,indent=2))
