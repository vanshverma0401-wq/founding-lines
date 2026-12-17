"""Authored household distribution, research, first contact, and private covenants."""
import engine as e
from pathlib import Path

PLAN={
 1:{'a':('ration_policy','reserve_first',0,0),'b':('begin_study','soil_study',2,8),
    'c':('assign_scout','t-06-11',1,8),'d':('begin_study','learning_house',2,8)},
 2:{'a':('none','',0,0),'b':('work_study','soil_study',2,8),
    'c':('move_scout','scout-c-001@t-06-10',1,8),'d':('work_study','learning_house',2,8)},
 3:{'a':('ration_policy','balanced',0,12),'b':('work_study','soil_study',2,8),
    'c':('move_scout','scout-c-001@t-06-09',1,8),'d':('work_study','learning_house',2,8)},
 4:{'c':('move_scout','scout-c-001@t-06-08',1,8),'d':('work_study','learning_house',2,8)},
 5:{'d':('expand','t-17-10',2,8),'c':('move_scout','scout-c-001@t-06-07',1,8)},
 6:{'d':('colonize','post-t-17-10@d-hearth',3,8),'c':('move_scout','scout-c-001@t-06-06',1,8)},
 7:{'d':('work_colony','post-t-17-10',2,8),'c':('send_note','a',0,8)},
 8:{'d':('work_colony','post-t-17-10',2,8),'a':('offer_covenant','c',0,8)},
 9:{'c':('accept_covenant','covenant-008-a',0,8)},
 10:{'a':('honor_covenant','covenant-008-a',0,8)},
 12:{'c':('withdraw_covenant','covenant-008-a',0,8)},
}


def fixture(varied=False):
    data=e.scenario_state(e.load_config(e.ROOT/'scenario-completion.json'))
    data.update(title='Working Lands • Households and First Contact',turns=14,drought_turns=[3,11],
                extended=True,society=True,diplomacy=True,colonies=True)
    if varied:
        data['covenant_terms']=[{'food':1,'turns':4},{'food':2,'turns':3}]
        data['title']='Working Lands • Scheduled Grain Terms'
    c=e.prepare(data);w=e.start(c);turns=[]
    for i in range(c['turns']):
        choices={}
        for s in e.SEATS:
            workers=w['seats'][s]['workers'];kind,target,effort,farm=PLAN.get(i+1,{}).get(s,('none','',0,8))
            if varied and kind=='offer_covenant':target+='@2:3'
            farm=min(workers-effort,farm)
            statement='We charted a path to your town. Can we arrange grain support?' if kind=='send_note' else 'Authored action, not model output.'
            choice=dict(farm=farm,wood=workers-effort-farm,effort=effort,order=kind,target=target,
                        priority='Demonstrate '+kind.replace('_',' '),statement=statement)
            choices[s]={'source':'scripted','action':choice,'attempts':[]}
        rec=e.record(c,w,choices,i)
        turns.append(rec);w=rec['after']
    r=e.make_replay(c,{s:'Authored fixture' for s in e.SEATS},turns,'scripted',
                    {'machine':'reference-host.local','purpose':'households, independent studies, private first contact and grain obligations'})
    e.verify(r)
    return r


if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,default=e.ROOT/'replays'/'scripted-society.json')
    p.add_argument('--terms',action='store_true')
    a=p.parse_args();r=fixture(a.terms);e.write(r,a.output);print(r['replay_sha256'])
    for t in r['turns']:
        keys=[(x['kind'],x['seat'],x.get('reason')) for x in t['events'] if x['kind'] not in ('production','meals','overflow','spoilage','group_upkeep','household_meals')]
        print(t['turn'],keys)
