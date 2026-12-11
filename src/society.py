"""Fictional cohorts, meal access policies, and persistent capability studies."""
from __future__ import annotations

from copy import deepcopy

POLICIES = ('balanced', 'reserve_first')
STUDIES = {
    'soil_study': {'timber': 4, 'effort': 2, 'turns': 2,
                   'effect': 'An additional two food per turn with civilian farming.'},
    'learning_house': {'timber': 5, 'effort': 2, 'turns': 3,
                       'effect': 'One fully fed turn clears two hardship marks instead of one.'},
}
ORDERS = ('ration_policy', 'begin_study', 'work_study')
RULES = {'private_reserve_floor': 8, 'strain_at': 2, 'migration_at': 4,
         'min_cohort_population': 2, 'min_free_workers': 3,
         'growth_after': 4, 'population_limit': 40, 'soil_food_bonus': 2}
PROMPT = (
    "Households need one meal per resident. Balanced policy distributes fairly; reserve_first feeds the "
    "Hearth households first and holds eight private food before feeding the second group. The public "
    "reserve, if enabled, supplements meals only under its supplement_meals policy. Repeated hardship "
    "cuts available civilian labor and may eventually cause departure; good meals and vacant shelter allow "
    "growth. ration_policy sets the private distribution rule. begin_study pays listed timber cost once "
    "and work effort, and work_study applies effort each later turn. Two actual studies unlock soil "
    "productivity or faster hardship recovery. Use recorded IDs, required efforts and one action."
)


