"""Build an exact authored busy map for archive-visual acceptance (no models)."""
from pathlib import Path
from sys import argv, path
path.insert(0, str(Path(__file__).resolve().parents[1]))
import engine as e
import economics_fixture as openings

def run():
    raw=openings.make_scenario(interrupted=False)
    raw.update(title='Founding Lines • Working Basin Composite', turns=26, drought_turns=[3,9,15], colonies=True,
               terrain_overrides={e.tile_id(x,y):'plains' for x in (6,17) for y in range(5,11)})
    c=e.prepare(raw);w=e.start(c)
    plan={
       1:{'a':('plant_cycle','t-07-04',2,7),'b':('plant_cycle','t-18-04',2,7),'c':('assign_scout','t-06-11',1,8),'d':('expand','t-17-10',2,8)},
       2:{'c':('move_scout','scout-c-001@t-06-10',1,8),'d':('colonize','post-t-17-10@d-hearth',3,8)},
       3:{'c':('move_scout','scout-c-001@t-06-09',1,8),'d':('work_colony','post-t-17-10',2,8)},
       4:{'a':('granary','',3,8),'c':('move_scout','scout-c-001@t-06-08',1,8),'d':('work_colony','post-t-17-10',2,8)},
       5:{'a':('offer_food','c@4:2',0,8),'c':('move_scout','scout-c-001@t-06-07',1,8)},
       6:{'c':('move_scout','scout-c-001@t-06-06',1,8),'d':('recruit','t-17-11',3,8)},
       7:{'c':('accept','offer-005-a',0,8),'d':('train','group-d-006',2,8)},
       8:{'c':('offer_covenant','a',0,8),'b':('plant','t-18-04',2,8),'d':('train','group-d-006',2,8)},
       9:{'a':('accept_covenant','covenant-008-c',0,8),'b':('tend','field-t-18-04',2,8)},
      10:{'c':('honor_covenant','covenant-008-c',0,8),'b':('tend','field-t-18-04',2,8)},
      11:{'d':('move','group-d-006@t-17-10',1,8)},
    }
    records=[]
    for i in range(c['turns']):
        picks={}
        for s in e.SEATS:
            n=w['seats'][s]['workers'];o,k,eff,farm=plan.get(i+1,{}).get(s,('none','',0,8)); farm=min(n-eff,farm)
            picks[s]={'source':'scripted','attempts':[],'action':dict(order=o,target=k,effort=eff,farm=farm,
                wood=n-eff-farm,priority='Authored composite',statement='This map evidence is scripted, not model behavior.')}
        t=e.record(c,w,picks,i);records.append(t);w=t['after']
    r=e.make_replay(c,{s:'Authored composite' for s in e.SEATS},records,'scripted')
    e.verify(r)
    return r

if __name__=='__main__':
    path=Path(argv[1]);path.parent.mkdir(parents=True,exist_ok=True)
    r=run();e.write(r,path)
    for t in r['turns']:
      print(t['turn'],[(x['kind'],x['seat'],x.get('water'),x.get('reason')) for x in t['events'] if
        x['kind'].startswith(('field_','colony_','cargo_','covenant_','group_')) and x['kind'] not in ('group_upkeep','colony_provisioned')])
