"""Authored institutional continuity once the original active artisan ages out."""
from copy import deepcopy
from pathlib import Path
import engine as e
from portable_jobs_fixture import PLAN as BASE, RETURN, PERSON, SEEDS
from resident_mentorship_fixture import config, LEARNER, MENTORSHIP

ARCHIVE='succession-c-artisan'
COURSE='successor-c-029'
SUCCESSOR='resident-c-0017'
CASES=('completed','cancelled','expired','unrecorded')


def run(seed,case):
    if case not in CASES:raise ValueError('Unknown archive case')
    raw=config(seed);raw.update(title='An occupational archive outlives its active faculty',turns=36,archive_succession=True)
    plan=deepcopy(BASE)
    for t in (2,15,19,20,23,24,25,26):plan.get(t,{}).pop('c',None)
    plan[3]['c']=('begin_study','learning_house',2)
    for t in (4,5,6):plan[t]['c']=('work_study','learning_house',2)
    plan[16]['c']=('begin_mentorship',PERSON+'@'+LEARNER,2)
    plan[17]['c']=('work_mentorship',MENTORSHIP,2)
    plan[18]['c']=('work_mentorship',MENTORSHIP,2)
    if case!='unrecorded':plan[20]['c']=('preserve_occupation',LEARNER,2)
    plan[29]={'c':('enroll_archive_successor',ARCHIVE+'@'+SUCCESSOR,1)}
    plan[30]={'c':('teach_archive_successor',COURSE,2)}
    if case=='cancelled':plan[31]={'c':('cancel_archive_successor',COURSE,0)}
    if case in ('completed','unrecorded'):plan[31]={'c':('teach_archive_successor',COURSE,2)}
    if case=='expired':plan[34]={'c':('teach_archive_successor',COURSE,2)}
    cfg=e.prepare(raw);w=e.start(cfg);rows=[]
    for i in range(cfg['turns']):
        t=i+1;ds={}
        for s in e.SEATS:
            order,target,effort=plan.get(t,{}).get(s,('none','',0))
            n=w['seats'][s]['workers']
            desired=({1:0,2:0,10:0,11:0,12:2}.get(t,8) if s=='c' else
                     {20:0,21:0,22:2,24:6,25:6}.get(t,8) if s=='a' else 8)
            farm=min(n-effort,desired)
            ds[s]={'source':'scripted','attempts':[],'action':dict(order=order,target=target,effort=effort,
                farm=farm,wood=n-farm-effort,priority='Authored archive succession',
                statement='Scripted continuity fixture, not model behavior.')}
        row=e.record(cfg,w,ds,i);rows.append(row);w=row['after']
    r=e.make_replay(cfg,{s:'Authored succession fixture' for s in e.SEATS},rows,'scripted',
                    {'machine':'reference-host.local','case':case})
    e.verify(r);return r


if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output-dir',type=Path,required=True);a=p.parse_args()
    a.output_dir.mkdir(parents=True,exist_ok=True)
    for s in SEEDS:
        for k in CASES:
            r=run(s,k);out=a.output_dir/f'archive-succession-{s}-{k}.json';e.write(r,out);print(out.name,r['replay_sha256'])
