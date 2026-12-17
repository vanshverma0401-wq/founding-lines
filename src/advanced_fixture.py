"""Authored matched water and local workshop exchange in the fictional scenario."""
import argparse
from pathlib import Path
import engine as e

BASE={
 1:{'b':('make_fuel','t-17-04',2),'c':('build_sanitation','t-06-11',2)},
 2:{'a':('plant','t-05-04',2),'c':('plant','t-05-11',2),'b':('market_ask','fuel@4',0),'d':('market_bid','fuel@6',0)},
 3:{'a':('tend','field-t-05-04',2),'c':('tend','field-t-05-11',2),'d':('make_tools','t-17-11',3)},
 4:{'a':('tend','field-t-05-04',2),'c':('tend','field-t-05-11',2),'d':('market_ask','tools@6',0),'b':('market_bid','tools@6',0)},
 5:{'a':('harvest','field-t-05-04',1),'c':('harvest','field-t-05-11',1),'d':('market_bid','tools@3',0),'b':('market_bid','fuel@2',0)},
 6:{'a':('rest_field','field-t-05-04',2),'c':('rest_field','field-t-05-11',2),'b':('market_cancel','mkt-005-b',0),'d':('market_cancel','mkt-005-b',0)},
}


def fixture(held=False,priority=True):
    data=e.scenario_state(e.load_config(e.ROOT/'scenario-completion.json'))
    data.update(title='Working Lands • Watershed and Workshops',turns=9,drought_turns=[5],extended=True,
                society=True,ecology=True,market=True,seed=(990052 if held else 448930))
    cfg=e.prepare(data);w=e.start(cfg);turns=[]
    for i in range(cfg['turns']):
        ds={}
        for s in e.SEATS:
            chosen=BASE.get(i+1,{}).get(s,('none','',0))
            if i==0 and s=='a' and priority:chosen=('water_priority','basin-ac',0)
            kind,target,effort=chosen;workers=w['seats'][s]['workers']
            farm=min(workers-effort,8)
            ds[s]={'source':'scripted','attempts':[],'action':{'order':kind,'target':target,'effort':effort,
               'farm':farm,'wood':workers-effort-farm,'priority':'Demonstrate '+kind.replace('_',' '),
               'statement':'Authored action, not model output.'}}
        t=e.record(cfg,w,ds,i);w=t['after'];turns.append(t)
    r=e.make_replay(cfg,{s:'Authored fixture' for s in e.SEATS},turns,'scripted',
                    {'machine':'reference-host.local','purpose':'paired water rights, soil restoration, sanitation and two-stage crafting exchange'})
    e.verify(r)
    return r


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,default=e.ROOT/'replays'/'scripted-advanced.json')
    p.add_argument('--held-out',action='store_true');p.add_argument('--share-water',action='store_true')
    a=p.parse_args();r=fixture(a.held_out,not a.share_water);e.write(r,a.output)
    print(r['replay_sha256'])
    for t in r['turns']:
        es=[(x['kind'],x['seat'],x.get('reason','')) for x in t['events'] if x['kind'].startswith(
            ('market','water','sanitation','soil','goods','field'))]
        print(t['turn'],es)
