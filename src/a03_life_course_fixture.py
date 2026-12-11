"""Two-seed authored life course: recorded relocation, attempted return, and aging."""
from copy import deepcopy
import household_stress_fixture as base
import engine as e

MIGRANT=base.MIGRANT
RETURN='move-c-a-025'
PLAN=deepcopy(base.PLAN)
PLAN.update({
 12:{'c':('scout','t-06-09',1),'a':('council_fund','council-a',0)},
 13:{'c':('scout','t-06-06',1),'a':('council_propose','council-a@open_access',0)},
 16:{'a':('council_enact','council-a-013',2)},
 25:{'c':('propose_migration',MIGRANT+'@a',1)},
 26:{'a':('accept_migration',RETURN+'@a-hearth',0),'b':('accept_migration',RETURN+'@b-hearth',0)},
})

def fixture(seed,cancel=False):
    raw=base.config(seed,'stable')
    raw.update(title='Working Lands • Life course and attempted return',drought_turns=[31,42,54])
    c=e.prepare(raw);w=e.start(c);records=[]
    for i in range(c['turns']):
        n=i+1;ds={}
        for s in e.SEATS:
            order,target,effort=PLAN.get(n,{}).get(s,('none','',0))
            if cancel and n==27 and s=='c':order,target='cancel_migration',RETURN
            workers=w['seats'][s]['workers'];effort=min(effort,workers)
            desired=({1:0,2:0,3:8,4:8,5:8,6:5,7:3,8:4,9:6}.get(n,8) if s=='c' else 8)
            farm=min(desired,workers-effort)
            ds[s]={'source':'scripted','attempts':[],
                'action':dict(order=order,target=target,effort=effort,farm=farm,wood=workers-effort-farm,
                 priority='Authored life course check',statement='Paired fictional population and consent accounting.')}
        t=e.record(c,w,ds,i);records.append(t);w=t['after']
    r=e.make_replay(c,{s:'Authored population fixture' for s in e.SEATS},records,'scripted')
    e.verify(r);return r


if __name__=='__main__':
    import argparse,hashlib,json
    from collections import Counter
    from pathlib import Path
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('output',type=Path);a=p.parse_args()
    a.output.mkdir(parents=True,exist_ok=True);report=[]
    for seed in base.SEEDS:
        for cancel in (False,True):
            r=fixture(seed,cancel);name=f'scripted-a03-{seed}-'+('withdrawn' if cancel else 'aged-before-return')+'.json'
            path=a.output/name;e.write(r,path);counts=Counter(x['kind'] for t in r['turns'] for x in t['events'])
            report.append({'path':name,'seed':seed,'sha256':hashlib.sha256(path.read_bytes()).hexdigest(),
                           'replay_sha256':r['replay_sha256'],'terminal_sha256':e.digest(r['turns'][-1]['after']),
                           'return_status':r['turns'][26]['after']['migration']['requests'][RETURN]['status'],
                           'transfer_of_recorded_person':[{'turn':t['turn'],'seat':x['seat'],'event':x['kind'],'id':x['id']}
                                  for t in r['turns'] for x in t['events'] if x.get('resident')==MIGRANT],
                           'registered_births':counts['vital_birth'],'registered_lifespan_exits':counts['vital_lifespan_ended']})
    print(json.dumps({'scope':'Authored life course, not neutral model output','cases':report},indent=2))
