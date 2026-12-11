"""Exact authored sea → transfer → road → transfer → river demo; not model play."""
from pathlib import Path
from sys import argv,path
path.insert(0,str(Path(__file__).resolve().parents[1]))
import engine as e

def build():
    d=e.scenario_state(e.load_config(e.ROOT/'scenario-completion.json'))
    d.update(title='Working Lands • Coastal Relay',turns=34,drought_turns=[],extended=True,
        civic=True,diplomacy=True,society=True,market=True,revenue=True,
        founding_positions={'a':'t-08-03','b':'t-08-08','c':'t-05-05','d':'t-17-11'},
        terrain_overrides={t:'plains' for t in ('t-08-08','t-05-05','t-10-06')},
        transport={
            'sea_tiles':['t-11-03','t-11-04'],
            'river_reaches':[{'from':'t-11-05','to':'t-11-06'}],
            'public_water_tiles':['t-11-03','t-11-04','t-11-05','t-11-06'],
            'public_port_sites':['t-10-03','t-10-04','t-10-05','t-10-06'],
            'disruptions':[{'turn':20,'edge':'sea:t-11-03@t-11-04'}],
        })
    c=e.prepare(d);w=e.start(c); rs=[]
    plan={
      'a':{
        1:('expand','t-09-03',2),2:('expand','t-10-03',2),
        3:('assign_scout','t-08-03',1),4:('move_scout','scout-a-003@t-09-03',1),5:('move_scout','scout-a-003@t-10-03',1),9:('move_scout','scout-a-003@t-10-04',1),
        6:('build_port','t-10-03@t-11-03',3),7:('work_port','port-t-10-03',2),8:('work_port','port-t-10-03',2),
        17:('offer_freight','port-t-10-03@port-t-10-06',0)},
      'b':{
        1:('expand','t-09-08',2),2:('expand','t-09-07',2),3:('expand','t-09-06',2),4:('expand','t-10-06',2),
        5:('build_port','t-10-06@t-11-06',3),6:('work_port','port-t-10-06',2),7:('work_port','port-t-10-06',2),
        8:('assign_scout','t-08-08',1),9:('move_scout','scout-b-008@t-09-08',1),
        10:('move_scout','scout-b-008@t-09-07',1),11:('move_scout','scout-b-008@t-09-06',1),
        12:('move_scout','scout-b-008@t-09-05',1),13:('move_scout','scout-b-008@t-10-05',1),14:('set_customs','customs-50',0),
        18:('accept_freight','freight-017-a',0)},
      'c':{
        **{t:('expand',f't-{x:02d}-05',2) for t,x in enumerate(range(6,11),1)},
        7:('expand','t-10-04',2),
        8:('build_port','t-10-04@t-11-04',3),9:('work_port','port-t-10-04',2),10:('work_port','port-t-10-04',2),
        11:('build_port','t-10-05@t-11-05',3),12:('work_port','port-t-10-05',2),13:('work_port','port-t-10-05',2),
        14:('build_road','t-10-04@t-10-05',2),15:('work_road','t-10-04@t-10-05',2),16:('work_road','t-10-04@t-10-05',2),
        19:('maintain_road','t-10-04@t-10-05',1),22:('maintain_road','t-10-04@t-10-05',1),
        25:('maintain_road','t-10-04@t-10-05',1),28:('maintain_road','t-10-04@t-10-05',1)},
    }
    for i in range(c['turns']):
       ds={}
       for s in e.SEATS:
           o,k,eff=plan.get(s,{}).get(i+1,('none','',0));n=w['seats'][s]['workers'];f=min(n-eff,7)
           ds[s]={'source':'scripted','attempts':[],'action':dict(order=o,target=k,effort=eff,farm=f,wood=n-f-eff,
                     priority='Authored route relay',statement='Fixed prepared example, not model behavior.')}
       t=e.record(c,w,ds,i);w=t['after'];rs.append(t)
    r=e.make_replay(c,{s:'Authored route relay' for s in e.SEATS},rs,'scripted');e.verify(r)
    return r

if __name__=='__main__':
    out=Path(argv[1]);out.parent.mkdir(parents=True,exist_ok=True);r=build();e.write(r,out)
    for t in r['turns']:
       for p in t['events']:
           if 'deferred' in p['kind'] or p['kind'].startswith(('freight_','customs_','port_','road_','scout_moved')): print(t['turn'],p['kind'],p.get('seat'),p.get('mode'),p.get('reason'))
