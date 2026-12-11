"""Fictional garden variety, household allocation, and abstract service strain."""
from __future__ import annotations

from copy import deepcopy

ORDERS=('establish_garden','tend_garden','variety_policy')
POLICIES=('balanced','lower_access_first','hold')
RULES={'garden_effort':2,'garden_timber':2,'tend_effort':2,'harvest_work':2,
       'normal_yield':4,'drought_yield':2,'stock_capacity':10,'stock_lifetime':3,
       'target_variety_per_cohort':1,'labor_strain_at':4,'min_free_workers':3}
PROMPT=(
    'Establish a fictional variety garden at an available inhabited place using two timber and two effort. '
    'Two other turns of tending with two effort each harvest separate variety markers, not extra meals. '
    'Stored markers expire after three turns; during meals the chosen rule distributes one to a served '
    'household or holds inventory. The fictional planning model records variety access independently from '
    'calories. Sanitation may buffer the abstract public-service strain this simulation tracks.'
)


def initialize(w):
    if 'welfare' in w:raise ValueError('Welfare already initialized')
    w['welfare']={}
    for s,h in sorted(w['society'].items()):
        w['welfare'][s]={'gardens':{},'stock':[],'policy':'balanced',
                        'cohorts':{k:{'variety':0,'shortfall':0,'strain':0,
                                      'served_meals':0,'last_turn':0} for k in sorted(h['cohorts'])}}
    return w


def observation(w,s,o):
    state=w['welfare'][s]
    # Any disclosed garden is owned and anchored at an already known inhabited site.
    sites=sorted({o['home']}|{q['tile'] for q in w.get('settlement_development',{}).get('colonies',{}).values()
                              if q['seat']==s and q['population']>0})
    o['welfare']={**deepcopy(state),'rules':deepcopy(RULES)}
    o['targets'].update(establish_garden=[site for site in sites if site not in state['gardens']],
                        tend_garden=sorted(state['gardens']),
                        variety_policy=[p for p in POLICIES if p!=state['policy']])
    return o


def _balance(state):
    return sum(batch['stock'] for batch in state['stock'])


def advance(w,out,active,obs,i,ev):
    now=i+1
    for s,state in sorted(out['welfare'].items()):
        expired=sum(x['stock'] for x in state['stock'] if x['expires']<now)
        state['stock']=[x for x in state['stock'] if x['expires']>=now]
        if expired:
            ev('variety_spoiled',s,f"{expired} stored variety markers expired.",variety_delta=-expired,
               private_to=[s],deltas={})
        a=active[s];order,target=a['order'],a['target']
        if order not in ORDERS:continue
        seat=out['seats'][s]
        def fail(reason):
            ev('welfare_deferred',s,'Garden: '+reason+'.',order=order,reason=reason,private_to=[s],deltas={})
        if target not in obs[s]['targets'][order]:
            fail('target is not available in the recorded observation');continue
        if order=='variety_policy':
            old=state['policy'];state['policy']=target
            ev('variety_rule_enacted',s,f"Enacted {target} variety distribution.",
               before=old,after=target,private_to=[s],deltas={})
        elif order=='establish_garden':
            timber=RULES['garden_timber']; effort=RULES['garden_effort']
            if a['effort']<effort or seat['timber']<timber:
                fail(f'requires {effort} effort and {timber} timber');continue
            seat['timber']-=timber
            state['gardens'][target]={'id':f'garden-{s}@{target}','seat':s,'tile':target,'work':0,
                                      'started_turn':now,'harvest_count':0,'last_yield':0}
            ev('garden_established',s,'Established a real game variety garden.',
               where=target,garden=state['gardens'][target]['id'],private_to=[s],deltas={'timber':-timber})
        else:
            garden=state['gardens'][target]
            if a['effort']<RULES['tend_effort'] or now<=garden['started_turn']:
                fail('requires two effort in a later season');continue
            garden['work']+=1
            if garden['work']<RULES['harvest_work']:
                ev('garden_tended',s,f"Garden work {garden['work']}/{RULES['harvest_work']}.",
                   where=target,garden=garden['id'],progress=garden['work'],private_to=[s],deltas={})
                continue
            maximum=RULES['drought_yield'] if obs[s]['harvest']==1 else RULES['normal_yield']
            yield_=min(maximum,max(0,RULES['stock_capacity']-_balance(state)))
            if yield_:
                state['stock'].append({'source':garden['id'],'created':now,'expires':now+RULES['stock_lifetime'],
                                       'stock':yield_})
            garden.update(work=0,last_yield=yield_,harvest_count=garden['harvest_count']+1)
            ev('garden_harvested',s,f"Stored {yield_} variety markers; no regular meals were added.",
               garden=garden['id'],where=target,variety_delta=yield_,unstocked=maximum-yield_,
               private_to=[s],deltas={})


def after_feed(out,s,turn,ev):
    w=out['welfare'][s];seat=out['seats'][s];health=out.get('ecology',{}).get('services',{}).get(s,{})
    coal=out['society'][s]['cohorts'];keys=sorted(coal)
    if any(w['cohorts'][k]['last_turn']>=turn for k in keys):
        raise ValueError('Household variety already settled at this turn')
    rotated=keys[turn%len(keys):]+keys[:turn%len(keys)]
    if w['policy']=='lower_access_first':
        rotated.sort(key=lambda k:(-coal[k]['missing'],w['cohorts'][k]['variety']))
    if w['policy']!='hold':
        available=_balance(w)
        served={k:int(coal[k]['fed']>0 and j<available) for j,k in
                enumerate(k for k in rotated if coal[k]['fed']>0)}
    else:
        served={}
    spent=sum(served.values()); remaining=spent
    for batch in sorted(w['stock'],key=lambda x:(x['expires'],x['source'])):
        consume=min(remaining,batch['stock']);batch['stock']-=consume;remaining-=consume
    if remaining:raise ValueError('Household variety exceeded reconciled stock')
    w['stock']=[x for x in w['stock'] if x['stock']]
    if spent:
        ev('variety_distributed',s,f"Assigned {spent} stored variety markers to served meals.",
           distribution=served,variety_delta=-spent,private_to=[s],deltas={})
    for k,g in sorted(coal.items()):
        state=w['cohorts'][k];prev=state['strain']
        marker=served.get(k,0); short=max(0,RULES['target_variety_per_cohort']-marker)
        # This is a fictional service-pressure index, not an estimate of health.
        increase=int(bool(g['missing']))+short
        recovery=(1 if not short and not g['missing'] else 0)+int(bool(health.get('sanitation')))
        state.update(variety=marker,shortfall=short,strain=max(0,min(12,prev+increase-recovery)),
                     served_meals=g['fed'],last_turn=turn)
        if state['strain']!=prev:
            ev('household_variety_strain',s,f"Fictional household service strain {prev} → {state['strain']}.",
               cohort=k,variety=marker,regular_meals=g['fed'],strain_before=prev,
               strain_after=state['strain'],sanitation_buffer=bool(health.get('sanitation')),
               private_to=[s],deltas={})
    loss=int(max(x['strain'] for x in w['cohorts'].values())>=RULES['labor_strain_at'] and
             seat['workers']>RULES['min_free_workers'] and not health.get('last_work_loss'))
    seat['workers']-=loss
    if loss:
        ev('variety_labor_effect',s,'Fictional service strain reduced next-turn labor by one.',
           private_to=[s],deltas={'workers':-loss})
    return loss
