"""Authored G1 first contact, counteroffer, breach, capture, peace and survivor run."""
from pathlib import Path
import engine
import politics

PLAN={
    1:{'a':('scout','t-06-06',1),'c':('scout','t-06-09',1)},
    2:{'a':('scout','t-06-09',1),'c':('scout','t-06-06',1)},
    3:{'a':('propose_terms','c@aid-1',0),'c':('recruit','t-06-11',3)},
    4:{'a':('expand','t-06-05',2),'c':('counter_terms','terms-003-a@aid-2',0)},
    5:{'a':('accept_terms','terms-004-c',0),'c':('train','group-c-003',2)},
    6:{'a':('honor_terms','terms-004-c',0),'c':('train','group-c-003',2)},
    7:{'a':('expand','t-06-06',2),'c':('declare_rivalry','a',0)},
    8:{'c':('move','group-c-003@t-06-10',1)},
    9:{'c':('move','group-c-003@t-06-09',1)},
    10:{'a':('expand','t-06-07',2),'c':('move','group-c-003@t-06-08',1)},
    11:{'a':('propose_terms','c@peace-3',0),'c':('move','group-c-003@t-06-07',1)},
    12:{'c':('contest','group-c-003@t-06-06',3)},
    13:{'c':('accept_terms','terms-011-a',0)},
    14:{'c':('contest','group-c-003@t-06-07',3)},
    16:{'a':('declare_rivalry','c',0)},
    17:{'a':('propose_surrender','c',0)},
    18:{'c':('accept_terms','terms-017-a',0)},
    19:{'b':('granary','',3)},
    20:{'c':('granary','',3)},
}
EVENTS={3:'terms_proposed',4:'terms_countered',5:'terms_accepted',6:'terms_duty_fulfilled',
        7:'terms_duty_breached',12:'contested',13:'negotiated_peace_started',14:'order_deferred',
        16:'negotiated_peace_ended',18:'charter_surrendered'}


def fixture():
    spec=engine.scenario_state(engine.load_config(engine.ROOT/'scenario-completion.json'))
    spec.update(title='The Riven Vale • Charters and Counteroffers',turns=21,drought_turns=[],
                extended=True,diplomacy=True,politics=True)
    c=engine.prepare(spec);w=engine.start(c);rs=[]
    for i in range(c['turns']):
        ds={}
        for seat in engine.SEATS:
            ob=engine.observe(c,w,seat,i)
            if not politics.is_active(w,seat):ds[seat]=politics.inactive_decision(ob);continue
            order,target,effort=PLAN.get(i+1,{}).get(seat,('none','',0))
            n=ob['own']['workers']; farm=min(n-effort,max(5,n*2//3))
            ds[seat]={'source':'scripted','attempts':[],
                      'action':dict(order=order,target=target,effort=effort,farm=farm,wood=n-farm-effort,
                                    priority='Authored political test',statement='This is a scripted choice, not model output.')}
        row=engine.record(c,w,ds,i);rs.append(row);w=row['after']
    r=engine.make_replay(c,{s:'Authored fixture' for s in engine.SEATS},rs,'scripted',
                         {'machine':'reference-host.local','purpose':'fictional politics integration, not model behavior'})
    engine.verify(r)
    for turn,want in EVENTS.items():
        seen=[x['kind'] for x in rs[turn-1]['events']]
        if want not in seen:
            detail=[(x['turn'],[(v['seat'],v['kind'],v.get('reason')) for v in x['events']
                                        if v['kind'] not in ('production','meals','spoilage','overflow','group_upkeep')])
                    for x in rs[:turn]]
            raise AssertionError(f'Turn {turn} expected {want}: {detail}')
    return r


if __name__=='__main__':
    import argparse
    arg=argparse.ArgumentParser();arg.add_argument('--output',type=Path,default=engine.ROOT/'replays'/'scripted-politics.json')
    out=arg.parse_args().output;r=fixture();engine.write(r,out);print(r['replay_sha256'])
