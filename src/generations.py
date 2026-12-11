"""Population-conserving demographic overlay and occupational learning for Founding Lines."""
from __future__ import annotations

from collections import Counter
from copy import deepcopy

OCCUPATIONS=('grower','artisan')
ORDERS=('enroll_occupation','teach_occupation')
ERAS=('founding','scholastic','networked')
RULES={'young_until':8,'elder_from':32,'school_effort':2,'school_timber':3,
       'school_turns':2,'scholastic_graduates':1,'networked_graduates':3,'networked_settlements':2}
PROMPT=(
    "A population ledger tracks residents and age by game seasons. School an eligible adult in a Learning House "
    "as grower or artisan: enroll using resident ID@occupation, spend three timber and two effort once, then use "
    "teach_occupation for two later turns at two effort each. The job improves farm or wood output by one when used. "
    "The fictional Scholastic era requires one graduate; Networked requires three, both trades, and two inhabited towns."
)


def age(p,now):
    return now-p['birth_index']


def age_group(p,now):
    n=age(p,now)
    return 'young' if n<RULES['young_until'] else ('adult' if n<RULES['elder_from'] else 'elder')


def _resident(state,s,cohort,site,now,entered_from,age_at_arrival):
    state['serial']+=1
    pid=f"resident-{s}-{state['serial']:04d}"
    p={'id':pid,'cohort':cohort,'place':site,'birth_index':now-age_at_arrival,
       'entered_turn':now,'entered_from':entered_from,'occupation':None}
    state['residents'][pid]=p
    return p


def initialize(w):
    if 'generations' in w:raise ValueError('Generations already initialized')
    w['generations']={}
    for s,h in sorted(w['society'].items()):
        local={'residents':{},'serial':0,'school':None,'era':'founding',
               'entries':0,'exits':0,'moves':0}
        w['generations'][s]=local
        for cohort,g in sorted(h['cohorts'].items()):
            for j in range(g['population']):
                # Equal founding template. Resident ages are game-season indices, not human lifespans.
                _resident(local,s,cohort,f'home-{s}',0,'founding',(5,11,15,19,24,28,31)[j%7])
    return w


def _counts(local,now):
    people=local['residents'].values()
    grouped={}
    for p in sorted(people,key=lambda p:p['id']):
        loc=grouped.setdefault(p['place'],{'young':0,'adult':0,'elder':0,'occupations':{}})
        loc[age_group(p,now)]+=1
        if p['occupation']:
            q=loc['occupations'];role=p['occupation'];q[role]=q.get(role,0)+1
    return grouped


def observation(w,s,o):
    local=w['generations'][s];now=w['turn']
    g=w['society'][s]
    can_school='learning_house' in g['capabilities'] and not local['school']
    students=[p['id'] for p in sorted(local['residents'].values(),key=lambda p:p['id'])
              if not p['occupation'] and age_group(p,now)=='adult' and p['place']==f'home-{s}']
    o['generations']={'by_location':_counts(local,now),'school':deepcopy(local['school']),
                      'era':local['era'],'rules':deepcopy(RULES),'entries':local['entries'],
                      'exits':local['exits'],'relocations':local['moves']}
    o['targets'].update(enroll_occupation=[pid+'@'+k for pid in students for k in OCCUPATIONS] if can_school else [],
                        teach_occupation=[local['school']['resident']] if local['school'] else [])
    return o


def advance(w,out,active,obs,i,ev):
    now=i+1
    for s,a in sorted(active.items()):
        order,target=a['order'],a['target']
        if order not in ORDERS:continue
        g=out['generations'][s];seat=out['seats'][s]
        def fail(reason):
            ev('education_deferred',s,'Education: '+reason+'.',order=order,reason=reason,deltas={})
        if target not in obs[s]['targets'][order]:
            fail('target was not available in the recorded observation');continue
        effort=RULES['school_effort']
        if a['effort']<effort:
            fail(f'requires {effort} effort');continue
        if order=='enroll_occupation':
            pid,kind=target.split('@',1); cost=RULES['school_timber']
            if seat['timber']<cost:
                fail(f'requires {cost} timber');continue
            resident=g['residents'][pid]
            if resident['place']!=f'home-{s}' or age_group(resident,w['turn'])!='adult':
                fail('resident is no longer eligible at the Learning House');continue
            g['school']={'resident':pid,'occupation':kind,'started':now,'progress':0}
            seat['timber']-=cost
            ev('occupation_enrolled',s,f'An adult enrolled to train as {kind}.',resident=pid,
               occupation=kind,deltas={'timber':-cost})
            continue
        job=g['school'];person=g['residents'].get(job['resident'])
        if person is None or person['place']!=f'home-{s}' or job['started']>=now:
            fail('the participant must attend at home in a later season');continue
        job['progress']+=1
        complete=job['progress']==RULES['school_turns']
        ev('occupation_completed' if complete else 'occupation_learned',s,
           f"{job['occupation'].capitalize()} schooling: {job['progress']}/{RULES['school_turns']}.",
           resident=person['id'],occupation=job['occupation'],progress=job['progress'],deltas={})
        if complete:
            person['occupation']=job['occupation'];g['school']=None


