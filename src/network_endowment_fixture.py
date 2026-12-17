"""A funded Networked service versus lost road access and refusal."""
from pathlib import Path
import engine as e
from learning_release_fixture import make, SCHEDULE, C_STEPS, OUTPOST

ROAD='t-06-04@t-06-05'
FIRST='practice-a-hearth'
SECOND='practice-a-river'
SEEDS=(283606,621870)
CASES=('funded','held','blocked','restored')


def run(seed,case):
    if case not in CASES:raise ValueError('Unknown endowment branch')
    raw=make(seed);raw.update(title='Earned knowledge and finite road-backed endowment',
                             turns=40,civic_network=True,network_endowment=True,
                             route_disruptions=[{'turn':29,'edge':ROAD}] if case in ('blocked','restored') else [])
    plan={t:a for t,a in SCHEDULE['domestic'].items() if t<=21}
    plan.update({
       22:('archive_practice',FIRST,2),
       23:('charter_network_site',OUTPOST+'@reading_room',2),
       24:('teach_local_archive',OUTPOST+'@'+FIRST,2),
       25:('build_road',ROAD,2),26:('work_road',ROAD,2),27:('work_road',ROAD,2),
       28:('endow_reading_room',OUTPOST,1),
       30:('archive_practice',SECOND,2),
       31:('teach_local_archive',OUTPOST+'@'+SECOND,2),
    })
    if case=='held':plan[28]=('none','',1)
    if case=='restored':
        plan.update({32:('maintain_network_site',OUTPOST,1),
                     33:('teach_local_archive',OUTPOST+'@'+SECOND,2),36:('maintain_road',ROAD,1)})
    cfg=e.prepare(raw);w=e.start(cfg);rows=[]
    for i in range(cfg['turns']):
        t=i+1; ds={}
        for s in e.SEATS:
            order,target,effort=(plan if s=='a' else C_STEPS if s=='c' else {}).get(t,('none','',0))
            n=w['seats'][s]['workers'];effort=min(n,effort);farm=min(n-effort,7)
            ds[s]={'source':'scripted','attempts':[],'action':dict(order=order,target=target,effort=effort,
                       farm=farm,wood=n-farm-effort,priority='Authored funded reading service',
                       statement='Scripted evidence, not model output.')}
        row=e.record(cfg,w,ds,i);rows.append(row);w=row['after']
    r=e.make_replay(cfg,{s:'Authored institutional trust' for s in e.SEATS},rows,'scripted',
                    {'machine':'reference-host.local','case':case})
    e.verify(r);return r


if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output-dir',type=Path,required=True);a=p.parse_args()
    a.output_dir.mkdir(parents=True,exist_ok=True)
    for seed in SEEDS:
        for case in CASES:
            r=run(seed,case);out=a.output_dir/f'network-endowment-{seed}-{case}.json';e.write(r,out);print(out.name,r['replay_sha256'])
