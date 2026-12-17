"""Authored local denial, term rollover, repeated consent and real remedy."""
from copy import deepcopy
import engine

TILE='t-06-05'
CASE='civreview-012-a'
APPEAL='appeal-008-a'
PLAN={
 1:{'a':('nominate_delegate','a-hearth',0),'c':('nominate_delegate','c-hearth',0)},
 2:{'a':('expand',TILE,2),'c':('scout','t-06-09',1)},
 3:{'a':('scout','t-06-06',1),'c':('scout','t-06-06',1)},
 4:{'a':('scout','t-06-09',1)},
 5:{'a':('register_title',TILE+'@commons',1)},
 6:{'a':('nominate_delegate','a-river',0),'c':('nominate_delegate','c-river',0)},
 7:{'a':('scout','t-06-06',1)},
 8:{'a':('appeal_title',TILE,0)},
 10:{'a':('nominate_delegate','a-hearth',0)},
 12:{'a':('request_civic_review',APPEAL+'@c',0),'c':('nominate_delegate','c-hearth',0)},
 13:{'c':('consent_civic_review',CASE,0),'d':('consent_civic_review',CASE,0)},
 14:{'c':('decide_civic_review',CASE+'@mixed',0)},
 15:{s:('consent_civic_review',CASE,0) for s in ('a','c')},
 16:{'c':('decide_civic_review',CASE+'@mixed',0)},
 17:{'a':('plant',TILE,2)},
}


def fixture(branch='remedy',resume_at=None):
    if branch not in ('remedy','declined','upheld','interrupted'):raise ValueError('Unknown civic review branch')
    data=engine.scenario_state(engine.load_config(engine.ROOT/'scenario-completion.json'))
    data.update(title='Riven Vale • Lawful outside review',turns=21,drought_turns=[],extended=True,society=True,
                diplomacy=True,jurisdiction=True,institutions=True,government_forms=True,civic_appeal=1)
    c=engine.prepare(data);w=engine.start(c);rs=[];plan=deepcopy(PLAN)
    if branch=='declined':plan[13]['c']=('decline_civic_review',CASE,0)
    if branch=='upheld':plan[16]['c']=('decide_civic_review',CASE+'@uphold',0)
    if branch=='interrupted':plan[15].pop('a')
    for i in range(c['turns']):
        if i==resume_at:w=engine.resume(c,rs)
        ds={}
        for s in engine.SEATS:
            n=w['seats'][s]['workers'];order,target,effort=plan.get(i+1,{}).get(s,('none','',0))
            farm=min(8,n-effort)
            ds[s]={'source':'scripted','attempts':[],'action':dict(order=order,target=target,farm=farm,
                wood=n-effort-farm,effort=effort,priority='Authored jurisdiction review',
                statement='Conditional title change, not model behavior.')}
        row=engine.record(c,w,ds,i);w=row['after'];rs.append(row)
    r=engine.make_replay(c,{s:'Authored fixture' for s in engine.SEATS},rs,'scripted',
                   {'machine':'reference-host.local','purpose':'Elected jurisdiction review; no inference'})
    engine.verify(r);return r


if __name__=='__main__':
    import argparse
    from pathlib import Path
    p=argparse.ArgumentParser();p.add_argument('branch',choices=('remedy','declined','upheld','interrupted'))
    p.add_argument('--resume-at',type=int);p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();r=fixture(a.branch,a.resume_at);engine.write(r,a.output);print(r['replay_sha256'])
