"""Two actual colonies, two elected jurisdictions, and voluntary transfer evidence.

Branches: paid, declined, escrow, cancel, and lapsed (the granting town c nominates no one
before its round-14 election, so it has no leader and no majority when the grant falls due)."""
from copy import deepcopy
import engine

A='post-t-06-05'
C='post-t-06-10'
FIRST='compact-012-a'
SECOND='compact-015-a'


def fixture(which='paid',resume_at=None):
    if which not in ('paid','declined','escrow','cancel','lapsed'):raise ValueError('Unknown compact branch')
    p={
        1:{'a':('nominate_delegate','a-hearth',0),'c':('nominate_delegate','c-hearth',0)},
        2:{'a':('expand','t-06-05',2),'c':('expand','t-06-10',2)},
        3:{'a':('colonize',A+'@a-hearth',3),'c':('colonize',C+'@c-hearth',3)},
        4:{'a':('work_colony',A,2),'c':('work_colony',C,2)},
        5:{'a':('work_colony',A,2),'c':('work_colony',C,2)},
        6:{s:('nominate_delegate',s+'-river',0) for s in 'ac'},
        7:{'a':('scout','t-06-06',1),'c':('scout','t-06-09',1)},
        8:{'a':('scout','t-06-09',1),'c':('scout','t-06-06',1)},
        10:{'c':('fund_town_works',C,0)},
        11:{'a':('nominate_delegate','a-hearth',0)},
        12:{'a':('request_works_compact',A+'@c',0),'c':('nominate_delegate','c-hearth',0)},
        14:{'c':('grant_works_compact',FIRST+'@'+C,0)},
        15:{'a':('request_works_compact',A+'@c',0)},
        16:{'c':('grant_works_compact',SECOND+'@'+C,0),'d':('grant_works_compact',SECOND+'@'+C,0)},
        17:{'a':('start_shelter_wing',A,0)},18:{'a':('work_shelter_wing',A,2)},
        19:{'a':('work_shelter_wing',A,2)},
    }
    if which=='lapsed':p[12]['c']=('none','',0)
    if which=='escrow':p[13]={'c':('start_shelter_wing',C,0)}
    if which=='declined':p[16]['c']=('decline_works_compact',SECOND,0)
    if which=='cancel':p[16]['a']=('decline_works_compact',SECOND,0)
    data=engine.scenario_state(engine.load_config(engine.ROOT/'scenario-completion.json'))
    data.update(title='Riven Vale • Two independent local budgets',turns=21,drought_turns=[],extended=True,
                diplomacy=True,society=True,colonies=True,jurisdiction=True,institutions=True,
                government_forms=True,town_services={},town_budget_compacts=1)
    c=engine.prepare(data);w=engine.start(c);rows=[]
    for i in range(c['turns']):
        if i==resume_at:w=engine.resume(c,rows)
        ds={}
        for s in engine.SEATS:
            n=w['seats'][s]['workers'];order,target,effort=p.get(i+1,{}).get(s,('none','',0))
            farm=min(8,n-effort)
            ds[s]={'source':'scripted','attempts':[],'action':dict(order=order,target=target,farm=farm,
                wood=n-effort-farm,effort=effort,priority='Authored joint civic consent',
                statement='Private local budget fixture, not model behavior.')}
        row=engine.record(c,w,ds,i);w=row['after'];rows.append(row)
    r=engine.make_replay(c,{s:'Authored fixture' for s in engine.SEATS},rows,'scripted',
                   {'machine':'reference-host.local','purpose':'Actual elected grant after renewal; no inference'})
    engine.verify(r);return r


if __name__=='__main__':
    import argparse
    from pathlib import Path
    p=argparse.ArgumentParser();p.add_argument('branch',choices=('paid','declined','escrow','cancel','lapsed'))
    p.add_argument('--resume-at',type=int);p.add_argument('--output',type=Path,required=True)
    q=p.parse_args();r=fixture(q.branch,q.resume_at);engine.write(r,q.output);print(r['replay_sha256'])
