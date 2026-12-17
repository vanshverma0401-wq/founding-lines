"""Authored, long fictional demography check across many seasons."""
import argparse
from pathlib import Path
import engine as e
from institutions_fixture import PLAN

def fixture(stress=False):
    data=e.scenario_state(e.load_config(e.ROOT/'scenario-completion.json'))
    data.update(title='Working Lands • Registered Generations'+(' (Stress)' if stress else ''),
                turns=64,drought_turns=list(range(26,40)) if stress else [20],
                extended=True,society=True,colonies=True,generations=True,institutions=True,vital_records=True)
    cfg=e.prepare(data);w=e.start(cfg);rs=[]
    for i in range(cfg['turns']):
        ds={}
        for s in e.SEATS:
            kind,target,effort=PLAN.get(i+1,{}).get(s,('none','',0))
            obs=e.observe(cfg,w,s,i)
            if kind=='enroll_occupation':
                a=[v for v in obs['targets'][kind] if v.endswith('@'+target)]
                if a:target=a[0]
            elif kind=='teach_occupation' and obs['targets'][kind]:
                target=obs['targets'][kind][0]
            workers=w['seats'][s]['workers']
            if effort>workers:kind,target,effort='none','',0
            farm=max(0,min(workers-effort,9 if i+1 in cfg['drought_turns'] else 8))
            ds[s]={'source':'scripted','attempts':[],'action':dict(order=kind,target=target,effort=effort,
                farm=farm,wood=workers-effort-farm,priority='Authored population test',
                statement='Fictional and non-calibrated capability exercise.')}
        t=e.record(cfg,w,ds,i);rs.append(t);w=t['after']
    r=e.make_replay(cfg,{s:'Authored fixture' for s in e.SEATS},rs,'scripted',
                   {'machine':'reference-host.local','purpose':'births, lifespan exits, aging and migration in distinct ledgers'})
    e.verify(r);return r

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--stress',action='store_true');a=p.parse_args()
    r=fixture(a.stress);e.write(r,e.ROOT/'replays'/('scripted-vital-stress.json' if a.stress else 'scripted-vital.json'))
    print(r['replay_sha256'])
    for s,row in r['turns'][-1]['after']['vital_records'].items():print(s,row['births'],row['lifespan_ends'])