def initialize(w):
    if 'society' in w:
        raise ValueError('Society already initialized')
    w['society'] = {}
    for s, st in sorted(w['seats'].items()):
        n = st['population']; free = st['workers']
        workers = (free//2, free-free//2)
        dependents = n-free
        p = (workers[0]+dependents//2, workers[1]+dependents-dependents//2)
        shelter = st['shelter']-n
        cohorts = {
            s+'-hearth': {'id': s+'-hearth', 'name':'Hearth households', 'population':p[0],
                          'shelter':p[0]+shelter//2, 'worker_base':workers[0]},
            s+'-river': {'id': s+'-river', 'name':'Riverside households', 'population':p[1],
                         'shelter':p[1]+shelter-shelter//2, 'worker_base':workers[1]},
        }
        for g in cohorts.values():
            g.update(strain=0, stability=0, worker_loss=0, fed=0, missing=0, public_meals=0)
        w['society'][s] = {'cohorts':cohorts, 'policy':'balanced',
                           'capabilities':[], 'study':None, 'departures':0, 'arrivals':0}
    return w


def tech(local):
    data=local.get('profile',{}).get('technologies',{})
    return {k:{**v,**data.get(k,{})} for k,v in STUDIES.items()}


def observation(w,s,obs):
    local = w['society'][s]
    paths=tech(local);rules=deepcopy(RULES)
    if 'profile' in local:
        rules['private_reserve_floor']=local['profile'].get('reserve_floor',RULES['private_reserve_floor'])
        rules['soil_food_bonus']=paths['soil_study'].get('bonus',2)
    obs['society'] = {**deepcopy(local),'rules':rules,'paths':deepcopy(paths)}
    obs['targets'].update({
        'ration_policy':[p for p in POLICIES if p!=local['policy']],
        'begin_study':sorted(k for k,v in paths.items() if k not in local['capabilities'] and all(x in local['capabilities'] for x in v.get('requires',[]))) if local['study'] is None else [],
        'work_study':[local['study']['id']] if local['study'] else [],
    })
    return obs


def production_bonus(w,s):
    local=w['society'][s]
    return tech(local)['soil_study'].get('bonus',RULES['soil_food_bonus']) if 'soil_study' in local['capabilities'] else 0


def advance(w,out,active,obs,i,ev):
    for s in sorted(active):
        a = active[s]; order = a['order']; target = a['target']
        if order not in ORDERS:
            continue
        local = out['society'][s]; stock = out['seats'][s]
        def fail(reason):
            ev('society_deferred',s,f'{order}: {reason}.',order=order,reason=reason,deltas={})
        if target not in obs[s]['targets'][order]:
            fail('target not available in the recorded observation');continue
        if order=='ration_policy':
            prior=local['policy'];local['policy']=target
            ev('distribution_policy',s,f'Changed the private meal distribution rule to {target}.',
               before=prior,after=target,deltas={})
            continue
        study = tech(local)[target]; cost = study['timber'] if order=='begin_study' else 0
        if a['effort']<study['effort'] or stock['timber']<cost:
            fail(f"requires {study['effort']} effort and {cost} timber");continue
        if order=='begin_study':
            stock['timber']-=cost
            local['study']={'id':target,'progress':0,'turns_required':study['turns'],'started_turn':i+1}
            ev('study_started',s,f'Started {target}; paid {cost} timber once.',study=target,
               progress=0,required=study['turns'],deltas={'timber':-cost})
        else:
            item=local['study'];item['progress']+=1
            if item['progress']==study['turns']:
                local['capabilities']=sorted(local['capabilities']+[target]);local['study']=None
                effect=study['effect'] if 'bonus' not in study else f"Scenario-specific {study['bonus']} capability bonus."
                ev('study_completed',s,f"Completed {target}: {effect}",study=target,
                   progress=item['progress'],required=study['turns'],deltas={})
            else:
                ev('study_worked',s,f"Worked on {target} ({item['progress']}/{study['turns']}).",
                   study=target,progress=item['progress'],required=study['turns'],deltas={})


def distribute(amount, demand):
    """Repeated round-robin allocation, stable starting cohort supplied by caller."""
    given={k:0 for k in demand}
    while amount and any(given[k]<demand[k] for k in given):
        for k in given:
            if amount and given[k]<demand[k]:
                given[k]+=1;amount-=1
    return given


def feed(out,s,i,ev):
    local=out['society'][s]; st=out['seats'][s]; groups=local['cohorts']
    keys=sorted(groups)
    start=i%len(keys); seq=keys[start:]+keys[:start]
    demand={k:groups[k]['population'] for k in keys}
    if local['policy']=='reserve_first':
        f1=min(demand[keys[0]],st['food'])
        f2=min(demand[keys[1]],max(0,st['food']-f1-local.get('profile',{}).get('reserve_floor',RULES['private_reserve_floor'])))
        private=dict(zip(keys,(f1,f2)))
    else:
        private=distribute(st['food'],{k:demand[k] for k in seq})
    reserve=out.get('civic',{}).get('reserves',{}).get(s)
    unmet={k:demand[k]-private[k] for k in seq}
    public=distribute(reserve['food'] if reserve and reserve['policy']=='supplement_meals' else 0,unmet)
    private_count=sum(private.values()); public_count=sum(public.values())
    st['food']-=private_count
    if public_count:
        reserve['food']-=public_count
        ev('household_reserve_release',s,f'Released {public_count} public meals to underserved households.',
           public_food=public_count,deltas={'public_food':-public_count})
    care={k:0 for k in keys}
    care_mode='town_care' in out
    if care_mode:
        from town_care import allocate
        care=allocate(out,s,i+1,private,public,ev)
    missing=sum(demand[k]-private[k]-public[k]-care[k] for k in keys)
    st['unfed_total']+=missing
    ev('meals',s,f'Served {private_count+public_count+sum(care.values())}/{sum(demand.values())} household meals.',
       food=private_count,public_food=public_count,unfed=missing,
       **({'town_care_food':sum(care.values())} if care_mode else {}))
    for k in seq:
        g=groups[k]; shortage=demand[k]-private[k]-public[k]-care[k]
        g.update(fed=private[k]+public[k]+care[k],missing=shortage,public_meals=public[k])
        g['strain']=g['strain']+1 if shortage else max(0,g['strain']-(tech(local)['learning_house'].get('bonus',2) if 'learning_house' in local['capabilities'] else 1))
        g['stability']=0 if shortage else g['stability']+1
        incoming=0
        # Departure and growth update population and labor baseline separately from group assignment.
        desired_workers=sum(x['worker_base'] for x in groups.values())
        if (g['strain']>=RULES['migration_at'] and g['population']>RULES['min_cohort_population']
                and g['worker_base'] and desired_workers-st['assigned_groups']>RULES['min_free_workers']):
            g['population']-=1;g['worker_base']-=1;g['strain']=RULES['strain_at']
            local['departures']+=1;incoming=-1
        elif (g['stability']>=RULES['growth_after'] and g['population']<g['shelter']
              and sum(x['population'] for x in groups.values())<RULES['population_limit']
              and sum(x['population'] for x in groups.values())+st['lodging_used']<st['shelter']):
            g['population']+=1;g['worker_base']+=1;g['stability']=0
            local['arrivals']+=1;incoming=1
        if incoming:
            ev('household_arrival' if incoming==1 else 'household_departure',s,
               f"{g['name']}: one resident {'joined' if incoming==1 else 'left'}.",cohort=k,
               population=g['population'],deltas={'population':incoming})
        g['worker_loss']=int(g['strain']>=RULES['strain_at'] and g['worker_base']>0)
        ev('household_meals',s,f"{g['name']}: {g['fed']}/{demand[k]} meals during this turn.",cohort=k,
           demand=demand[k],supplied=g['fed'],missing=shortage,private=private[k],public=public[k],
           strain=g['strain'],worker_loss=g['worker_loss'],deltas={},
           **({'town_care_food':care[k]} if care_mode else {}))
    st['population']=sum(g['population'] for g in groups.values())
    st['open_lodging']=max(0,st['shelter']-st['population']-st['lodging_used'])
    free=sum(g['worker_base'] for g in groups.values())-st['assigned_groups']
    loss=min(max(0,free-RULES['min_free_workers']),sum(g['worker_loss'] for g in groups.values()))
    workers=free-loss
    if workers!=st['workers']:
        ev('household_workforce',s,f'{workers} residents are available for civilian work next turn.',
           assigned_groups=st['assigned_groups'],strain_loss=loss,deltas={'workers':workers-st['workers']})
        st['workers']=workers