def reconcile(out,s,turn,ev):
    """Follow society and colony counts after meals; never independently debit or mint residents."""
    h=out['society'][s];local=out['generations'][s];people=local['residents'];home=f'home-{s}'
    colonies=[q for q in out.get('settlement_development',{}).get('colonies',{}).values() if q['seat']==s]
    for cid,g in sorted(h['cohorts'].items()):
        wants={q['id']:q['population'] for q in colonies if q['cohort']==cid}
        wants[home]=g['population']-sum(wants.values())
        if wants[home]<0:raise ValueError('Colony allocations exceed actual household count')
        residents=[p for p in people.values() if p['cohort']==cid]
        sites=Counter(p['place'] for p in residents)
        if len(residents)>g['population']:
            # Follow the household contraction, letting home departures take precedence.
            for _ in range(len(residents)-g['population']):
                p=min(residents,key=lambda p:(sites[p['place']]<=wants.get(p['place'],0),
                                               p['place']!=home,p['entered_turn'],p['id']))
                residents.remove(p);sites[p['place']]-=1
                del people[p['id']];local['exits']+=1
                ev('resident_departed',s,'Registered a household departure beyond the simulated map.',
                   resident=p['id'],cohort=cid,origin=p['place'],destination='outside-map',deltas={})
        while len([p for p in people.values() if p['cohort']==cid])<g['population']:
            p=_resident(local,s,cid,home,turn,'outside-map',RULES['young_until'])
            local['entries']+=1
            ev('resident_arrived',s,'Registered an incoming resident already counted by household growth.',
               resident=p['id'],cohort=cid,origin='outside-map',destination=home,deltas={})
        residents=[p for p in sorted(people.values(),key=lambda p:p['id']) if p['cohort']==cid]
        sites=Counter(p['place'] for p in residents)
        for dest,num in sorted(wants.items()):
            for _ in range(max(0,num-sites[dest])):
                candidate=next(p for p in residents if sites[p['place']]>wants.get(p['place'],0))
                src=candidate['place'];candidate['place']=dest
                sites[src]-=1;sites[dest]+=1;local['moves']+=1
                ev('resident_relocated',s,'Reconciled a resident relocation between inhabited sites.',
                   resident=candidate['id'],cohort=cid,origin=src,destination=dest,deltas={})
    if len(people)!=out['seats'][s]['population']:
        raise ValueError('Household population and resident ledger disagree')
    for p in sorted(people.values(),key=lambda p:p['id']):
        n=age(p,turn)
        if n in (RULES['young_until'],RULES['elder_from']) and p['entered_turn']<turn:
            ev('resident_aged',s,f"One resident entered the {age_group(p,turn)} cohort.",
               resident=p['id'],place=p['place'],age_band=age_group(p,turn),deltas={})
    job=local['school']
    pupil=people.get(job['resident']) if job else None
    if job and (pupil is None or pupil['place']!=home):
        local['school']=None
        ev('occupation_cancelled',s,'The enrolled resident left home; recorded tuition is not refunded.',
           resident=job['resident'],deltas={})
    paths=Counter(p['occupation'] for p in people.values() if p['occupation'])
    era='founding'
    if sum(paths.values())>=RULES['scholastic_graduates']:era='scholastic'
    if (sum(paths.values())>=RULES['networked_graduates'] and len(paths)==len(OCCUPATIONS)
            and len({p['place'] for p in people.values()})>=RULES['networked_settlements']):
        era='networked'
    if ERAS.index(era)>ERAS.index(local['era']):
        prior=local['era'];local['era']=era
        ev('era_advanced',s,f'Settlement reached the fictional {era} era.',
           prior_era=prior,era=era,graduate_count=sum(paths.values()),deltas={})


def production_bonuses(w,s,action):
    local=w['generations'][s];now=w['turn']
    present={p['occupation'] for p in local['residents'].values() if age_group(p,now)=='adult'}
    return int('grower' in present and action['farm']>0),int('artisan' in present and action['wood']>0)
