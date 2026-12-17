"""Two same-seat founded towns with separate ledgers; authored only."""
from copy import deepcopy
import engine

FIRST='post-t-06-05'
SECOND='post-t-06-03'
PLAN={
 1:('expand','t-06-05',2),2:('colonize',FIRST+'@a-hearth',3),
 3:('work_colony',FIRST,2),4:('work_colony',FIRST,2),
 5:('expand','t-06-03',2),6:('colonize',SECOND+'@a-river',3),
 7:('work_colony',SECOND,2),8:('work_colony',SECOND,2),
 9:('fund_town_works',FIRST,0),10:('fund_town_works',SECOND,0),
 11:('start_shelter_wing',FIRST,0),12:('work_shelter_wing',FIRST,2),
 13:('cancel_shelter_wing',FIRST,0),14:('start_shelter_wing',FIRST,0),
 15:('fund_town_works',FIRST,0),16:('start_shelter_wing',FIRST,0),
 17:('work_shelter_wing',FIRST,2),18:('work_shelter_wing',FIRST,2),
 19:('repair_shelter_wing',FIRST,2),20:('repair_shelter_wing',FIRST,2),
 21:('start_shelter_wing',SECOND,0),22:('work_shelter_wing',SECOND,2),
 23:('work_shelter_wing',SECOND,2),
}


def fixture(*,repair=True,resume_at=None):
    data=engine.scenario_state(engine.load_config(engine.ROOT/'scenario-completion.json'))
    data.update(title='Riven Vale • Two town works',turns=24,drought_turns=[],extended=True,
                society=True,colonies=True,town_services={'fault_turns':[19]})
    c=engine.prepare(data);w=engine.start(c);rows=[]
    plan=deepcopy(PLAN)
    # Keep labor and endowments the same in the paired omitted-authorization case.
    if not repair:plan[20]=('none','',2)
    for i in range(c['turns']):
        if resume_at==i:w=engine.resume(c,rows)
        ds={}
        for s in engine.SEATS:
            order,target,effort=plan.get(i+1,('none','',0)) if s=='a' else ('none','',0)
            if s=='c' and i in (0,1):order,target,effort='scout',('t-06-09','t-06-06')[i],1
            if s=='c' and i==19:order,target,effort='repair_shelter_wing',FIRST,2
            n=w['seats'][s]['workers'];wood=min(3,n-effort)
            ds[s]={'source':'scripted','attempts':[],'action':dict(order=order,target=target,effort=effort,
                farm=n-wood-effort,wood=wood,priority='Authored town budget',statement='Authored housing evidence, not model behavior.')}
        row=engine.record(c,w,ds,i);w=row['after'];rows.append(row)
    r=engine.make_replay(c,{s:'Authored fixture' for s in engine.SEATS},rows,'scripted',
                         {'machine':'reference-host.local','purpose':'Two separate historical budgets, cancellation, fault and repair'})
    engine.verify(r)
    return r


if __name__=='__main__':
    import argparse
    from pathlib import Path
    p=argparse.ArgumentParser()
    p.add_argument('--without-repair',action='store_true')
    p.add_argument('--resume-at',type=int)
    p.add_argument('--output',type=Path,required=True)
    a=p.parse_args()
    r=fixture(repair=not a.without_repair,resume_at=a.resume_at)
    engine.write(r,a.output);print(r['replay_sha256'])
