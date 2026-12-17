"""Real occupied teaching, political refusal, and interruption on relocation."""
from copy import deepcopy
from pathlib import Path
import engine as e
from portable_jobs_fixture import PLAN as EARLIER, FIRST, RETURN, PERSON, SEEDS

LEARNER='resident-c-0001'
MENTORSHIP='mentor-c-016'
CASES=('completed','declined','interrupted')


def config(seed):
    raw=e.scenario_state(e.load_config())
    raw.update(title='Teaching that survives the visitor’s departure',seed=seed,turns=27,drought_turns=[],
               extended=True,society=True,civic=True,colonies=True,ecology=True,welfare=True,
               mobility=True,generations=True,heritage=True,culture=True,diplomacy=True,
               migration=True,institutions=True,resident_mentorship=True)
    return raw


def run(seed,case):
    if case not in CASES:raise ValueError('Unknown mentorship case')
    plan=deepcopy(EARLIER)
    for t in (2,15,19,20,23,24,25,26):
        plan.get(t,{}).pop('c',None)
    plan[3]['c']=('begin_study','learning_house',2)
    for t in (4,5,6):plan[t]['c']=('work_study','learning_house',2)
    plan[16]['c']=('begin_mentorship',PERSON+'@'+LEARNER,2)
    plan[17]['c']=('work_mentorship',MENTORSHIP,2)
    plan[18].pop('c',None)
    if case=='completed':plan[18]['c']=('work_mentorship',MENTORSHIP,2)
    if case=='declined':plan[18]['c']=('end_mentorship',MENTORSHIP,0)
    if case=='interrupted':plan.setdefault(26,{})['c']=('work_mentorship',MENTORSHIP,2)
    cfg=e.prepare(config(seed));world=e.start(cfg);rows=[]
    for i in range(cfg['turns']):
        t=i+1;ds={}
        for s in e.SEATS:
            order,target,effort=plan.get(t,{}).get(s,('none','',0))
            n=world['seats'][s]['workers']
            farm=min(n-effort,({1:0,2:0,10:0,11:0,12:2}.get(t,8) if s=='c' else
                              {20:0,21:0,22:2,24:6,25:6}.get(t,8) if s=='a' else 8))
            ds[s]={'source':'scripted','attempts':[],'action':dict(order=order,target=target,effort=effort,
                  farm=farm,wood=n-farm-effort,priority='Authored local pedagogy test',
                  statement='Fixed simulator verification; not model behavior.')}
        row=e.record(cfg,world,ds,i);rows.append(row);world=row['after']
    r=e.make_replay(cfg,{s:'Authored mentorship fixture' for s in e.SEATS},rows,'scripted',
                    {'machine':'reference-host.local','case':case})
    e.verify(r)
    return r


if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output-dir',type=Path,required=True);args=p.parse_args()
    args.output_dir.mkdir(parents=True,exist_ok=True)
    for seed in SEEDS:
        for case in CASES:
            r=run(seed,case)
            out=args.output_dir/f'mentorship-{seed}-{case}.json'
            e.write(r,out);print(out.name,r['replay_sha256'])
