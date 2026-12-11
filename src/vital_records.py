"""Optional fictional life events: no human fertility, disease, or mortality model."""

from __future__ import annotations

from collections import Counter
from copy import deepcopy

import generations

ORDERS=()
RULES={'stability_for_birth':5,'food_buffer_for_birth':3,'retirement_index':40,
       'end_of_lifespan_index':56,'max_births_per_seat':1,'max_ends_per_seat':2}
PROMPT=(
    'The fictional vital ledger keeps births and lifespan exits separate from outside-map migration. '
    'A cohort with at least two game-age adults, five fully fed seasons, retained food and vacant shelter '
    'can register a birth. Eligibility, aging and lifespan indices are abstract game rules. Younger '
    'residents enter the work-age band as seasons pass; elders leave the work pool on the fictional clock.'
)


def initialize(w):
    if 'vital_records' in w:raise ValueError('Vital records already initialized')
    if 'generations' not in w:raise ValueError('Vital records require the resident ledger')
    w['vital_records']={}
    for s in sorted(w['seats']):
        cohorts=w['society'][s]['cohorts']
        w['vital_records'][s]={'births':0,'lifespan_ends':0,'last_turn':0,
                              'cohorts':{k:{'fully_fed':0,'births':0,'lifespan_ends':0}
                                         for k in sorted(cohorts)}, 'last_events':[]}
    return w


def observation(w,s,o):
    local=w['vital_records'][s]; resident=w['generations'][s]['residents']
    age=Counter()
    for p in resident.values():
        n=generations.age(p,w['turn'])
        age['young' if n<generations.RULES['young_until'] else
            'working_age' if n<RULES['retirement_index'] else 'retired']+=1
    o['vital_records']={**deepcopy(local),'age_totals':dict(age),'rules':deepcopy(RULES)}
    return o


def advance(out,s,turn,ev):
    """Run once after society, colony provisioning, and generation reconciliation."""
    local=out['vital_records'][s]; cohorts=out['society'][s]['cohorts']
    gen=out['generations'][s]; people=gen['residents']; st=out['seats'][s]
    if local['last_turn']>=turn:
        raise ValueError('Vital events already reconciled for this turn')
    if len(people)!=st['population']:
        raise ValueError('Reconcile outside-map entry/departure before applying vital changes')
    local['last_turn']=turn;local['last_events']=[]
    homes=f'home-{s}'; cities={x['id']:x for x in out.get('settlements',[]) if x['seat']==s}
    colonies={k:v for k,v in out.get('settlement_development',{}).get('colonies',{}).items()
              if v['seat']==s}
    original_workers=st['workers']
    base_before=max(0,sum(g['worker_base'] for g in cohorts.values())-st['assigned_groups'])
    population_before=st['population']

    def record(kind,p,delta):
        local['last_events'].append({'kind':kind,'resident':p['id'],'site':p['place'],'cohort':p['cohort']})
        ev(kind,s,'Registered one local birth.' if delta>0 else 'Recorded one abstract lifespan exit.',
           where=cities.get(p['place'],{}).get('tile'),cohort=p['cohort'],resident=p['id'],
           location=p['place'],private_to=[s],deltas={'population':delta})

    exits=sorted((p for p in people.values() if generations.age(p,turn)>=RULES['end_of_lifespan_index']),
                 key=lambda p:(p['birth_index'],p['id']))
    for p in exits[:RULES['max_ends_per_seat']]:
        # Assigned groups are counted by society as a protected aggregate. No real death cause is estimated.
        if st['population']<=st['assigned_groups']:
            break
        k=p['cohort'];place=p['place']
        cohorts[k]['population']-=1;st['population']-=1
        local['lifespan_ends']+=1;local['cohorts'][k]['lifespan_ends']+=1
        del people[p['id']]
        if place in colonies:
            colonies[place]['population']-=1
        if place in cities and 'population' in cities[place]:cities[place]['population']-=1
        job=gen['school']
        if job and job['resident']==p['id']:
            gen['school']=None
            ev('occupation_cancelled',s,'An apprenticeship ended with the registered lifespan exit.',
               resident=p['id'],private_to=[s],deltas={})
        record('vital_lifespan_ended',p,-1)

    keys=sorted(cohorts); eligibility=keys[turn%len(keys):]+keys[:turn%len(keys)]
    for k in keys:
        ledger=local['cohorts'][k]
        ledger['fully_fed']=ledger['fully_fed']+1 if cohorts[k]['missing']==0 and cohorts[k]['fed']>0 else 0
    born=0
    for k in eligibility:
        if born>=RULES['max_births_per_seat']:break
        household=cohorts[k];ledger=local['cohorts'][k]
        if (ledger['fully_fed']<RULES['stability_for_birth'] or household['population']>=household['shelter']
                or st['population']+st['lodging_used']>=st['shelter'] or st['food']<RULES['food_buffer_for_birth']):
            continue
        family=[p for p in people.values() if p['cohort']==k]
        num=Counter(p['place'] for p in family)
        shelter={j:q['shelter'] for j,q in colonies.items() if q['cohort']==k}
        shelter[homes]=household['shelter']-sum(shelter.values())
        vacancies=[j for j in sorted(shelter) if num[j]<shelter[j]
                   and sum(p['place']==j and generations.age_group(p,turn)=='adult' for p in family)>=2]
        if homes in vacancies:
            home_shelter=st['shelter']-sum(x['shelter'] for x in colonies.values())
            if sum(p['place']==homes for p in people.values())+st['lodging_used']>=home_shelter:
                vacancies.remove(homes)
        if not vacancies:continue
        site=homes if homes in vacancies else vacancies[0]
        p=generations._resident(gen,s,k,site,turn,'born-in-map',0)
        household['population']+=1;st['population']+=1
        if site in colonies:
            colonies[site]['population']+=1
        if site in cities and 'population' in cities[site]:cities[site]['population']+=1
        local['births']+=1;ledger['births']+=1;ledger['fully_fed']=0;born+=1
        record('vital_birth',p,1)

    # Preserve society’s existing labor shortages instead of replacing them or deducting them twice.
    for k,g in cohorts.items():
        active=[p for p in people.values() if p['cohort']==k]
        mature=sum(generations.age(p,turn)==generations.RULES['young_until'] and p['entered_turn']<turn
                   for p in active)
        of_age=sum(generations.RULES['young_until']<=generations.age(p,turn)<RULES['retirement_index']
                   for p in active)
        prior=g['worker_base']
        g['worker_base']=min(of_age,prior+mature)
        if g['worker_base']!=prior:
            ev('vital_work_age_changed',s,'Fictional working-age capacity changed.',
               cohort=k,previous=prior,capacity=g['worker_base'],private_to=[s],deltas={})
    new_free=max(0,sum(g['worker_base'] for g in cohorts.values())-st['assigned_groups'])
    st['workers']=min(new_free,max(0,original_workers+new_free-base_before))
    if st['workers']!=original_workers:
        ev('vital_worker_change',s,'Updated civilian labor without changing assigned groups.',
           private_to=[s],deltas={'workers':st['workers']-original_workers})
    st['open_lodging']=max(0,st['shelter']-st['population']-st['lodging_used'])
    if st['population']!=len(people) or st['population']!=sum(g['population'] for g in cohorts.values()):
        raise ValueError('Vital event population deltas did not reconcile')
    assert st['population']-population_before==sum(x['kind']=='vital_birth' for x in local['last_events'])-sum(
        x['kind']=='vital_lifespan_ended' for x in local['last_events'])
