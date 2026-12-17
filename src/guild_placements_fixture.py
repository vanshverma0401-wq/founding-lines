"""An actual inhabited colony Toolworks hires a local qualified artisan."""
from pathlib import Path
import engine as e

A='t-06-04'
SITE='post-t-06-05'
PERSON='resident-a-0008'
PLAN={
    1:('begin_study','learning_house',2),
    2:('work_study','learning_house',2),
    3:('work_study','learning_house',2),
    4:('work_study','learning_house',2),
    5:('enroll_occupation',PERSON+'@artisan',2),
    6:('teach_occupation',PERSON,2),
    7:('teach_occupation',PERSON,2),
    8:('expand','t-06-05',2),
    9:('colonize',SITE+'@a-river',3),
    10:('work_colony',SITE,2),
    11:('work_colony',SITE,2),
    12:('make_fuel',A,2),
    13:('make_tools',A,3),
    14:('begin_development',SITE+'@toolworks',2),
    15:('work_development',SITE,2),
    16:('work_development',SITE,2),
    17:('staff_toolworks',SITE+'@'+PERSON,1),
    18:('make_fuel',A,2),
    19:('make_tools',A,3),
    20:('make_tools',A,3), # no fuel, no pay
    21:('make_fuel',A,2),
    22:('make_tools',A,3), # lapsed station falls back to basic tools
    23:('maintain_development',SITE,1),
    24:('staff_toolworks',SITE+'@'+PERSON,1),
    25:('make_fuel',A,2),
    26:('make_tools',A,3),
    27:('make_fuel',A,2), # after this season the artisan reaches retirement threshold
    28:('make_tools',A,3), # goods but no premium after the recorded age consequence
}


def make():
    raw=e.scenario_state(e.load_config())
    raw.update(title='One household earns from a real colony workshop',seed=512802,turns=31,drought_turns=[],
        extended=True,society=True,civic=True,colonies=True,generations=True,market=True,mobility=True,
        economic_play={'public_land_charts':[],'development_roles':True},guild_placements=True)
    return raw


def run(staff=True):
    cfg=e.prepare(make());world=e.start(cfg);rows=[]
    for i in range(cfg['turns']):
        d={}
        for s in e.SEATS:
            order,target,effort=PLAN.get(i+1,('none','',0)) if s=='a' else ('none','',0)
            if order=='staff_toolworks' and not staff:order,target='none',''
            n=world['seats'][s]['workers'];effort=min(n,effort);farm=min(8,n-effort)
            d[s]={'source':'scripted','attempts':[],'action':dict(order=order,target=target,effort=effort,
                  farm=farm,wood=n-effort-farm,priority='Authored employment check',statement='Not a model generated action.')}
        row=e.record(cfg,world,d,i);rows.append(row);world=row['after']
    r=e.make_replay(cfg,{s:'Authored apprenticeship fixture' for s in e.SEATS},rows,'scripted',
                    {'machine':'reference-host.local','purpose':'cash, actual jobs and production receipts','staffed':staff})
    e.verify(r);return r


if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser();p.add_argument('--output-dir',type=Path);a=p.parse_args()
    for staff in (False,True):
        r=run(staff);print(staff,r['replay_sha256'])
        if a.output_dir:
            a.output_dir.mkdir(parents=True,exist_ok=True);e.write(r,a.output_dir/f'guild-{staff}.json')
        for t in r['turns']:
            for x in t['events']:
                if x['seat']=='a' and x['kind'].startswith(('guild_','development_','goods_crafted')):
                    print(t['turn'],x['kind'],x.get('specialized_at'),x.get('production_receipt'))
