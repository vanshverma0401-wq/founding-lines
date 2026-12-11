"""Cohort apprenticeship, spendable savings, wage distribution and cooperative membership."""
from __future__ import annotations

from copy import deepcopy

ORDERS=('tuition_grant','apprentice','train_apprentice','wage_policy','pledge_cooperative')
ROLES=('grower','craftworker')
POLICIES=('direct','equal_share','hardship_first')
RULES={'reserve_credits':24,'savings_by_cohort':[3,1],'tuition':2,'timber':2,'effort':2,
       'training_turns':2,'grant':1,'pledge':1,'gross_wage':2,'grant_max_per_cohort':2,
       'cooperative_approval_missing_max':2,'tuition_fund_floor':4}
PROMPT=(
    'Household savings can pay for apprenticeships and civic cooperative membership. A settled cohort '
    'can start a grower or craftworker apprenticeship with two savings credits, two timber and two effort; '
    'train it on two later turns at two effort. Give a limited tuition grant (one municipal credit) to '
    'a qualifying cohort unable to pay. Credentials earn finite municipal wages only in turns with actual relevant '
    'farm or wood production. Direct policy pays workers; a combined two-cohort cooperative unlocks equal or '
    'hardship-first shares of its actual wages. Cooperative applications cost one credit per approved member cohort.'
)


def initialize(w):
    if 'mobility' in w:
        raise ValueError('Mobility already initialized')
    w['mobility']={}
    for s,h in sorted(w['society'].items()):
        accounts={}
        for j,key in enumerate(sorted(h['cohorts'])):
            accounts[key]={'savings':RULES['savings_by_cohort'][j%2],'grants':0,'wages':0,
                           'credentials':[],'course':None}
        w['mobility'][s]={'accounts':accounts,'treasury':RULES['reserve_credits'],
                          'cooperative':{'members':[],'escrow':0,'formed_turn':None},
                          'policy':'direct'}
    return w


def band(savings):
    return 'low' if savings<2 else ('buffered' if savings<5 else 'established')


def observation(w,s,o):
    local=w['mobility'][s]; households=w['society'][s]['cohorts']; ac=local['accounts']
    candidates=[]
    for key,m in sorted(ac.items()):
        if m['course'] is None and households[key]['worker_base']>=2:
            candidates.extend(key+'@'+k for k in ROLES if k not in m['credentials'])
    o['mobility']={**deepcopy(local),'rules':deepcopy(RULES),
                   'wealth_bands':{k:band(m['savings']) for k,m in sorted(ac.items())}}
    o['targets'].update(
        tuition_grant=[k for k,v in sorted(ac.items()) if v['savings']<RULES['tuition']
                       and v['grants']<RULES['grant_max_per_cohort'] and local['treasury']>RULES['tuition_fund_floor']],
        apprentice=[k for k in candidates if ac[k.rsplit('@',1)[0]]['savings']>=RULES['tuition']],
        train_apprentice=[k for k,v in sorted(ac.items()) if v['course']],
        wage_policy=[p for p in POLICIES if p!=local['policy']
                     and (p=='direct' or local['cooperative']['formed_turn'] is not None)],
        pledge_cooperative=[k for k,v in sorted(ac.items()) if k not in local['cooperative']['members']
                            and v['savings']>=RULES['pledge'] and
                            households[k].get('missing',0)<=RULES['cooperative_approval_missing_max']],
    )
    return o


def _total(local):
    return local['treasury']+local['cooperative']['escrow']+sum(x['savings'] for x in local['accounts'].values())


