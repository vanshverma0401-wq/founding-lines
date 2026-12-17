"""Authored civilian shelter recovery after abstract board control changes."""
from copy import deepcopy
from pathlib import Path
import engine as e
from service_continuity_fixture import PLAN as PREVIOUS, SITE, KEY

OLD='service-works-a-010'
NEW='service-works-c-017'
SEEDS=(448931,839124)
CASES=('completed','consent_withdrawn','instant','one_sided')


def run(seed,case):
    if case not in CASES:raise ValueError('Unknown service transfer case')
    raw=e.scenario_state(e.load_config(e.ROOT/'scenario-completion.json'))
    raw.update(title='Civilian rebuilding after a charter transfer',seed=seed,turns=23,drought_turns=[],
               extended=True,recovery=True,society=True,jurisdiction=True,generations=True,
               service_continuity=True,service_works=True)
    plan=deepcopy(PREVIOUS)
    plan[10]={'a':('book_service_works',KEY,1)}
    plan[11]={'a':('work_service_works',OLD,2)}
    plan[12]={'a':('work_service_works',OLD,2),'c':PREVIOUS[11]['c']}
    plan[15]={'c':('book_service_works',KEY,1)}
    plan[17]={'c':('book_service_works',KEY,1)}
    plan[18]={'c':('work_service_works',NEW,2)}
    plan[19]={'c':('work_service_works',NEW,2)}
    if case=='consent_withdrawn':plan[19]['a']=('leave_service_register',KEY,0)
    if case=='instant':
        plan[17]['c']=('deliver_service_grant',KEY,1)
        plan.pop(18);plan.pop(19)
    if case=='one_sided':plan[14].pop('c')
    cfg=e.prepare(raw);w=e.start(cfg);rows=[]
    for i in range(cfg['turns']):
        ds={}
        for s in e.SEATS:
            op,key,k=plan.get(i+1,{}).get(s,('none','',0))
            n=w['seats'][s]['workers'];farm=min(n-k,8)
            ds[s]={'source':'scripted','attempts':[],'action':{'order':op,'target':key,'effort':k,
                   'farm':farm,'wood':n-k-farm,'priority':'Authored civilian charter fixture',
                   'statement':'Scripted replay, no model behavior.'}}
        row=e.record(cfg,w,ds,i);rows.append(row);w=row['after']
    r=e.make_replay(cfg,{s:'Authored civilian works' for s in e.SEATS},rows,'scripted',
                    {'machine':'reference-host.local','case':case})
    e.verify(r);return r


if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output-dir',type=Path,required=True);a=p.parse_args()
    a.output_dir.mkdir(parents=True,exist_ok=True)
    for seed in SEEDS:
        for case in CASES:
            r=run(seed,case);out=a.output_dir/f'civilian-works-{seed}-{case}.json';e.write(r,out)
            print(out.name,r['replay_sha256'])
