"""Equal-start authored choice fork: domestic study versus received archive.

A third branch, 'interrupted', is the domestic path with school work stopped for two rounds
(7 and 8, after one round of work); every later domestic step moves two rounds on. The scenario, droughts included,
is unchanged."""
from argparse import ArgumentParser
from pathlib import Path

import engine as e

SEED=283606
BRANCHES=('domestic','diffusion','interrupted')
PAUSE=(7,8)
SCHOOL='learning_house'
HOME='t-06-04'
OUTPOST='post-t-06-05'
ARCHIVE='practice-c-river'
COPY='practice-x-c-a-004'
C_STEPS={
    1:('archive_practice',ARCHIVE,2),
    2:('scout','t-06-09',1),
    3:('scout','t-06-06',1),
    4:('share_practice',ARCHIVE+'@a',1),
    5:('festival',ARCHIVE,2),
}
SCHEDULE={
    'domestic':{
        1:('begin_study',SCHOOL,2),
        2:('begin_study','soil_study',2),
        3:('work_study','soil_study',2),
        4:('work_study','soil_study',2),
        5:('begin_study',SCHOOL,2),
        6:('work_study',SCHOOL,2),
        7:('work_study',SCHOOL,2),
        8:('work_study',SCHOOL,2),
        9:('enroll_occupation','resident-a-0001@grower',2),
        10:('teach_occupation','resident-a-0001',2),
        11:('teach_occupation','resident-a-0001',2),
        12:('enroll_occupation','resident-a-0002@artisan',2),
        13:('teach_occupation','resident-a-0002',2),
        14:('teach_occupation','resident-a-0002',2),
        15:('enroll_occupation','resident-a-0008@grower',2),
        16:('teach_occupation','resident-a-0008',2),
        17:('teach_occupation','resident-a-0008',2),
        18:('expand','t-06-05',2),
        19:('colonize',OUTPOST+'@a-hearth',3),
        20:('work_colony',OUTPOST,2),
        21:('work_colony',OUTPOST,2),
        32:('teach_occupation','resident-a-0002',2), # already-completed student's work is not legal
    },
    'diffusion':{
        1:('commission_art','a-hearth',2),
        2:('schedule_gathering','work-a-hearth',1),
        6:('start_interpretation',COPY,2), # delivered later the same resolution, no prior availability
        7:('start_interpretation',COPY,2),
        8:('work_interpretation',COPY,2),
        9:('work_interpretation',COPY,2),
        10:('read_interpretation',ARCHIVE,1),
        11:('study_import',COPY,2),
        12:('make_fuel',HOME,2),
        13:('make_tools',HOME,3),
        14:('begin_development','home-a@toolworks',2),
        15:('work_development','home-a',2),
        16:('work_development','home-a',2),
        17:('make_fuel',HOME,2),
        18:('make_tools',HOME,3),
        20:('make_fuel',HOME,2),
        22:('make_tools',HOME,3), # upkeep has lapsed, no bonus recipe
        23:('maintain_development','home-a',1),
        24:('retire_gathering','work-a-hearth',0),
        25:('make_fuel',HOME,2),
        26:('make_tools',HOME,3),
        38:('read_interpretation',ARCHIVE,1), # reading grant already booked
    },
}
SCHEDULE['interrupted']={(t if t<PAUSE[0] else t+len(PAUSE)):step for t,step in SCHEDULE['domestic'].items()}


def make(seed=SEED):
    raw=e.scenario_state(e.load_config())
    raw.update(title='Learning at two settlements • authored choice fork',seed=seed,turns=48,
        drought_turns=[8,16,24,32,40],extended=True,society=True,colonies=True,civic=True,
        generations=True,vital_records=True,diplomacy=True,culture=True,heritage=True,market=True,
        economic_play={'public_land_charts':[],'development_roles':True},
        rule_profile={'initial_policy':'balanced','technologies':{
               'soil_study':{'timber':4,'effort':2,'turns':2,'bonus':3},
               'learning_house':{'timber':5,'effort':2,'turns':3,'requires':['soil_study']},
        }})
    return raw


def run(branch,seed=SEED):
    cfg=e.prepare(make(seed));w=e.start(cfg); rows=[]
    for i in range(cfg['turns']):
        t=i+1;decisions={}
        for s in e.SEATS:
            table=SCHEDULE[branch] if s=='a' else C_STEPS if s=='c' else {}
            order,target,effort=table.get(t,('none','',0));n=w['seats'][s]['workers']
            effort=min(effort,n);farm=min(7,n-effort)
            decisions[s]={'attempts':[],'source':'scripted','action':{
                'farm':farm,'wood':n-farm-effort,'effort':effort,'order':order,'target':target,
                'priority':'Authored learning path','statement':'Authored decision, not AI output.'}}
        row=e.record(cfg,w,decisions,i);rows.append(row);w=row['after']
    r=e.make_replay(cfg,{s:'Authored learning fixture' for s in e.SEATS}, rows,'scripted',
         {'machine':'reference-host.local','purpose':'knowledge choices compared from identical scenario and start',
          'branch':branch,'seed':seed})
    e.verify(r)
    return r


def summarize(r):
    def transitions(k,s='a'):
        return [t['turn'] for t in r['turns'] for x in t['events'] if x['kind']==k and x['seat']==s]
    last=r['turns'][-1]['after']
    c=last['culture']['local']['a']
    a=last['generations']['a'];p=last['society']['a']
    return {'branch':r['runtime']['branch'],'seed':r['runtime']['seed'],'replay_sha256':r['replay_sha256'],
       'completed_studies':p['capabilities'],'graduate_turns':transitions('occupation_completed'),
       'era_turns':transitions('era_advanced'),'final_era':a['era'],'new_town_turns':transitions('colony_founded'),
       'archive_dispatched_turns':transitions('practice_dispatched','c'),
       'archive_arrival_turns':transitions('practice_delivered','c'),
       'local_reading_turns':transitions('localized_archive_read'),'worked_import_turns':transitions('practice_studied'),
       'education_points':c['education_points'],'premature_actions':transitions('heritage_deferred'),
       'scheduled_lapse_turns':transitions('development_interrupted'),'maintenance_turns':transitions('development_serviced'),
       'graduations_still_recorded':sum(x['occupation'] is not None for x in a['residents'].values()),
       'preserved_languages':{k:x['language'] for k,x in last['heritage']['a']['groups'].items()},
       'final_population':last['seats']['a']['population']}


if __name__=='__main__':
    import json
    p=ArgumentParser();p.add_argument('--output-dir',type=Path);p.add_argument('--branch',choices=BRANCHES)
    a=p.parse_args();out=[]
    for b in (a.branch,) if a.branch else BRANCHES:
        r=run(b);out.append(summarize(r))
        if a.output_dir:
            a.output_dir.mkdir(parents=True,exist_ok=True);e.write(r,a.output_dir/f'learning-{b}.json')
    print(json.dumps(out,indent=2,sort_keys=True))
