"""Named worker, voluntary relocation and local wage/meal/shelter counterfactuals."""
from pathlib import Path
import engine as e

PERSON='resident-a-0001'
ORIGIN='t-06-04'
HOST='t-06-11'
FIRST='move-a-c-012'
RETURN='move-c-a-022'
SEEDS=(601234,721418)
CASES=('returned','interrupted','refused')
PLAN={
    1:{'a':('scout','t-06-06',1),'c':('council_fund','council-c',0)},
    2:{'a':('scout','t-06-09',1),'c':('make_fuel',HOST,2)},
    3:{'a':('begin_study','learning_house',2),'c':('make_tools',HOST,3)},
    4:{'a':('work_study','learning_house',2),'c':('begin_development','home-c@toolworks',2)},
    5:{'a':('work_study','learning_house',2),'c':('work_development','home-c',2)},
    6:{'a':('work_study','learning_house',2),'c':('work_development','home-c',2)},
    7:{'a':('enroll_occupation',PERSON+'@artisan',2),'c':('establish_garden',HOST,2)},
    8:{'a':('teach_occupation',PERSON,2),'c':('scout','t-06-09',1)},
    9:{'a':('teach_occupation',PERSON,2),'c':('scout','t-06-06',1)},
   10:{'a':('council_fund','council-a',0),'c':('council_propose','council-c@open_access',0)},
   12:{'a':('propose_migration',PERSON+'@c',1),'c':('tend_garden',HOST,2)},
   13:{'c':('council_enact','council-c-010',2)},
   14:{'c':('accept_migration',FIRST+'@c-hearth',0)},
   15:{'c':('maintain_development','home-c',1)},
   16:{'c':('staff_toolworks','home-c@'+PERSON,1)},
   17:{'c':('make_fuel',HOST,2)},
   18:{'c':('make_tools',HOST,3)},
   19:{'c':('make_tools',HOST,3)},
   20:{'a':('council_propose','council-a@open_access',0),'c':('maintain_development','home-c',1)},
   21:{'c':('tend_garden',HOST,2)},
   22:{'c':('propose_migration',PERSON+'@a',1)},
   23:{'a':('council_enact','council-a-020',2),'c':('staff_toolworks','home-c@'+PERSON,1)},
   24:{'a':('accept_migration',RETURN+'@a-hearth',0),'c':('maintain_development','home-c',1)},
   25:{'c':('make_fuel',HOST,2)},
   26:{'c':('make_tools',HOST,3)},
}


def run(seed,case):
    if case not in CASES:raise ValueError('Unknown portable job case')
    raw=e.scenario_state(e.load_config())
    raw.update(title='The same trained artisan earns at a second home',seed=seed,turns=27,
             drought_turns=[25] if case=='interrupted' else [],extended=True,society=True,civic=True,colonies=True,
             ecology=True,welfare=True,mobility=True,generations=True,heritage=True,culture=True,diplomacy=True,
             market=True,migration=True,institutions=True,guild_placements=True,portable_guild_jobs=True,
             economic_play={'public_land_charts':[],'development_roles':True})
    cfg=e.prepare(raw);world=e.start(cfg);records=[]
    for i in range(cfg['turns']):
        t=i+1;rows={}
        for s in e.SEATS:
            order,target,effort=PLAN.get(t,{}).get(s,('none','',0))
            if case=='refused' and t==24 and s=='a':order,target='cancel_migration',RETURN
            n=world['seats'][s]['workers']
            farm=min(n-effort,({1:0,2:0,10:0,11:0,12:2}.get(t,8) if s=='c' else
                               {20:0,21:0,22:2,24:6,25:6}.get(t,8) if s=='a' else 8))
            rows[s]={'source':'scripted','attempts':[],'action':dict(order=order,target=target,effort=effort,
                       wood=n-farm-effort,farm=farm,priority='Authored bounded work and relocation',
                       statement='Deterministic engineering fixture; not model output.')}
        rec=e.record(cfg,world,rows,i);records.append(rec);world=rec['after']
    replay=e.make_replay(cfg,{s:'Authored portable job test' for s in e.SEATS},records,'scripted',
                         {'machine':'reference-host.local','case':case})
    e.verify(replay)
    return replay


if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output-dir',type=Path,required=True);a=p.parse_args()
    a.output_dir.mkdir(parents=True,exist_ok=True)
    for seed in SEEDS:
        for case in CASES:
            r=run(seed,case);f=a.output_dir/f'portable-job-{case}-{seed}.json';e.write(r,f);print(f.name,r['replay_sha256'])
