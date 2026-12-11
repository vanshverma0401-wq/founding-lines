"""Persistent civilian outpost development with an auditable location overlay.

Society remains the only population and meal ledger. A colony apportions existing
members of a named cohort across locations; it neither mints people nor demands
a second ration. Public city statistics exclude cohort and provisioning data.
"""
from __future__ import annotations

from collections import deque
from copy import deepcopy

ORDERS=('colonize','work_colony','cancel_colony')
RULES={'found_effort':3,'found_food':4,'found_timber':4,'work_effort':2,
       'work_turns':2,'relocated':3,'colony_shelter':4,'minimum_at_home_per_cohort':2,
       'max_colonies_per_seat':2}
PROMPT=(
    "Outpost development: colonize a connected owned outpost with a listed named household cohort "
    "(canonical target is outpost ID@cohort ID), spending 3 effort, 4 timber and 4 food once. "
    "Work the queued colony in two later seasons with 2 effort each, or cancel without refund. "
    "The new inhabited town adds four shelter spaces and relocates three existing residents, "
    "without creating people or paying meals twice. Chartered civilian towns are protected from contested transfer."
)


def initialize(w):
    if 'settlement_development' in w:
        raise ValueError('Settlement development already initialized')
    if 'society' not in w:
        raise ValueError('Settlement development requires a household ledger')
    w['settlement_development']={'projects':{},'colonies':{}}
    for t in w['settlements']:
        if t['id']==f"home-{t['seat']}":
            t['population']=w['seats'][t['seat']]['population']
    return w


def _coordinates(tile):
    _,x,y=tile.split('-')
    return int(x),int(y)


def _neighbors(tile):
    x,y=_coordinates(tile)
    return (f't-{a:02d}-{b:02d}' for a,b in ((x-1,y),(x+1,y),(x,y-1),(x,y+1)))


def _reachable(owned,home):
    # Claims themselves already prevent river ownership; movement here stays on owned land.
    remaining=set(owned);seen={home};q=deque([home])
    while q:
        loc=q.popleft()
        for dest in _neighbors(loc):
            if dest in remaining and dest not in seen:
                seen.add(dest);q.append(dest)
    return seen


def _allocations(w,s):
    return [x for x in w['settlement_development']['colonies'].values() if x['seat']==s]


def _quota(w,s,cohort):
    local=w['society'][s]['cohorts']
    if cohort not in local:return False
    moved=sum(x['population'] for x in _allocations(w,s) if x['cohort']==cohort)
    move=RULES['relocated'];minimum=RULES['minimum_at_home_per_cohort']
    return local[cohort]['population']-moved>=move+minimum


def _candidate(t,s,w,reachable):
    return (t.get('id','').startswith('post-') and t['seat']==s and w['ownership'].get(t['tile'])==s
            and t['tile'] in reachable and t['id'] not in w['settlement_development']['colonies'])


def observation(w,s,obs):
    state=w['settlement_development']
    projects={k:deepcopy(v) for k,v in sorted(state['projects'].items()) if v['seat']==s}
    colonies={k:deepcopy(v) for k,v in sorted(state['colonies'].items()) if v['seat']==s}
    slots=len(colonies)<RULES['max_colonies_per_seat'] and not projects
    reachable=_reachable(obs['own_tiles'],obs['home'])
    sites={x['id']:x for x in w['settlements']}
    available_cohorts=[k for k in sorted(w['society'][s]['cohorts']) if _quota(w,s,k)]
    targets=[]
    if slots:
        for p in sorted(sites):
            t=sites[p]
            if _candidate(t,s,w,reachable) and p not in state['projects']:
                targets.extend(p+'@'+k for k in available_cohorts)
    obs['settlement_development']={'projects':projects,'colonies':colonies,'rules':deepcopy(RULES)}
    obs['targets'].update(colonize=targets,work_colony=sorted(projects),cancel_colony=sorted(projects))
    return obs


def _cohort_state(out,s,cohort_id):
    return out['society'][s]['cohorts'][cohort_id]


