"""Authored two generations of educational/economic and council state."""
import argparse
from pathlib import Path
import engine as e

PLAN={
 1:{'a':('council_fund','council-a',0),'d':('begin_study','learning_house',2)},
 2:{'a':('council_propose','council-a@open_access',0),'d':('work_study','learning_house',2)},
 3:{'d':('work_study','learning_house',2)},
 4:{'d':('work_study','learning_house',2)},
 5:{'a':('council_enact','council-a-002',2),'d':('expand','t-17-10',2)},
 6:{'d':('colonize','post-t-17-10@d-hearth',3)},
 7:{'d':('work_colony','post-t-17-10',2)},
 8:{'d':('work_colony','post-t-17-10',2)},
 9:{'d':('enroll_occupation','grower',2)},
 10:{'d':('teach_occupation','',2)},
 11:{'d':('teach_occupation','',2)},
 12:{'d':('enroll_occupation','artisan',2)},
 13:{'d':('teach_occupation','',2)},
 14:{'d':('teach_occupation','',2)},
 15:{'d':('enroll_occupation','grower',2)},
 16:{'d':('teach_occupation','',2)},
 17:{'d':('teach_occupation','',2)},
}

def fixture(stress=False):
    data=e.scenario_state(e.load_config(e.ROOT/'scenario-completion.json'))
    data.update(title='Working Lands • Learning and Council',turns=36,drought_turns=list(range(19,31)) if stress else [20],
                extended=True,society=True,colonies=True,generations=True,institutions=True)
    cfg=e.prepare(data);w=e.start(cfg);rs=[]
    for i in range(cfg['turns']):
        ds={}
        for s in e.SEATS:
            kind,target,effort=PLAN.get(i+1,{}).get(s,('none','',0))
            obs=e.observe(cfg,w,s,i)
            if kind=='enroll_occupation':
                avail=[v for v in obs['targets'][kind] if v.endswith('@'+target)]
                if avail:target=avail[0]
            elif kind=='teach_occupation':
                opts=obs['targets'][kind]
                if opts:target=opts[0]
            workers=w['seats'][s]['workers']
            farm=max(0,min(workers-effort,9 if i+1 in cfg['drought_turns'] else 8))
            ds[s]={'source':'scripted','attempts':[],'action':dict(order=kind,target=target,effort=effort,
                farm=farm,wood=workers-effort-farm,priority='Authored test',
                statement='Authored test choice; not a model response.')}
        t=e.record(cfg,w,ds,i);rs.append(t);w=t['after']
    r=e.make_replay(cfg,{s:'Authored fixture' for s in e.SEATS},rs,'scripted',
                   {'machine':'reference-host.local','purpose':'council distribution, cohorts, schooling, and declared-era thresholds'})
    e.verify(r);return r

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,default=e.ROOT/'replays'/'scripted-institutions.json')
    p.add_argument('--stress',action='store_true');a=p.parse_args()
    r=fixture(a.stress);e.write(r,a.output);print(r['replay_sha256'])
    for t in r['turns']:
        es=[(x['kind'],x['seat'],x.get('reason')) for x in t['events'] if x['kind'].startswith(
            ('school','era','council','occupation','demography'))]
        if es:print(t['turn'],es)
