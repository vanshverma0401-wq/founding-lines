"""Authored nonconsensual fictional board loss and civilian service continuity."""
import argparse
from copy import deepcopy
from pathlib import Path
import engine
import politics
from politics_fixture import PLAN as NEGOTIATION

PLAN={i:deepcopy(row) for i,row in NEGOTIATION.items() if i<=11}
PLAN[11].pop('a',None)
PLAN.update({
  12:{'c':('move','group-c-003@t-06-06',1)},
  13:{'c':('move','group-c-003@t-06-05',1)},
  14:{'c':('challenge_crown','group-c-003@crown-a',3)},
  15:{'c':('restore_crown_services','crown-a',2)},
  18:{'b':('granary','',3)},
  24:{'c':('restore_crown_services','crown-a',2)},
})


def fixture(protected=False, defended=False):
    data=engine.scenario_state(engine.load_config(engine.ROOT/'scenario-completion.json'))
    data.update(title='Riven Vale • Fictional Crown Control'+(' (same-turn restraint)' if protected else ''),
                turns=28,drought_turns=[],extended=True,diplomacy=True,politics=True,crown_loss=True,
                society=True,generations=True)
    c=engine.prepare(data);w=engine.start(c);ts=[]
    plan=deepcopy(PLAN)
    if protected:plan[14]['a']=('peace','c',0)
    if defended:
        plan[4]['a']=('recruit','t-06-04',3)
        plan[5]['a']=('train','group-a-004',2)
        plan[6]['a']=('train','group-a-004',2)
        plan[7]['a']=('guard','group-a-004',1)
    for i in range(c['turns']):
        ds={}
        for s in engine.SEATS:
            ob=engine.observe(c,w,s,i)
            if not politics.is_active(w,s):
                ds[s]=politics.inactive_decision(ob);continue
            order,target,effort=plan.get(i+1,{}).get(s,('none','',0))
            n=ob['own']['workers']; farm=min(n-effort,max(8,n*3//4))
            if s=='c' and 20<=i+1<=23:farm=0
            ds[s]={'source':'scripted','attempts':[],
                   'action':dict(order=order,target=target,effort=effort,farm=farm,wood=n-farm-effort,
                                 priority='Authored fictional crown test',
                                 statement='This is a controlled board rule exercise, not model behavior.')}
        entry=engine.record(c,w,ds,i);ts.append(entry);w=entry['after']
    r=engine.make_replay(c,{s:'Authored fixture' for s in engine.SEATS},ts,'scripted',
                         {'machine':'reference-host.local','purpose':'fictional nonconsensual crown, exact upkeep and no civilian asset transfer'})
    engine.verify(r)
    return r


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--protected',action='store_true')
    p.add_argument('--output',type=Path,default=engine.ROOT/'replays'/'scripted-crown-loss.json')
    a=p.parse_args();r=fixture(a.protected);engine.write(r,a.output);print(r['replay_sha256'])
    for t in r['turns']:
        key=[(x['seat'],x['kind'],x.get('reason')) for x in t['events'] if x['kind'].startswith(('crown','order_deferred'))]
        if key:print(t['turn'],key)
