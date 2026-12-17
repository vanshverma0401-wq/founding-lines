"""Authored civic recovery in a fictional territory game."""
from pathlib import Path
import engine as e
from completion_fixture import PLAN

def fixture():
    data=e.scenario_state(e.load_config(e.ROOT/'scenario-completion.json'))
    data.update(title='Working Lands • Civic Recovery',drought_turns=[5],turns=15,extended=True,recovery=True)
    c=e.prepare(data);w=e.start(c);ts=[]
    extra={8:{'a':('assign_delegation','t-06-06',1)},9:{'c':('contest','group-c-001@t-06-06',3)},
           10:{'c':('fund_recovery','t-06-06',2)},
           11:{'a':('confirm_recovery_pact','c',0),'c':('confirm_recovery_pact','a',0)}}
    for i in range(c['turns']):
        orders=PLAN.get(i+1,{}) if i+1<=7 else extra.get(i+1,{})
        ds={}
        for s in e.SEATS:
            order,target,effort=orders.get(s,('none','',0))
            n=w['seats'][s]['workers'];farm=min(n-effort,8)
            ds[s]={'source':'scripted','attempts':[],'action':dict(order=order,target=target,farm=farm,
                wood=n-effort-farm,effort=effort,priority='Authored civic exercise',statement='Fictional game test action.')}
        t=e.record(c,w,ds,i);ts.append(t);w=t['after']
    r=e.make_replay(c,{s:'Authored fixture' for s in e.SEATS},ts,'scripted',
                   {'machine':'reference-host.local','purpose':'civic administration, civilian relocation, recovery and enforceable agreed pause'})
    e.verify(r)
    return r

if __name__=='__main__':
    r=fixture();e.write(r,e.ROOT/'replays'/'scripted-recovery.json')
    print(r['replay_sha256'])
    for t in r['turns']:
        es=[(x['kind'],x['seat'],x.get('reason')) for x in t['events'] if x['kind'].startswith(
            ('civic','civilian','recovery','contested'))]
        if es:print(t['turn'],es)
