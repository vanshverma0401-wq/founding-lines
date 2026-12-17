"""Authored shared food accounting with actual meals, consent, and custody closure."""
from copy import deepcopy
import engine
from federation_fixture import PLAN as CONTACT

CHARTER='fed-009-abc'
PETITION='fed-aid-012-a'


def fixture(branch='meals',resume_at=None):
    if branch not in ('meals','refused','no-votes','hold','early','default'):raise ValueError('Unknown finite aid branch')
    data=engine.scenario_state(engine.load_config(engine.ROOT/'scenario-completion.json'))
    data.update(title='Riven Vale • Finite public meals',turns=21,drought_turns=[],
                extended=True,diplomacy=True,politics=True,society=True,civic=True,
                federation=True,federation_continuity=1,finite_federation=1)
    plan={i:deepcopy(CONTACT[i]) for i in range(1,9)}
    plan[9]={'a':('invite_federation','b@c',0)}
    plan[10]={'a':('reserve_hold' if branch=='hold' else 'reserve_meals','t-06-04',0),
              'b':('ratify_federation',CHARTER,0),'c':('ratify_federation',CHARTER,0)}
    if branch=='refused':plan[10]['c']=('refuse_federation',CHARTER,0)
    plan[11]={s:('pay_federation',CHARTER,0) for s in 'ab'}
    plan[12]={'a':('petition_federation',CHARTER,0)}
    if branch!='default':plan[12]['c']=('settle_federation',CHARTER,0)
    plan[13]={s:('pay_federation',CHARTER,0) for s in 'abc'}
    plan[14]={'d':('approve_federation',PETITION,0)}
    if branch not in ('no-votes','default'):
        plan[14].update({s:('approve_federation',PETITION,0) for s in 'bc'})
    plan[15]={s:('pay_federation',CHARTER,0) for s in 'abc'}
    if branch=='early':plan[16]={s:('leave_federation',CHARTER,0) for s in 'bc'}
    c=engine.prepare(data);w=engine.start(c);rs=[]
    for i in range(c['turns']):
        if resume_at==i:w=engine.resume(c,rs)
        ds={}
        for s in engine.SEATS:
            n=w['seats'][s]['workers'];order,target,effort=plan.get(i+1,{}).get(s,('none','',0))
            farm=min(1 if s=='a' and 11<=i<=13 else 8,n-effort)
            ds[s]={'source':'scripted','attempts':[],'action':dict(order=order,target=target,farm=farm,
                wood=n-effort-farm,effort=effort,priority='Authored public reserve',statement='Fictional consent and public meals.')}
        row=engine.record(c,w,ds,i);w=row['after'];rs.append(row)
    r=engine.make_replay(c,{s:'Authored fixture' for s in engine.SEATS},rs,'scripted',
                    {'machine':'reference-host.local','purpose':'Finite federation accounts; no inference'})
    engine.verify(r);return r


if __name__=='__main__':
    import argparse
    from pathlib import Path
    p=argparse.ArgumentParser()
    p.add_argument('branch',choices=('meals','refused','no-votes','hold','early','default'))
    p.add_argument('--resume-at',type=int);p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();r=fixture(a.branch,a.resume_at);engine.write(r,a.output);print(r['replay_sha256'])
