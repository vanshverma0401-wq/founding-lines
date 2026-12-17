"""Two towns and one deliberately scoped local pantry-dependent service."""
from copy import deepcopy
import engine
from town_pantry_fixture import PLAN as BASE, SITE, SEEDS

OTHER='post-t-06-03'


def fixture(case='care',resume_at=None):
    if case not in ('care','hold','empty','paused'):raise ValueError('Unknown town care case')
    raw=engine.scenario_state(engine.load_config(engine.ROOT/'scenario-completion.json'))
    raw.update(title='Riven Vale • Care stays in town',seed=SEEDS[0],turns=23,drought_turns=[18,19,20,21],
               extended=True,civic=True,society=True,colonies=True,town_pantry=True,town_care=1,
               terrain_overrides={'t-06-05':'plains','t-06-03':'plains'})
    plan={i:deepcopy(BASE[i]) for i in range(1,12)}
    plan.update({12:('expand','t-06-03',2),13:('colonize',OTHER+'@a-river',3),
                 14:('work_colony',OTHER,2),15:('work_colony',OTHER,2),
                 16:('open_town_care',SITE,1)})
    if case=='hold':plan[16]=('none','',1)
    if case=='empty':plan[11]=('none','',1)
    if case=='paused':plan[18]=('pause_town_care',SITE,0)
    c=engine.prepare(raw);w=engine.start(c);rows=[]
    for i in range(c['turns']):
        if i==resume_at:w=engine.resume(c,rows)
        n=i+1;ds={}
        for s in engine.SEATS:
            workers=w['seats'][s]['workers']
            order,target,effort=plan.get(n,('none','',0)) if s=='a' else ('none','',0)
            if s=='c' and n in (1,2):order,target,effort='scout',('t-06-09','t-06-06')[n-1],1
            if s=='d' and n==16:order,target,effort='open_town_care',SITE,1
            f=min(workers-effort,({15:3,16:3,17:1,18:5,19:6,20:8,21:7,22:8}.get(n,8) if s=='a' else 8))
            ds[s]={'source':'scripted','attempts':[],'action':dict(order=order,target=target,farm=f,
                wood=workers-f-effort,effort=effort,priority='Authored town care',statement='Fictional access, not model behavior.')}
        row=engine.record(c,w,ds,i);w=row['after'];rows.append(row)
    r=engine.make_replay(c,{s:'Authored fixture' for s in engine.SEATS},rows,'scripted',
                   {'machine':'reference-host.local','purpose':'Earmarked colony meal access with no model calls'})
    engine.verify(r);return r


if __name__=='__main__':
    import argparse
    from pathlib import Path
    p=argparse.ArgumentParser();p.add_argument('case',choices=('care','hold','empty','paused'))
    p.add_argument('--resume-at',type=int);p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();r=fixture(a.case,a.resume_at);engine.write(r,a.output);print(r['replay_sha256'])
