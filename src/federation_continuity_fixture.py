"""Authored settlement council succession; no model calls and no physical combat."""
from copy import deepcopy
import engine
import politics
from federation_fixture import PLAN as CONTACT

THREE='fed-009-abc'
TWO='fed-009-ac'
PET='fed-aid-014-b'


def script(mode):
    if mode not in ('lapse','before','close','refuse','pending'):raise ValueError('Unknown evidence branch')
    group='abc' if mode in ('lapse','before') else 'ac'
    key=THREE if group=='abc' else TWO
    plan={i:deepcopy(CONTACT[i]) for i in range(1,9)}
    plan[1]['c']=('scout','t-06-09',1)
    plan[2]['c']=('scout','t-06-06',1)
    plan[9]={'a':('invite_federation',('b@c' if len(group)==3 else 'c'),0)}
    if mode!='pending':plan[10]={s:('ratify_federation',key,0) for s in group if s!='a'}
    if mode=='refuse':plan[10]['c']=('refuse_federation',key,0)
    if mode=='pending':
        plan[10]={'c':('declare_rivalry','a',0)}
        plan[11]={'c':('propose_surrender','a',0)}
        plan[12]={'a':('accept_terms','terms-011-c',0),'c':('ratify_federation',key,0)}
    elif mode!='refuse':
        plan[11]={s:('pay_federation',key,0) for s in group}
        plan[12]={'c':('declare_rivalry','a',0)}
        plan[13]={s:('pay_federation',key,0) for s in group}
        plan[14]={'c':('propose_surrender','a',0)}
        plan[15]={s:('pay_federation',key,0) for s in group}
        if len(group)==3:
            plan[14]['b']=('petition_federation',key,0)
            plan[16]={'c':('approve_federation',PET,0)}
            if mode=='before':plan[16]['a']=('approve_federation',PET,0)
            plan[17]={'a':('accept_terms','terms-014-c',0),
                      'b':('pay_federation',key,0),'c':('pay_federation',key,0)}
            plan[18]={'d':('approve_federation',PET,0)}
        else:
            plan[15]['a']=('accept_terms','terms-014-c',0)
            plan[16]={'a':('invite_federation','b',0)}
            plan[17]={'b':('ratify_federation','fed-016-ab',0)}
    return plan


def fixture(mode='lapse', *, resume_at=0, profile=True):
    data=engine.scenario_state(engine.load_config(engine.ROOT/'scenario-completion.json'))
    data.update(title='Riven Vale • Federation succession '+mode,turns=20,drought_turns=[],
                extended=True,diplomacy=True,politics=True,federation=True)
    if profile:data['federation_continuity']=1
    c=engine.prepare(data);w=engine.start(c);rows=[];plan=script(mode)
    for i in range(c['turns']):
        if i==resume_at:w=engine.resume(c,rows)
        ds={}
        for s in engine.SEATS:
            o=engine.observe(c,w,s,i);n=o['own']['workers']
            if not politics.is_active(w,s):ds[s]=politics.inactive_decision(o);continue
            order,target,effort=plan.get(i+1,{}).get(s,('none','',0));fa=min(8,n-effort)
            ds[s]={'source':'scripted','attempts':[],
                   'action':dict(farm=fa,wood=n-effort-fa,effort=effort,order=order,target=target,
                                 priority='Charter and budget evidence',statement='Authored fixture, not a model decision.')}
        row=engine.record(c,w,ds,i);rows.append(row);w=row['after']
    r=engine.make_replay(c,{s:'Authored fixture' for s in engine.SEATS},rows,'scripted',
                         {'machine':'reference-host.local','purpose':'Private charter succession and exact budget ledger'})
    engine.verify(r)
    return r


if __name__=='__main__':
    import argparse
    from pathlib import Path
    p=argparse.ArgumentParser();p.add_argument('mode',choices=('lapse','before','close','refuse','pending'))
    p.add_argument('--output',type=Path,required=True);p.add_argument('--resume-at',type=int,default=0)
    a=p.parse_args();r=fixture(a.mode,resume_at=a.resume_at);engine.write(r,a.output);print(r['replay_sha256'])
