"""Eight-turn scripted exercise; no model outputs claimed."""
import engine as e


def order(kind='none',target='',farm=8,effort=0):
    text={'none':'Keep a stable food buffer.','expand':'Establish an adjacent outpost.',
          'contest':'Dispute an adjacent outpost with a civic claim.',
          'scout':'Update what we know beyond the settlement.',
          'offer_food':'Post food for timber, awaiting a decision.',
          'offer_timber':'Post timber for food, awaiting a decision.',
          'offer_treaty':'Invite a peer to sign a non-contest treaty.',
          'accept':'Accept the addressed offer.',
          'peace':'Pause abstract claims with this neighbor this season.',
          'granary':'Add storage before a strong harvest.',
          'irrigation':'Improve next season’s harvest yield.'}
    return dict(farm=farm,wood=12-farm-effort,effort=effort,order=kind,target=target,
                priority=kind.replace('_',' ').capitalize(),statement=text[kind])


ORDERS=[
    {'a':order('expand','t-06-05',8,2),'b':order('offer_food','d',8),'c':order('expand','t-06-10',8,2),'d':order('granary','',7,3)},
    {'a':order('expand','t-06-06',8,2),'b':order('irrigation','',8,3),'c':order('expand','t-06-09',8,2),'d':order('accept','offer-001-b',6)},
    {'a':order('expand','t-06-07',9,2),'b':order('none','',10),'c':order('expand','t-06-08',9,2),'d':order('offer_treaty','b',10)},
    {'a':order('contest','t-06-08',8,3),'b':order('accept','offer-003-d',8),'c':order('scout','t-06-08',8,1),'d':order('irrigation','',8,3)},
    {'a':order('contest','t-06-09',8,3),'b':order('offer_timber','d',8),'c':order('peace','a',8),'d':order('none','',8)},
    {'a':order('granary','',8,3),'b':order('scout','t-17-04',8,1),'c':order('irrigation','',8,3),'d':order('accept','offer-005-b',8)},
    {'a':order('scout','t-06-04',8,1),'b':order('granary','',8,3),'c':order('contest','t-06-08',8,3),'d':order('offer_treaty','c',8)},
    {'a':order('irrigation','',8,3),'b':order('offer_food','a',8),'c':order('accept','offer-007-d',8),'d':order('none','',8)},
]


def fixture():
    base=e.scenario_state(e.load_config())
    base['turns']=8;base['drought_turns']=[3]
    c=e.prepare(base);w=e.start(c);records=[]
    for i,actions in enumerate(ORDERS):
        d={s:{'action':actions[s],'source':'scripted','attempts':[]} for s in e.SEATS}
        t=e.record(c,w,d,i);records.append(t);w=t['after']
    r=e.make_replay(c,{s:'Scripted fixture' for s in e.SEATS},records,'scripted',
                    {'machine':'reference-host.local','purpose':'mechanics and visualization fixture'})
    e.verify(r)
    return r

if __name__=='__main__':
    r=fixture();e.write(r,e.ROOT/'replays'/'scripted-v1.json')
    print(r['replay_sha256'])
    for t in r['turns']:print(t['turn'],[(x['kind'],x['seat'],x.get('target_tile'),x.get('reason')) for x in t['events'] if x['kind'] not in ('production','meals','overflow')])
