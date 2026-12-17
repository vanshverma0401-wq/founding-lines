"""Matched authored board diplomacy, not model or real-world behavior."""
from copy import deepcopy
import engine
from politics_fixture import PLAN as ORIGINAL
import politics

PARENT='terms-011-a'
RENEWAL='renew-014-a'


def fixture(branch='accepted',resume_at=None):
    if branch not in ('accepted','refused','expired','withdrawn','second'):
        raise ValueError('Unknown peace fixture branch')
    spec=engine.scenario_state(engine.load_config(engine.ROOT/'scenario-completion.json'))
    spec.update(title='Riven Vale • Continuity by consent',turns=27,drought_turns=[],
                extended=True,diplomacy=True,politics=True,peace_renewal=1)
    c=engine.prepare(spec);w=engine.start(c);rows=[]
    plan={k:deepcopy(v) for k,v in ORIGINAL.items() if k<=13}
    plan[14]={'a':('offer_peace_renewal',PARENT+'@6',0)}
    plan[15]={'d':('accept_peace_renewal',RENEWAL,0)}
    if branch in ('accepted','second','withdrawn'):
        plan[15]['c']=('accept_peace_renewal',RENEWAL,0)
    if branch=='withdrawn':
        plan[15]['a']=('withdraw_peace_renewal',RENEWAL,0)
    if branch=='refused':
        plan[15]['c']=('refuse_peace_renewal',RENEWAL,0)
    plan[16]={'a':('declare_rivalry','c',0)}
    plan[17]={'c':('contest','group-c-003@t-06-07',3)}
    if branch=='second':
        plan[20]={'c':('offer_peace_renewal',RENEWAL+'@3',0)}
        plan[21]={'a':('accept_peace_renewal','renew-020-c',0)}
    plan[22]={'a':('declare_rivalry','c',0)}
    for i in range(c['turns']):
        if i==resume_at:w=engine.resume(c,rows)
        ds={}
        for s in engine.SEATS:
            o=engine.observe(c,w,s,i);n=o['own']['workers']
            if not politics.is_active(w,s):ds[s]=politics.inactive_decision(o);continue
            order,target,effort=plan.get(i+1,{}).get(s,('none','',0));farm=min(n-effort,max(5,n*2//3))
            ds[s]={'source':'scripted','attempts':[],
                   'action':dict(order=order,target=target,effort=effort,farm=farm,wood=n-farm-effort,
                                priority='Authored continuity evidence',statement='Fictional board decisions, no model calls.')}
        row=engine.record(c,w,ds,i);rows.append(row);w=row['after']
    r=engine.make_replay(c,{s:'Authored fixture' for s in engine.SEATS},rows,'scripted',
                         {'machine':'reference-host.local','purpose':'Private civic peace renewal with exact future dates'})
    engine.verify(r)
    return r


if __name__=='__main__':
    import argparse
    from pathlib import Path
    p=argparse.ArgumentParser()
    p.add_argument('branch',choices=('accepted','refused','expired','withdrawn','second'))
    p.add_argument('--resume-at',type=int);p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();r=fixture(a.branch,a.resume_at)
    engine.write(r,a.output);print(r['replay_sha256'])
