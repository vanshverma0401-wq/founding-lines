"""Matched dated resident round trip and voluntary host refusal before elder transition."""
from copy import deepcopy

import a03_life_course_fixture as prior
import engine as e

MIGRANT=prior.MIGRANT
SEEDS=prior.base.SEEDS
OUTBOUND=prior.base.REQUEST
RETURN='move-c-a-023'
PROPOSAL=23
RECOVER=22
SHOCK=17
PLAN=deepcopy(prior.PLAN)
del PLAN[25], PLAN[26]
for turn in (14, 15, 17):
    PLAN[turn]={'a':('contribute_food','t-06-04',0)}
PLAN[RECOVER]={'a':('reserve_meals','t-06-04',0)}
for turn, order in ((9,'begin_study'),(10,'work_study'),(11,'work_study')):
    PLAN.setdefault(turn,{})['a']=(order,'soil_study',2)
PLAN[PROPOSAL]={'c':('propose_migration',MIGRANT+'@a',1)}
PLAN[PROPOSAL+1]={'a':('accept_migration',RETURN+'@a-hearth',0),
          'b':('accept_migration',RETURN+'@b-hearth',0)}


def fixture(seed, refused=False):
    raw=prior.base.config(seed,'stable')
    raw.update(title='Working Lands • A resident comes home',drought_turns=[31,42,54])
    c=e.prepare(raw)
    w=e.start(c)
    records=[]
    for i in range(c['turns']):
        n=i+1
        decisions={}
        for s in e.SEATS:
            order,target,effort=PLAN.get(n,{}).get(s,('none','',0))
            if refused and n==PROPOSAL+2 and s=='a':
                order,target='cancel_migration',RETURN
            workers=w['seats'][s]['workers']
            effort=min(effort,workers)
            desired=({1:0,2:0,3:8,4:8,5:8,6:5,7:3,8:4,9:6}.get(n,8) if s=='c' else 8)
            if s=='a' and n>=SHOCK and n<RECOVER:
                desired=0
            if s=='a' and RECOVER<=n<=PROPOSAL+2:
                desired=workers
            farm=min(desired,workers-effort)
            decisions[s]={'source':'scripted','attempts':[],
                'action':dict(order=order,target=target,effort=effort,farm=farm,wood=workers-effort-farm,
                 priority='Authored scheduled return',statement='Paired fictional population and host consent check.')}
        row=e.record(c,w,decisions,i)
        records.append(row)
        w=row['after']
    replay=e.make_replay(c,{s:'Authored round-trip fixture' for s in e.SEATS},records,'scripted',
                         {'machine':'reference-host.local','case':'host-withdraws' if refused else 'completed',
                          'seed':seed})
    e.verify(replay)
    return replay


def evidence(r):
    from collections import Counter
    state=r['turns'][-1]['after']
    counts=Counter(ev['kind'] for t in r['turns'] for ev in t['events'])
    return {'seed':r['runtime']['seed'],'case':r['runtime']['case'],'replay_sha256':r['replay_sha256'],
            'terminal_sha256':e.digest(state),
            'bookings':{key:state['migration']['requests'][key] for key in (OUTBOUND,RETURN)},
            'identity_history':[{'turn':t['turn'],'event':ev['kind'],'seat':ev['seat'],
                                 'request':ev.get('request'),'audience':ev.get('private_to')}
                      for t in r['turns'] for ev in t['events'] if ev.get('resident')==MIGRANT],
            'births':counts['vital_birth'],'lifespan_exits':counts['vital_lifespan_ended'],
            'seat_population':{s:q['population'] for s,q in state['seats'].items()}}


if __name__=='__main__':
    import argparse,hashlib,json
    from pathlib import Path
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('output',type=Path)
    args=p.parse_args()
    args.output.mkdir(parents=True,exist_ok=True)
    summaries=[]
    for seed in SEEDS:
        for refused in (False,True):
            r=fixture(seed,refused)
            name=f"scripted-a03-roundtrip-{seed}-{r['runtime']['case']}.json"
            path=args.output/name
            e.write(r,path)
            summaries.append({**evidence(r),'file':name,'file_sha256':hashlib.sha256(path.read_bytes()).hexdigest()})
    print(json.dumps({'scope':'Authored seed-paired residence and dated consent. Not model/provider output.',
                      'cases':summaries},indent=2,sort_keys=True))
