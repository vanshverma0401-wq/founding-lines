"""Four separately ratified game seats, paid terms, breach, private relief and exit."""
from pathlib import Path
import argparse
from copy import deepcopy
import engine

KEY='fed-009-abcd'
PET='fed-aid-012-a'
PLAN={
 1:{'a':('scout','t-08-04',1)},2:{'a':('scout','t-10-04',1)},
 3:{'a':('scout','t-13-04',1)},4:{'a':('scout','t-16-04',1)},
 5:{'a':('scout','t-16-07',1)},6:{'a':('scout','t-16-10',1)},
 7:{'a':('scout','t-06-06',1)},8:{'a':('scout','t-06-09',1)},
 9:{'a':('invite_federation','b@c@d',0)},
 10:{s:('ratify_federation',KEY,0) for s in 'bcd'},
 11:{s:('pay_federation',KEY,0) for s in 'abc'},
 12:{'a':('petition_federation',KEY,0),'d':('settle_federation',KEY,0)},
 13:{s:('pay_federation',KEY,0) for s in 'abcd'},
 14:{s:('approve_federation',PET,0) for s in 'bd'},
 15:{s:('pay_federation',KEY,0) for s in 'abcd'},
 16:{'d':('leave_federation',KEY,0)},
 17:{**{s:('pay_federation',KEY,0) for s in 'abc'},'d':('approve_federation',PET,0)},
 18:{'c':('leave_federation',KEY,0)},
 19:{s:('pay_federation',KEY,0) for s in 'ab'},
 20:{'b':('leave_federation',KEY,0)},
}


def fixture(refused=False):
    data=engine.scenario_state(engine.load_config(engine.ROOT/'scenario-completion.json'))
    data.update(title='Riven Vale • Dated Federation'+(' (refused)' if refused else ''),turns=22,
                drought_turns=[],extended=True,diplomacy=True,federation=True)
    c=engine.prepare(data);w=engine.start(c);records=[]
    if not c.get('federation'):raise ValueError('Federation rule did not survive validation')
    plan=deepcopy(PLAN)
    if refused:plan[10]['d']=('refuse_federation',KEY,0)
    for i in range(c['turns']):
        ds={}
        for s in engine.SEATS:
            o=engine.observe(c,w,s,i);n=o['own']['workers']
            order,target,effort=plan.get(i+1,{}).get(s,('none','',0));fa=min(8,n-effort)
            ds[s]={'source':'scripted','attempts':[],
                   'action':dict(farm=fa,wood=n-effort-fa,effort=effort,order=order,target=target,
                                 priority='Authored dated civic institutions',
                                 statement='Governance mechanics fixture; not an AI decision.')}
        row=engine.record(c,w,ds,i);records.append(row);w=row['after']
    r=engine.make_replay(c,{s:'Authored fixture' for s in engine.SEATS},records,'scripted',
                         {'machine':'reference-host.local','purpose':'four-party civic terms and actual dues'})
    engine.verify(r)
    return r


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--refused',action='store_true')
    p.add_argument('--output',type=Path,default=engine.ROOT/'replays'/'scripted-federation.json')
    a=p.parse_args();r=fixture(a.refused);engine.write(r,a.output);print(r['replay_sha256'])
    for t in r['turns']:
        events=[(x['kind'],x['seat'],x.get('reason')) for x in t['events'] if x['kind'].startswith('federation_')]
        if events:print(t['turn'],events)
