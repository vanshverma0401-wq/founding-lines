"""Authored three-governor cooperation and participant-only relief."""
from pathlib import Path
from collections import Counter
import engine as e

PLAN={
 1:{'a':('scout','t-08-04',1)},
 2:{'a':('scout','t-10-04',1)},
 3:{'a':('scout','t-13-04',1)},
 4:{'a':('scout','t-16-04',1)},
 5:{'a':('scout','t-06-06',1)},
 6:{'a':('scout','t-06-09',1)},
 7:{'a':('propose_accord','b@c',0)},
 8:{s:('ratify_accord','accord-007-abc',0) for s in 'bc'},
 9:{s:('pooled_contribution','accord-007-abc',0) for s in 'abc'},
 10:{'a':('pooled_contribution','accord-007-abc',0),'c':('petition_review','accord-007-abc',0)},
 11:{'b':('review_petition','petition-010-c',0),'d':('review_petition','petition-010-c',0)},
}

def fixture():
    sc=e.scenario_state(e.load_config(e.ROOT/'scenario-completion.json'))
    sc.update(title='Working Lands • The Three-Seat Accord',turns=12,drought_turns=[10],
              extended=True,diplomacy=True,accords=True)
    cfg=e.prepare(sc);w=e.start(cfg);records=[]
    for i in range(sc['turns']):
        picks={}
        for s in e.SEATS:
            order,target,effort=PLAN.get(i+1,{}).get(s,('none','',0))
            n=w['seats'][s]['workers'];farm=8
            picks[s]={'source':'scripted','attempts':[],'action':dict(order=order,target=target,
                        farm=farm,wood=n-farm-effort,effort=effort,priority='Authored accord',
                        statement='Scenario command, not model output.')}
        t=e.record(cfg,w,picks,i);w=t['after'];records.append(t)
    replay=e.make_replay(cfg,{s:'Authored fixture' for s in e.SEATS},records,'scripted',
                         {'machine':'reference-host.local','purpose':'multi-party pooled obligation and adjudicated release'})
    e.verify(replay)
    return replay

if __name__=='__main__':
    r=fixture();e.write(r,e.ROOT/'replays'/'scripted-accords.json')
    print(r['replay_sha256']);print(Counter(e['kind'] for t in r['turns'] for e in t['events']))