def advance(w,out,active,obs,i,ev):
    now=i+1
    state=out['settlement_development']
    sites={x['id']:x for x in out['settlements']}
    for s,a in sorted(active.items()):
        order,target=a['order'],a['target']
        if order not in ORDERS:continue
        site=target.split('@',1)[0]
        city=sites.get(site,{})
        def fail(reason):
            # A rejected unobserved ID cannot leak an authoritative private place.
            ev('colony_deferred',s,f"{order}: {reason}.",order=order,reason=reason,deltas={})
        if target not in obs[s]['targets'][order]:
            fail('target is unavailable in the recorded observation');continue
        seat=out['seats'][s]
        if order=='colonize':
            _,cohort=target.split('@',1)
            food,timber,effort=RULES['found_food'],RULES['found_timber'],RULES['found_effort']
            reach=_reachable([k for k,v in out['ownership'].items() if v==s],obs[s]['home'])
            if not _candidate(city,s,out,reach):
                fail('ownership or the connected land corridor changed');continue
            if site in state['projects'] or not _quota(out,s,cohort):
                fail('work is already queued or the cohort no longer has enough residents');continue
            if a['effort']<effort or seat['food']<food or seat['timber']<timber:
                fail(f'requires {effort} effort, {food} private food and {timber} timber');continue
            seat['food']-=food;seat['timber']-=timber
            project={'id':site,'seat':s,'tile':city['tile'],'status':'queued','cohort':cohort,
                'started_turn':now,'work_done':0,'work_required':RULES['work_turns'],
                'paid_food':food,'paid_timber':timber}
            state['projects'][site]=project
            city['development']='queued'
            ev('colony_queued',s,'Reserved food and timber once for an outpost housing project.',
               where=city['tile'],settlement=site,work=0,required=project['work_required'],deltas={'food':-food,'timber':-timber})
            continue
        project=state['projects'].get(site)
        if not project or project['seat']!=s:
            fail('project no longer belongs to this seat');continue
        if order=='cancel_colony':
            del state['projects'][site]
            if city:city.pop('development',None)
            ev('colony_cancelled',s,'Cancelled the housing project; spent supplies were not returned.',
               where=project['tile'],settlement=site,deltas={})
            continue
        reach=_reachable([k for k,v in out['ownership'].items() if v==s],obs[s]['home'])
        if not _candidate(city,s,out,reach):
            fail('ownership or the connected land corridor changed');continue
        if a['effort']<RULES['work_effort'] or now<=project['started_turn']:
            fail('requires two work effort in a later season');continue
        progress=project['work_done']+1
        final=progress==project['work_required']
        if final and not _quota(out,s,project['cohort']):
            fail('household now needs those residents at home');continue
        project['work_done']=progress
        if not final:
            ev('colony_worked',s,f"Worked on housing ({progress}/{project['work_required']}).",
               where=project['tile'],settlement=site,work=progress,required=project['work_required'],deltas={})
            continue
        cohort=project['cohort']
        moved,shelter=RULES['relocated'],RULES['colony_shelter']
        state['colonies'][site]={'id':site,'seat':s,'tile':city['tile'],'status':'inhabited',
            'founded_turn':now,'cohort':cohort,'population':moved,'shelter':shelter,
            'meals_served':0,'public_meals':0,'meals_missing':0,'stability':0,'last_turn':now}
        del state['projects'][site]
        _cohort_state(out,s,cohort)['shelter']+=shelter
        seat['shelter']+=shelter
        seat['open_lodging']=max(0,seat['shelter']-seat['population']-seat['lodging_used'])
        city.update(development='inhabited',level=max(2,city.get('level',1)),population=moved,stability=0)
        ev('colony_founded',s,f"Completed a civilian town with {shelter} shelter spaces; {moved} residents relocated from home.",
           where=project['tile'],settlement=site,relocated=moved,deltas={'shelter':shelter})


def is_protected(w,tile):
    """Chartered civilian settlements are not lawful targets under this ruleset."""
    return any(t['tile']==tile and t['status']=='inhabited' for t in
               w.get('settlement_development',{}).get('colonies',{}).values())


def on_transfer(out,tile,new_owner,ev):
    for k,p in list(out['settlement_development']['projects'].items()):
        if p['tile']!=tile or p['seat']==new_owner:continue
        del out['settlement_development']['projects'][k]
        for t in out['settlements']:
            if t['id']==k:t.pop('development',None)
        ev('colony_cancelled',p['seat'],'Territory changed; the unfinished civilian project was cancelled.',
           where=tile,settlement=k,deltas={})


def _share(count,weights,turn):
    """Largest-remainder integer split, rotating equal fractional remainders."""
    total=sum(weights.values())
    result={k:0 for k in weights}
    if not total:return result
    count=min(total,max(0,count))
    for k,w in weights.items():
        result[k]=count*w//total
    keys=sorted(k for k,w in weights.items() if w>0)
    cycle=keys[turn%len(keys):]+keys[:turn%len(keys)]
    order=sorted(cycle,key=lambda k:-(count*weights[k]%total))
    for k in order[:count-sum(result.values())]:result[k]+=1
    return result


def after_feed(out,s,turn,ev):
    """Run once per seat after society.feed; display local outcomes without a new debit."""
    active=_allocations(out,s);seat=out['seats'][s]
    towns={x['id']:x for x in out['settlements']}
    home=towns[f'home-{s}'];home_total=0
    for key,g in sorted(out['society'][s]['cohorts'].items()):
        locations=sorted((v for v in active if v['cohort']==key),key=lambda x:x['id'])
        # Home absorbs cohort departures first. If the cohort contracts below the sum
        # of allocations, remove only the existing deficit, not a second departure.
        deficit=max(0,sum(v['population'] for v in locations)-g['population'])
        for v in reversed(locations):
            if not deficit:break
            n=min(deficit,v['population']);deficit-=n
            v['population']-=n
            ev('colony_population_adjusted',s,f"Updated location count for {n} registered cohort departures.",
               where=v['tile'],settlement=v['id'],location_delta=-n,deltas={})
        local={v['id']:v['population'] for v in locations}
        local[home['id']]=g['population']-sum(local.values())
        home_total+=local[home['id']]
        served=_share(g['fed'],local,turn)
        publicly_served=_share(g['public_meals'],served,turn)
        for v in locations:
            k=v['id'];expected=local[k];meals=served[k];civic_meals=publicly_served[k]
            local_care=out.get('town_care',{}).get('meal_windows',{}).get(s)
            if local_care:
                if local_care['turn']!=turn:raise ValueError('Local meal snapshot is not current')
                a=local_care['sites'][k][key]
                expected=a['population_at_meals'];meals=a['ordinary']+a['care_portions'];civic_meals=a['public']
                v.update(care_portions=a['care_portions'],population_at_meals=expected)
            missing=expected-meals
            stability=v['stability']+1 if expected and local[k] and not missing else 0
            v.update(meals_served=meals,public_meals=civic_meals,meals_missing=missing,stability=stability,last_turn=turn)
            town=towns[k];town.update(population=local[k],stability=stability)
            # The local snapshot retains exact food access for the owner. The public
            # event shares only the existence of an updated account, not the cohort.
            ev('colony_provisioned',s,'Recorded local provisions from this seat’s existing household meal accounting.',
               where=v['tile'],settlement=k,deltas={})
    assert home_total+sum(v['population'] for v in active)==seat['population']
    home['population']=home_total
