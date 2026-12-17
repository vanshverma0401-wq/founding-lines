"""Authored showcase: comparable irrigation, training/movement, trade, and truce."""
from pathlib import Path
import engine as e

PLAN={
    1:{'a':('plant','t-05-04',2),'b':('irrigation','',3),
       'c':('recruit','t-06-11',3),'d':('offer_food','b',0)},
    2:{'a':('tend','field-t-05-04',2),'b':('plant','t-18-04',2),
       'c':('train','group-c-001',2)},
    3:{'a':('tend','field-t-05-04',2),'b':('tend','field-t-18-04',2),
       'c':('train','group-c-001',2),'d':('granary','',3)},
    4:{'a':('harvest','field-t-05-04',0),'b':('tend','field-t-18-04',2),
       'c':('move','group-c-001@t-06-10',1),'d':('offer_timber','b',0)},
    5:{'a':('harvest','field-t-05-04',1),'b':('harvest','field-t-18-04',1),
       'c':('move','group-c-001@t-06-09',1)},
    6:{'a':('expand','t-06-05',2),'b':('accept','offer-004-d',0),
       'c':('move','group-c-001@t-06-08',1)},
    7:{'a':('expand','t-06-06',2),
       'c':('move','group-c-001@t-06-07',1)},
    # Same-turn truce blocks a snapshot-eligible abstract claim.
    8:{'a':('ceasefire','c',0),'c':('contest','group-c-001@t-06-06',3)},
    9:{'c':('guard','group-c-001',1)},
    10:{'a':('granary','',3),'b':('offer_treaty','a',0),'d':('irrigation','',3)},
    11:{'a':('accept','offer-010-b',0),'c':('contest','group-c-001@t-06-06',3)},
    12:{'a':('plant','t-05-04',2),'c':('move','group-c-001@t-06-06',1)},
    13:{'a':('tend','field-t-05-04',2)},
    14:{'a':('tend','field-t-05-04',2)},
    15:{'a':('harvest','field-t-05-04',1)},
}


def fixture():
    data=e.scenario_state(e.load_config(e.ROOT/'scenario-completion.json'))
    data.update(title='Working Lands • Authored Mechanics',turns=max(PLAN),drought_turns=[5,12],extended=True)
    c=e.prepare(data);w=e.start(c);turns=[]
    for i in range(c['turns']):
        choices={}
        for s in e.SEATS:
            workers=w['seats'][s]['workers'];kind,target,effort=PLAN[i+1].get(s,('none','',0))
            farm=min(workers-effort,max(5,workers*2//3))
            if i+1 in c['drought_turns']:farm=workers-effort
            choice=dict(farm=farm,wood=workers-effort-farm,effort=effort,order=kind,target=target,
                        priority='Demonstrate '+kind.replace('_',' '),
                        statement='Authored test action. This statement is not model output.')
            choices[s]={'source':'scripted','action':choice,'attempts':[]}
        rec=e.record(c,w,choices,i)
        turns.append(rec);w=rec['after']
    r=e.make_replay(c,{s:'Authored fixture' for s in e.SEATS},turns,'scripted',
                    {'machine':'reference-host.local','purpose':'controlled farm, fictional group, trade and truce'})
    e.verify(r)
    return r


if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,default=e.ROOT/'replays'/'scripted-completion.json')
    a=p.parse_args();r=fixture();e.write(r,a.output);print(r['replay_sha256'])
    for t in r['turns']:
        key=[(x['kind'],x['seat'],x.get('reason')) for x in t['events'] if x['kind'] not in
             ('production','meals','overflow','spoilage','group_upkeep')]
        print(t['turn'],key)
