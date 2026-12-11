"""Matched authored welfare investments, custody and household recovery."""
from household_stress_fixture import PLAN, SEEDS, HOST, REQUEST, config
import engine as e

COHORTS=('c-hearth','c-river')

def fixture(seed, sanitation=True, distribute=True, *, shortage=False):
    raw=config(seed,'shock' if shortage else 'stable')
    raw.update(title='Working Lands • Sanitation and Served Variety',turns=18,
               drought_turns=[8] if shortage else [])
    c=e.prepare(raw);w=e.start(c);records=[]
    for i in range(c['turns']):
        n=i+1;ds={}
        for s in e.SEATS:
            order,target,effort=PLAN.get(n,{}).get(s,('none','',0))
            if s=='c' and n==5 and not sanitation:order,target='none',''
            if s=='c' and n==8 and not distribute:order,target='variety_policy','hold'
            # These illegal/inadequate orders occur under every treatment.
            if s=='b' and n==9:order,target,effort='tend_garden',HOST,2
            if s=='c' and n==13:order,target,effort='tend_garden',HOST,1
            workers=w['seats'][s]['workers'];effort=min(effort,workers)
            desired=({1:0,2:0,3:8,4:8,5:8,6:5,7:3,8:4,9:6}.get(n,8) if s=='c' else 8)
            farm=min(desired,workers-effort)
            ds[s]={'source':'scripted','attempts':[],
                'action':dict(order=order,target=target,effort=effort,farm=farm,wood=workers-effort-farm,
                 priority='Authored welfare comparison',statement='Matched fictional household and provision check.')}
        t=e.record(c,w,ds,i);records.append(t);w=t['after']
    r=e.make_replay(c,{s:'Authored welfare fixture' for s in e.SEATS},records,'scripted')
    e.verify(r);return r


def summary(r):
    series=[]
    for t in r['turns']:
        if t['turn']<8:continue
        a=t['after'];m=next(ev for ev in t['events'] if ev['seat']=='c' and ev['kind']=='meals')
        welfare=a['welfare']['c'];series.append({
            'turn':t['turn'],'calorie_food_paid':m['food'],'unfed':m['unfed'],
            'sanitation':a['ecology']['services']['c']['sanitation'],
            'reserved_variety':sum(b['stock'] for b in welfare['stock']),
            'cohorts':{g:{k:welfare['cohorts'][g][k] for k in ('strain','variety','shortfall','served_meals')} for g in COHORTS},
            'worker_count':a['seats']['c']['workers']})
    r8=r['turns'][7]['after']['migration']['requests'][REQUEST]
    return {'replay_sha256':r['replay_sha256'],'scenario_sha256':r['scenario_sha256'],
            'terminal_sha256':e.digest(r['turns'][-1]['after']),'arrival_outcome':r8['status'],
            'arrival_fee':r8.get('host_food_paid',0),'arrival_failure_codes':r8.get('failure_codes',[]),'timeline':series}


if __name__=='__main__':
    import argparse,json
    from pathlib import Path
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path);a=p.parse_args();rows=[]
    for seed in SEEDS:
        for s,v,dry in ((1,1,0),(1,0,0),(0,1,0),(0,0,0),(1,1,1)):
            r=fixture(seed,bool(s),bool(v),shortage=bool(dry))
            name=f'a04-{seed}-sanitation{s}-distribute{v}-shortage{dry}.json'
            rows.append({'file':name,'seed':seed,'sanitation':bool(s),'distribute':bool(v),'shortage':bool(dry),**summary(r)})
            if a.output:a.output.mkdir(parents=True,exist_ok=True);e.write(r,a.output/name)
    print(json.dumps({'scope':'Authored fictional service-strain index and household outcomes; not medical evidence or model behavior.',
                      'cases':rows},indent=2))
