"""Author exact cash movements from routed trade into construction."""
import engine
from civic_fixture import EDGE
from town_services_fixture import FIRST

PLAN={
 1:{'a':('expand','t-06-05',2),'c':('scout','t-06-09',1)},
 2:{'a':('build_road',EDGE,2),'c':('scout','t-06-06',1)},
 3:{'a':('work_road',EDGE,2),'c':('scout','t-06-04',1)},
 4:{'a':('work_road',EDGE,2)},
 5:{'a':('scout','t-06-06',1)},6:{'a':('scout','t-06-09',1),'c':('scout','t-06-09',1)},
 7:{'a':('colonize',FIRST+'@a-hearth',3),'c':('scout','t-06-06',1)},
 8:{'a':('work_colony',FIRST,2)},9:{'a':('work_colony',FIRST,2)},
 10:{'a':('set_customs','customs-50',0)},
 11:{'a':('set_town_customs',FIRST,0),'c':('set_town_customs',FIRST,0)},
 12:{'a':('offer_food','c@4:8',0)},13:{'a':('maintain_road',EDGE,1),'c':('accept','offer-012-a',0)},
 16:{'a':('offer_food','c@4:8',0)},17:{'c':('accept','offer-016-a',0)},
 28:{'a':('start_shelter_wing',FIRST,0)},
 32:{'a':('start_shelter_wing',FIRST,0)},33:{'a':('work_shelter_wing',FIRST,2)},
 34:{'a':('work_shelter_wing',FIRST,2)}
}


def fixture(*,earmark=True,resume_at=None):
    data=engine.scenario_state(engine.load_config())
    data.update(title='Riven Vale • Customs-funded shelter',turns=36,drought_turns=[],
                extended=True,society=True,colonies=True,civic=True,market=True,revenue=True,
                town_services={},municipal_customs=1,route_disruptions=[{'turn':14,'edge':EDGE}],
                contract_terms=[{'food':4,'timber':8}])
    c=engine.prepare(data);w=engine.start(c);rows=[]
    for i in range(c['turns']):
        if i==resume_at:w=engine.resume(c,rows)
        ds={}
        for s in engine.SEATS:
            order,target,effort=PLAN.get(i+1,{}).get(s,('none','',0))
            if s=='a' and i==10 and not earmark:order,target,effort='none','',0
            n=w['seats'][s]['workers'];wood=min(3,n-effort)
            ds[s]={'source':'scripted','attempts':[],'action':dict(order=order,target=target,effort=effort,
                 farm=n-wood-effort,wood=wood,priority='Authored reciprocal accounting',statement='Authored fixture, not model behavior.')}
        row=engine.record(c,w,ds,i);w=row['after'];rows.append(row)
    r=engine.make_replay(c,{s:'Authored fixture' for s in engine.SEATS},rows,'scripted',
                         {'machine':'reference-host.local','purpose':'Physical settlement to municipal works'})
    engine.verify(r)
    return r


if __name__=='__main__':
    import argparse
    from pathlib import Path
    p=argparse.ArgumentParser();p.add_argument('--without-earmark',action='store_true')
    p.add_argument('--resume-at',type=int);p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();r=fixture(earmark=not a.without_earmark,resume_at=a.resume_at)
    engine.write(r,a.output);print(r['replay_sha256'])
