"""Two equally-founded polities choose different authored local specializations."""
import engine as e
from economics_fixture import make_scenario

STEPS={
    1:{'a':('granary','',3),'b':('make_fuel','t-17-04',2)},
    2:{'a':('plant_cycle','t-07-04',2),'b':('make_tools','t-17-04',3)},
    3:{'b':('begin_development','home-b@toolworks',2)},
    4:{'b':('cancel_development','home-b',0)},
    5:{'a':('begin_development','home-a@storeyard',2),'b':('make_fuel','t-17-04',2)},
    6:{'a':('work_development','home-a',2),'b':('begin_development','home-b@toolworks',2)},
    7:{'a':('work_development','home-a',2),'b':('work_development','home-b',2)},
    8:{'b':('work_development','home-b',2)},
    9:{'b':('make_fuel','t-17-04',2)},
    10:{'b':('make_tools','t-17-04',3)},
    14:{'a':('maintain_development','home-a',1),'b':('make_tools','t-17-04',3)},
}


def run():
    data=make_scenario(interrupted=False)
    data.update(title='Two roads to settlement specialization',turns=16,market=True,drought_turns=[3,12])
    data['economic_play']['development_roles']=True
    c=e.prepare(data);w=e.start(c);records=[]
    for i in range(c['turns']):
        options={}
        for s in e.SEATS:
            order,target,eff=STEPS.get(i+1,{}).get(s,('none','',0))
            worker=w['seats'][s]['workers'];farm=min(8,worker-eff)
            options[s]={'source':'scripted','attempts':[],
                'action':dict(order=order,target=target,farm=farm,wood=worker-eff-farm,effort=eff,
                              priority='Authored settlement specialization',statement='Fixture, not model preference.')}
        row=e.record(c,w,options,i);records.append(row);w=row['after']
    r=e.make_replay(c,{s:'Authored specialization fixture' for s in e.SEATS},records,'scripted',
                    {'machine':'reference-host.local','purpose':'branch prerequisites, spend, work, closure and recovery'})
    e.verify(r)
    return r


if __name__=='__main__':
    import argparse
    from pathlib import Path
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path)
    a=p.parse_args();r=run();print(r['replay_sha256'])
    if a.output:e.write(r,a.output)
    for row in r['turns']:
        for ev in row['events']:
            if ev['kind'].startswith('development_') or ev['kind']=='goods_crafted':
                print(row['turn'],ev['seat'],ev['kind'],ev.get('role'),ev.get('specialized_at'),ev.get('deltas'))