def advance(w,out,active,obs,i,ev):
    turn=i+1
    for s,a in sorted(active.items()):
        order,target=a['order'],a['target']
        if order not in ORDERS:continue
        local=out['mobility'][s];ac=local['accounts'];st=out['seats'][s]
        head=out['society'][s]['cohorts']; before=_total(local)
        def fail(reason):
            ev('mobility_deferred',s,f"Livelihood: {reason}.",order=order,reason=reason,private_to=[s],deltas={})
        if target not in obs[s]['targets'][order]:
            fail('target is not available in the recorded observation');continue
        if order=='tuition_grant':
            grant=RULES['grant']
            if local['treasury']-grant<RULES['tuition_fund_floor']:
                fail('the treasury grant floor applies');continue
            old=band(ac[target]['savings'])
            local['treasury']-=grant;ac[target]['savings']+=grant;ac[target]['grants']+=1
            ev('tuition_granted',s,'Transferred a qualifying tuition grant to household savings.',
               cohort=target,treasury_delta=-grant,savings_delta=grant,band_before=old,
               band_after=band(ac[target]['savings']),private_to=[s],deltas={})
        elif order=='wage_policy':
            prior=local['policy'];local['policy']=target
            ev('wage_rule_changed',s,f"Recorded {target} wage allocation beginning next turn.",
               before=prior,after=target,private_to=[s],deltas={})
        elif order=='pledge_cooperative':
            coop=local['cooperative'];dues=RULES['pledge']
            if ac[target]['savings']<dues or head[target].get('missing',0)>RULES['cooperative_approval_missing_max']:
                fail('the household no longer meets its stated participation conditions');continue
            # Approval is determined by the household’s own depicted minimum everyday needs, not attributed to real people.
            ac[target]['savings']-=dues;coop['escrow']+=dues;coop['members'].append(target)
            formed=False
            if len(coop['members'])>=2 and coop['formed_turn'] is None:
                formed=True;coop['formed_turn']=turn
            ev('cooperative_approved',s,'A household approved dues and joined the livelihood cooperative.',
               cohort=target,dues=dues,savings_delta=-dues,escrow_delta=dues,formed=formed,
               private_to=[s],deltas={})
        elif order=='apprentice':
            cohort,role=target.split('@');m=ac[cohort]
            tuition=RULES['tuition'];wood=RULES['timber']; effort=RULES['effort']
            if m['savings']<tuition or st['timber']<wood or a['effort']<effort:
                fail(f'requires {tuition} savings credits, {wood} timber and {effort} effort');continue
            m['savings']-=tuition;local['treasury']+=tuition;st['timber']-=wood
            m['course']={'role':role,'started_turn':turn,'work_done':0}
            ev('apprenticeship_started',s,f"Paid to begin a {role} apprenticeship.",
               cohort=cohort,role=role,savings_delta=-tuition,treasury_delta=tuition,
               private_to=[s],deltas={'timber':-wood})
        else:
            m=ac[target]; course=m['course']
            if a['effort']<RULES['effort'] or course['started_turn']>=turn:
                fail('apprenticeship needs two effort in a later turn');continue
            if head[target]['worker_base']<2:
                fail('household no longer has sufficient working members');continue
            course['work_done']+=1;done=course['work_done']==RULES['training_turns']
            role=course['role']
            if done:
                m['course']=None;m['credentials']=sorted(m['credentials']+[role])
            ev('apprenticeship_completed' if done else 'apprenticeship_worked',s,
               f"Apprenticeship {course['work_done']}/{RULES['training_turns']}.",cohort=target,
               role=role,work_done=course['work_done'],private_to=[s],deltas={})
        if _total(local)!=before:raise ValueError('Household credit transfer did not reconcile')


def wages(w,out,s,action,food_produced,timber_produced,ev):
    """Book wages from prior credential/policy state and actual settled production."""
    previous=w['mobility'][s];local=out['mobility'][s]; before=_total(local)
    households=w['society'][s]['cohorts']
    slots={'grower':action['farm'] if food_produced>0 else 0,
           'craftworker':action['wood'] if timber_produced>0 else 0}
    candidates={k:[role for role in v['credentials'] if slots[role]>0]
                for k,v in previous['accounts'].items() if households[k]['worker_base']>=2}
    rank=sorted(candidates,reverse=bool(out['turn']%2))
    # Workers eligible in just one area take its role first; never pay more market
    # slots than the realized farm/wood work order supplied.
    rank.sort(key=lambda k:len(candidates[k]))
    eligible=[]
    for k in rank:
        chosen=next((r for r in candidates[k] if slots[r]>0),None)
        if chosen is not None:
            slots[chosen]-=1;eligible.append(k)
    pooled=0; members=set(previous['cooperative']['members'])
    policy=previous['policy']
    direct={k:0 for k in previous['accounts']}
    for k in eligible:
        pay=min(local['treasury'],RULES['gross_wage']);local['treasury']-=pay
        if policy=='direct' or k not in members:direct[k]+=pay
        else:pooled+=pay
    order=sorted(members)
    if out['turn']%2:order.reverse()
    if policy=='hardship_first':
        order.sort(key=lambda k:(-households[k].get('missing',0),previous['accounts'][k]['savings']))
    for j in range(pooled):
        direct[order[0] if policy=='hardship_first' else order[j%len(order)]]+=1
    for k,qty in sorted(direct.items()):
        if not qty:continue
        acct=local['accounts'][k];old=band(acct['savings'])
        acct['savings']+=qty;acct['wages']+=qty
        ev('cohort_wage_paid',s,f'Paid {qty} existing credits under the {policy} wage rule.',
           cohort=k,savings_delta=qty,treasury_delta=-qty,policy=policy,band_before=old,
           band_after=band(acct['savings']),private_to=[s],deltas={})
    if _total(local)!=before:raise ValueError('Household wages did not reconcile')
