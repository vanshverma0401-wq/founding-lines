"""Authored household service continuity across fictional jurisdiction changes."""
from copy import deepcopy
from pathlib import Path
import argparse
import engine
from completion_fixture import PLAN as BASE

SITE='t-06-06'
KEY=SITE+'@a-hearth'
PLAN={t:deepcopy(BASE[t]) for t in range(1,8)}
PLAN.update({
 8:{'a':('assign_delegation',SITE,1)},
 9:{'a':('register_service_client',KEY,1)},
 10:{'a':('deliver_service_grant',KEY,1)},
 11:{'c':('contest','group-c-001@t-06-06',3)},
 12:{'c':('deliver_service_grant',KEY,1)},
 13:{'c':('fund_recovery',SITE,2)},
 14:{'a':('confirm_recovery_pact','c',0),'c':('confirm_recovery_pact','a',0)},
 16:{'c':('authorize_service_pass',KEY,0)},
 17:{'c':('deliver_service_grant',KEY,1)},
 18:{'a':('leave_service_register',KEY,0)},
 19:{'c':('deliver_service_grant',KEY,1)},
})


def fixture(one_sided=False):
    raw=engine.scenario_state(engine.load_config(engine.ROOT/'scenario-completion.json'))
    raw.update(title='Riven Vale • Civic Service Across the Border'+(' (one-sided peace)' if one_sided else ''),
               turns=22,drought_turns=[],extended=True,recovery=True,society=True,jurisdiction=True,
               generations=True,service_continuity=True)
    c=engine.prepare(raw)
    if not c.get('service_continuity'):raise ValueError('Service continuity was not enabled')
    w=engine.start(c);rs=[];plan=deepcopy(PLAN)
    if one_sided:del plan[14]['c']
    for i in range(c['turns']):
        picks={}
        for s in engine.SEATS:
            obs=engine.observe(c,w,s,i);n=obs['own']['workers']
            o,k,e=plan.get(i+1,{}).get(s,('none','',0));f=min(n-e,8)
            picks[s]={'source':'scripted','attempts':[],
                      'action':dict(order=o,target=k,effort=e,farm=f,wood=n-f-e,
                                    priority='Authored civic continuity',statement='Scripted evidence, not a model choice.')}
        row=engine.record(c,w,picks,i);rs.append(row);w=row['after']
    replay=engine.make_replay(c,{s:'Authored fixture' for s in engine.SEATS},rs,'scripted',
                              {'machine':'reference-host.local','purpose':'real cohort service benefit under separate effective administration'})
    engine.verify(replay)
    return replay


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--one-sided',action='store_true')
    p.add_argument('--output',type=Path,default=engine.ROOT/'replays'/'scripted-service-continuity.json')
    a=p.parse_args();r=fixture(a.one_sided);engine.write(r,a.output);print(r['replay_sha256'])
    for t in r['turns']:
        events=[(e['kind'],e['seat'],e.get('reason')) for e in t['events'] if e['kind'].startswith(
                ('service','civic','contested','recovery','civilian','order_deferred'))]
        if events:print(t['turn'],events)
