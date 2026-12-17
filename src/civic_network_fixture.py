"""A shared demographic and education prefix reaches two viable Networked institutions."""
from pathlib import Path
import engine as e
from learning_release_fixture import make, SCHEDULE, C_STEPS, OUTPOST, HOME

OPTIONS={
    'reading':{
        22:('archive_practice','practice-a-hearth',2),
        23:('charter_network_site',OUTPOST+'@reading_room',2),
        24:('teach_local_archive',OUTPOST+'@practice-a-hearth',2),
        25:('teach_local_archive',OUTPOST+'@practice-a-hearth',2), # duplicate
        30:('maintain_network_site',OUTPOST,1),
    },
    'provisions':{
        22:('reserve_meals',HOME,0),
        23:('charter_network_site',OUTPOST+'@provisions_club',2),
        24:('deposit_local_relief',OUTPOST,1),
        29:('deposit_local_relief',OUTPOST,1), # lapsed
        30:('maintain_network_site',OUTPOST,1),
        31:('deposit_local_relief',OUTPOST,1),
    },
}


def run(branch):
    raw=make();raw.update(title='Networks after the inhabited outpost',civic_network=True)
    cfg=e.prepare(raw);world=e.start(cfg);rows=[]
    for i in range(cfg['turns']):
        t=i+1;ds={}
        for s in e.SEATS:
            if s=='a':
                menu=SCHEDULE['domestic'] if t<=21 else OPTIONS[branch]
            else:
                menu=C_STEPS if s=='c' else {}
            order,target,effort=menu.get(t,('none','',0))
            n=world['seats'][s]['workers'];effort=min(n,effort)
            desired=(0 if t<24 else 7) if s=='a' and branch=='provisions' and t in (22,23,24) else 7
            farm=min(desired,n-effort)
            ds[s]={'source':'scripted','attempts':[],'action':dict(order=order,target=target,effort=effort,
                farm=farm,wood=n-effort-farm,priority='Authored network evidence',statement='Authored fixture, not model output.')}
        row=e.record(cfg,world,ds,i);rows.append(row);world=row['after']
    replay=e.make_replay(cfg,{s:'Authored institution fixture' for s in e.SEATS},rows,'scripted',
                       {'machine':'reference-host.local','purpose':'matched networked branch eligibility and upkeep','branch':branch})
    e.verify(replay)
    return replay


if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser();p.add_argument('--output-dir',type=Path);a=p.parse_args()
    for b in OPTIONS:
        r=run(b)
        if a.output_dir:
            a.output_dir.mkdir(parents=True,exist_ok=True);e.write(r,a.output_dir/f'network-{b}.json')
        print(b,r['replay_sha256'])
        for t in r['turns']:
            for x in t['events']:
                if x['kind'].startswith('network_') or x['kind'] in ('public_contribution','household_reserve_release'):
                    print(t['turn'],x['kind'],x.get('deltas'))
