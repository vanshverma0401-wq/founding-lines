"""Deterministic seeded integration soak; samples legal menus, not model behavior."""
from collections import Counter
from pathlib import Path
import argparse
import hashlib
import json
import random
import time
import engine as e
from orders import choices


def scenario(seed,turns):
    d=e.scenario_state(e.load_config(e.ROOT/'scenario-linked-histories.json'))
    d.update(title=f'Fictional full integration soak {seed}',seed=seed,turns=turns,
             drought_turns=[i for i in (3,12,13,14,15,26,46,72) if i<=turns],
             credit_freeze_turns=[i for i in (6,18,49) if i<=turns],
             covenant_terms=[dict(food=1,turns=4),dict(food=2,turns=3)],
             contract_terms=[dict(food=2,timber=1),dict(food=6,timber=3)],
             price_shocks=[dict(turn=17,min_price=5)] if turns>=17 else [],
             infrastructure={'shock_turns':[i for i in (25,39,55) if i<=turns]},
             resources=True,habitat=True,heritage=True,migration=True,
             revenue=True,vital_records=True)
    d['transport']['disruptions']=[x for x in d['transport']['disruptions'] if x['turn']<=turns]
    return e.prepare(d)


def invariant(c,w,t):
    all_pop=0;all_people=set()
    tokens=w['market']['public_levy']+w['finance']['pool_tokens']+sum(x['escrow_tokens'] for x in w['market']['book'].values())
    for id,s in w['seats'].items():
        for k in ('food','timber','workers','population','shelter','open_lodging'):
            assert type(s[k]) is int and s[k]>=0,(id,k,s[k])
        assert s['food']<=s['capacity'];assert s['workers']<=s['population']
        pop=sum(x['population'] for x in w['society'][id]['cohorts'].values())
        assert pop==s['population']
        persons=set(w['generations'][id]['residents'])
        assert len(persons)==pop
        assert not all_people&persons,'same resident appeared in two seats'
        all_people.update(persons);all_pop+=pop
        groups=sum(x['members'] for x in w['units'].values() if x['seat']==id)
        assert groups==s['assigned_groups']
        assert (s['workers']+groups)<=s['population']
        assert not any(v<0 for v in w['market']['workshops'][id].values())
        tokens+=w['market']['workshops'][id]['tokens']+w['revenue']['local'][id]['treasury']['tokens']
        local=w['welfare'][id]
        assert sum(x['stock'] for x in local['stock'])<=10
        h=w['society'][id]
        assert set(h['cohorts'])==set(w['mobility'][id]['accounts'])
        assert all(x['savings']>=0 for x in w['mobility'][id]['accounts'].values())
    assert all_pop==len(all_people)
    assert tokens==48, ('fictional token ledger out of balance',tokens)
    assert all(0<=x['stock']<=18 for x in w['resources']['groves'].values())
    assert all(0<=y['quality']<=6 for y in w['habitat'].values())
    for f in w['transport']['freight'].values():
        if f['status']=='delivered':assert not f['food_reserved']
        if f['status'] in ('traveling','held'):assert f['food_reserved']==f['food']


def pick(c,w,i,s,seed):
    obs=e.observe(c,w,s,i);q=random.Random(int(e.digest([seed,i,s])[:14],16))
    names=[k for k in e.allowed_orders(obs) if choices(k,obs)]
    k=q.choice(names);t=q.choice(choices(k,obs));n=obs['own']['workers']
    min_eff=min(n,obs['rules']['cost_effort_timber'].get(k,[1,0])[0])
    x=q.randint(min_eff,min(n,max(min_eff,4))) if n else 0
    farm=q.randrange(0,n-x+1)
    return {'source':'scripted','attempts':[],'action':dict(farm=farm,wood=n-x-farm,effort=x,order=k,target=t,
                priority='Seeded menu sampling',statement='Deterministic robustness probe; not model output.')}


def run(seed,turns,selected_output=None):
    c=scenario(seed,turns);w=e.start(c);records=[];evidence=Counter();orders=Counter()
    for i in range(turns):
        ds={s:pick(c,w,i,s,seed) for s in e.SEATS}
        try:
            t=e.record(c,w,ds,i);w=t['after'];records.append(t);invariant(c,w,t)
        except (ValueError,AssertionError,IndexError,KeyError) as err:
            raise RuntimeError(f'Seed {seed}, turn {i+1}, orders {[d["action"] for d in ds.values()]}: {err}') from err
        evidence.update(v['kind'] for v in t['events']);orders.update(x['action']['order'] for x in ds.values())
    replay=e.make_replay(c,{s:'Authored robustness sampling' for s in e.SEATS},records,'scripted',
                         {'machine':'reference-host.local','purpose':'seeded test deliberately not a local model match'})
    e.verify(replay)
    if selected_output:e.write(replay,selected_output)
    return {'seed':seed,'turns':turns,'hash':replay['replay_sha256'],'last_state':records[-1]['checkpoint_sha256'],
            'event_counts':dict(evidence),'order_counts':dict(orders)}


def main():
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument('--seeds',type=int,nargs='+',required=True)
    a.add_argument('--turns',type=int,default=64)
    a.add_argument('--report',type=Path,required=True)
    b=a.parse_args();start=time.monotonic()
    results=[]
    for s in b.seeds:
        x=run(s,b.turns);results.append(x)
        e.write({'mode':'authored robustness testing; not a model comparison','results':results},b.report)
        print('Verified',s,b.turns,x['hash'],round(time.monotonic()-start,2),flush=True)

if __name__=='__main__':main()
