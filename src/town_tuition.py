"""Optional funded education between a home wage account and a town household."""
from copy import deepcopy
from mobility import RULES as MOBILITY, ROLES as MOBILITY_ROLES

ORDERS=('fund_town_tuition',)
COSTS={'fund_town_tuition':(1,0)}
RULES={'tuition':MOBILITY['tuition'],'minimum_guild_earnings':3,'donor_floor':1}
PROMPT=("A home household can fund apprenticeship at a different cohort's inhabited town using the savings "
        "it actually holds. A named resident must have earned at least three unpledged credits on verified "
        "home Toolworks receipts. Transfer two existing savings credits with one effort; the town household "
        "must be below tuition cost. This does not enroll or train anyone. Afterward ordinary apprenticeship "
        "uses its own tuition, materials and labor. Each receipt remains one earned credit opportunity, "
        "and a donor retains at least one savings credit.")


def initialize(w):
    w['town_tuition']={s:{'earnings':{},'receipts':{},'grants':[]} for s in sorted(w['seats'])}


def _towns(w,s):
    return {k:t for k,t in w['settlement_development']['colonies'].items() if t['seat']==s and
            t['population']>0 and w['ownership'].get(t['tile'])==s}


def _options(w,s):
    x=w['town_tuition'][s]; options={}
    families=w['mobility'][s]['accounts'];people=w['generations'][s]['residents']
    tuition=RULES['tuition']
    for k,q in sorted(x['earnings'].items()):
        donor=people.get(q['resident']);source=q['cohort']
        if (not donor or donor['place']!=f'home-{s}' or donor['cohort']!=source or
            q['credited']-q['pledged']<RULES['minimum_guild_earnings'] or
            families[source]['savings']-tuition<RULES['donor_floor']):
            continue
        for place,t in sorted(_towns(w,s).items()):
            target=t['cohort'];acct=families[target]
            household=w['society'][s]['cohorts'][target]
            if (target==source or acct['savings']>=tuition or acct['course'] or
                household['worker_base']<2 or len(acct['credentials'])>=len(MOBILITY_ROLES)):
                continue
            options[k+'@'+place]={'origin_cohort':source,'recipient_cohort':target,'recipient_place':place}
    return options



def observation(w,s,o):
    book=w['town_tuition'][s];choices=_options(w,s)
    o['town_tuition']={'earned':deepcopy(book['earnings']),'receipt_count':len(book['receipts']),
                      'recent_grants':deepcopy(book['grants'][-6:]),'options':choices,'rules':deepcopy(RULES)}
    o['targets']['fund_town_tuition']=sorted(choices)
    return o


def advance(w,out,actions,obs,i,events,ev):
    now=i+1
    goods={r['id']:r for r in events if r['kind']=='goods_crafted'}
    for q in list(events):
        if q['kind']!='guild_payroll_paid':continue
        s=q['seat'];r=q['production_receipt'];person=q['resident'];family=q['cohort'];book=out['town_tuition'][s]
        recipe=goods.get(r)
        if (q['place']!=f'home-{s}' or not recipe or recipe['seat']!=s or
            recipe.get('specialized_at')!=q['place'] or recipe['outputs'].get('tools',0)<2):continue
        if r in book['receipts']:raise ValueError('A guild production receipt was credited twice')
        value=q['savings_delta']
        if type(value) is not int or value<=0 or value!=-q['treasury_delta']:
            raise ValueError('Town tuition requires a settled and balanced guild payroll receipt')
        key=person+':'+family
        ledger=book['earnings'].setdefault(key,{'resident':person,'cohort':family,'credited':0,'pledged':0})
        ledger['credited']+=value
        book['receipts'][r]={'resident':person,'cohort':family,'credits':value,'turn':now}
    for s,a in sorted(actions.items()):
        if a['order'] not in ORDERS:continue
        target=a['target'];where=_options(out,s).get(target)
        def fail(reason):
            ev('town_tuition_deferred',s,'Town tuition transfer did not resolve.',
               reason=reason,private_to=[s],deltas={})
        if target not in obs[s]['targets']['fund_town_tuition'] or not where:
            fail('no_eligible_receipt_backed_town_opportunity');continue
        if a['effort']<COSTS['fund_town_tuition'][0]:
            fail('unassigned_work');continue
        book=out['town_tuition'][s];key=target.split('@')[0];qty=RULES['tuition']
        ledger=book['earnings'][key];ac=out['mobility'][s]['accounts']
        source=where['origin_cohort'];destination=where['recipient_cohort']
        before=ac[source]['savings']+ac[destination]['savings']
        ac[source]['savings']-=qty;ac[destination]['savings']+=qty;ledger['pledged']+=qty
        if ac[source]['savings']+ac[destination]['savings']!=before:
            raise ValueError('Town tuition transfer did not conserve the two household savings accounts')
        record={**where,'resident':ledger['resident'],'turn':now,'credits':qty}
        book['grants'].append(record)
        ev('town_tuition_funded',s,'Transferred actual home household savings to a different town household.',
           private_to=[s],grant=deepcopy(record),cohort=destination,savings_delta=qty,
           source_savings_delta=-qty,recipient_savings_delta=qty,deltas={})
        ev('town_tuition_savings_debited',s,'Debited the funding household’s available savings.',
           private_to=[s],cohort=source,savings_delta=-qty,recipient_place=where['recipient_place'],deltas={})
