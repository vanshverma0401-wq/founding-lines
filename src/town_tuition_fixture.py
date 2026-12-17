"""A real home wage finances local career access at an inhabited satellite."""
from copy import deepcopy
from pathlib import Path
import engine as e
from guild_advancement_fixture import run as prior, SEEDS, LEARNER

TILE='t-06-12'
TOWN='post-'+TILE
SOURCE='c-hearth'
FAMILY='c-river'
EARNER=LEARNER+':'+SOURCE
TARGET=EARNER+'@'+TOWN
CASES=('funded','held','insufficient_earnings','no_town','not_spent')
PLAN={
 29:('scout','t-06-10',1),
 30:('expand',TILE,2),31:('colonize',TOWN+'@'+FAMILY,3),
 32:('work_colony',TOWN,2),33:('work_colony',TOWN,2),
 34:('fund_town_tuition',TARGET,1),35:('apprentice',FAMILY+'@craftworker',2),
 36:('train_apprentice',FAMILY,2),37:('train_apprentice',FAMILY,2),
}


def run(seed,case):
    if case not in CASES:raise ValueError('Unknown tuition case')
    earlier=prior(seed,'ordinary' if case=='insufficient_earnings' else 'promoted')
    raw=deepcopy(earlier['scenario'])
    raw.update(title='A real home wage finances an opportunity in a satellite town',
               turns=40,town_tuition=True,terrain_overrides={TILE:'plains'})
    cfg=e.prepare(raw);w=e.start(cfg);rows=[]
    for i in range(cfg['turns']):
        t=i+1
        if t<=28:
            ds=earlier['turns'][i]['decisions']
        else:
            ds={}
            for s in e.SEATS:
                op,key,k=PLAN.get(t,('none','',0)) if s=='c' else ('none','',0)
                if s=='c' and ((case=='held' and t==34) or (case=='not_spent' and 35<=t<=37)
                                or (case=='no_town' and 30<=t<=33)):op,key='none',''
                workers=w['seats'][s]['workers'];farm=min(workers-k,8)
                ds[s]={'source':'scripted','attempts':[],'action':dict(order=op,target=key,effort=k,
                      farm=farm,wood=workers-farm-k,priority='Authored intertown opportunities',
                      statement='Engineering verification, not model behavior.')}
        row=e.record(cfg,w,ds,i);rows.append(row);w=row['after']
    r=e.make_replay(cfg,{s:'Authored town tuition' for s in e.SEATS},rows,'scripted',
                    {'machine':'reference-host.local','case':case})
    e.verify(r);return r


if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output-dir',type=Path,required=True);a=p.parse_args()
    a.output_dir.mkdir(parents=True,exist_ok=True)
    for seed in SEEDS:
        for case in CASES:
            r=run(seed,case);out=a.output_dir/f'town-tuition-{seed}-{case}.json';e.write(r,out);print(out.name,r['replay_sha256'])
