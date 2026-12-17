"""Authored progression from resident mentorship to a receipt-backed foreperson wage."""
from copy import deepcopy
from pathlib import Path
import engine as e
from portable_jobs_fixture import PLAN as EARLIER, FIRST, RETURN, PERSON, SEEDS, HOST
from resident_mentorship_fixture import config, LEARNER, MENTORSHIP

CASES=('promoted','ordinary','interrupted','untrained')
SITE='home-c'


def run(seed,case):
    if case not in CASES:raise ValueError('Unknown guild advancement case')
    raw=config(seed)
    raw.update(title='A qualified resident takes a paid local advancement',turns=28,
               market=True,guild_placements=True,portable_guild_jobs=True,guild_advancement=True,
               economic_play={'public_land_charts':[],'development_roles':True})
    plan=deepcopy(EARLIER)
    plan[3]['c']=('begin_study','learning_house',2)
    for t in (4,5,6):plan[t]['c']=('work_study','learning_house',2)
    plan[7]['c']=('make_tools',HOST,3)
    plan[11]={'c':('begin_development',SITE+'@toolworks',2)}
    plan[12]['c']=('work_development',SITE,2)
    plan[15]['c']=('work_development',SITE,2)
    plan[16]['c']=('begin_mentorship',PERSON+'@'+LEARNER,2)
    plan[17]['c']=('work_mentorship',MENTORSHIP,2)
    plan[18]['c']=(('end_mentorship',MENTORSHIP,0) if case=='untrained' else ('work_mentorship',MENTORSHIP,2))
    plan[19]['c']=('make_fuel',HOST,2)
    plan[20]['c']=('staff_toolworks',SITE+'@'+LEARNER,1)
    plan[21]['c']=('maintain_development',SITE,1)
    plan[23]['c']=('make_tools',HOST,3)
    plan[24].pop('c')
    if case!='ordinary':plan[24]['c']=('promote_toolworks',SITE,1)
    if case=='interrupted':plan[25].pop('c')
    plan[27]={'c':('make_fuel',HOST,2)}
    plan[28]={'c':('make_tools',HOST,3)}
    cfg=e.prepare(raw);world=e.start(cfg);rows=[]
    for i in range(cfg['turns']):
        t=i+1;ds={}
        for s in e.SEATS:
            order,target,effort=plan.get(t,{}).get(s,('none','',0))
            n=world['seats'][s]['workers']
            farm=min(n-effort,({1:0,2:0,10:0,11:0,12:2}.get(t,8) if s=='c' else
                              {20:0,21:0,22:2,24:6,25:6}.get(t,8) if s=='a' else 8))
            ds[s]={'source':'scripted','attempts':[],'action':dict(order=order,target=target,effort=effort,
                  farm=farm,wood=n-farm-effort,priority='Authored guild advancement test',
                  statement='Fixed causal verification; not model behavior.')}
        row=e.record(cfg,world,ds,i);rows.append(row);world=row['after']
    r=e.make_replay(cfg,{s:'Authored advancement fixture' for s in e.SEATS},rows,'scripted',
                    {'machine':'reference-host.local','case':case})
    e.verify(r);return r


if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output-dir',type=Path,required=True);args=p.parse_args()
    args.output_dir.mkdir(parents=True,exist_ok=True)
    for seed in SEEDS:
        for case in CASES:
            r=run(seed,case);out=args.output_dir/f'advancement-{seed}-{case}.json';e.write(r,out)
            print(out.name,r['replay_sha256'])
