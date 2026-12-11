"""Optional private arbitration for a fictional game covenant installment.

This module has no legal authority outside the simulation. Requests, informed
consent and decisions are recorded game orders, not assumptions from prose.
"""
from __future__ import annotations

from collections import defaultdict
from copy import deepcopy

import diplomacy

ORDERS=('request_arbitration','consent_arbitration','decline_arbitration','decide_arbitration')
DEFAULT={'award_cap':4,'consent_window':4,'review_window':3}
PROMPT=(
    "Fictional covenant review: a recipient can request_arbitration a listed missed installment "
    "by covenant ID@breach turn@known third seat. This does not send evidence to the reviewer. "
    "Both actual named covenant parties must individually consent_arbitration by case ID; then "
    "only the parties and that third seat see the minimized installment record. Consent permits "
    "payment of a funded award no larger than the listed disputed food amount. decline_arbitration "
    "before review stops future review but cannot make already authorized evidence unseen. The named "
    "reviewer can decide_arbitration by case ID@amount, with amount 0 for no award. A funded award "
    "transfers existing private stock once; no payment occurs if the stock is insufficient."
)


def prepare(c,raw):
    if not c.get('diplomacy'):
        raise ValueError('arbitration requires geographic diplomacy')
    if not isinstance(raw,dict) or set(raw)-set(DEFAULT):
        raise ValueError('arbitration allows only award_cap, consent_window, review_window')
    result={**DEFAULT,**raw}
    for key,v in result.items():
        maximum=12 if key=='award_cap' else 8
        if type(v) is not int or not 1<=v<=maximum:
            raise ValueError(f'{key} must be an integer between 1 and {maximum}')
    return result


def initialize(w):
    if 'diplomacy' not in w or 'arbitration' in w:
        raise ValueError('arbitration requires an initialized diplomacy ledger and must be initialized once')
    w['arbitration']={'cases':{}}
    return w


def _group(case):
    parties=set(case['parties'])
    if case['authorized_turn'] is not None:
        parties.add(case['reviewer'])
    return sorted(parties)


def decision_target(case):
    cap=case['max_food']
    return [f"{case['id']}@{amount}" for amount in range(cap+1)]


def observation(c,w,s,o):
    now=o['turn']
    source=w['arbitration']['cases']
    visible={k:deepcopy(c) for k,c in sorted(source.items()) if s in _group(c)}
    disputes={(c['covenant'],c['installment_turn']) for c in visible.values() if s in c['parties']}
    requests=[]
    for key,v in sorted(o['diplomacy']['covenants'].items()):
        if v['to']!=s:continue
        reviewers=sorted(k for k in o['contacts'] if k not in (v['from'],v['to']))
        for h in sorted(v['history'],key=lambda x:x['turn']):
            if h['state']!='breached' or h['turn']>=now or (key,h['turn']) in disputes:continue
            requests.extend(f"{key}@{h['turn']}@{r}" for r in reviewers)
    contestable=[case for case in visible.values() if s in case['parties'] and
                 ((case['status']=='awaiting_consent' and now<=case['consent_until']) or
                  (case['status']=='authorized' and now<=case['review_until']))]
    targets=o['targets']
    targets.update(
        request_arbitration=requests,
        consent_arbitration=[p['id'] for p in contestable if p['status']=='awaiting_consent' and
                             s not in p['consents'] and p['reviewer'] in o['contacts']],
        decline_arbitration=[p['id'] for p in contestable],
        decide_arbitration=[menu for p in visible.values() if p['status']=='authorized' and
                            s==p['reviewer'] and now<=p['review_until'] for menu in decision_target(p)],
    )
    o['arbitration']={'cases':visible,'rules':deepcopy(c['arbitration'])}
    return o


def _find_breach(w,cid,turn):
    cov=w['diplomacy']['covenants'].get(cid)
    if not cov:return None,None
    return cov,next((x for x in cov['history'] if x['turn']==turn and x['state']=='breached'),None)


def _installment_food(w,cov):
    return cov.get('terms',{}).get('food',diplomacy.RULES['grain_per_turn'])


def _evidence(w,cid,turn):
    cov,breach=_find_breach(w,cid,turn)
    if not breach:raise ValueError('arbitration must refer to a recorded breach')
    return {'covenant':cid,'respondent':cov['from'],'claimant':cov['to'],
            'offered_turn':cov['offered_turn'],'accepted_turn':cov.get('accepted_turn'),
            'installment':{'turn':turn,'state':'breached','food_due':_installment_food(w,cov)}}


def advance(c,w,out,active,obs,i,ev):
    now=i+1
    prior=w['arbitration']['cases'];cases=out['arbitration']['cases'];rules=c['arbitration']
    seen={(j['covenant'],j['installment_turn']) for j in prior.values()}
    consents=defaultdict(set);declines=defaultdict(set);decisions={}
    def emit(kind,s,message,case,**details):
        ev(kind,s,message,case=case['id'],private_to=_group(case),**details)
    def deny(s,reason):
        ev('arbitration_deferred',s,f'Fictional review order did not proceed: {reason}.',
           private_to=[s],reason=reason)
    for s,a in sorted(active.items()):
        order,detail=a['order'],a['target']
        if order not in ORDERS:continue
        if detail not in obs[s]['targets'][order]:
            deny(s,'target is not in your recorded authority');continue
        if order=='request_arbitration':
            cid,str_turn,reviewer=detail.split('@')
            breached=int(str_turn)
            cov,h=_find_breach(w,cid,breached)
            if (not h or cov['to']!=s or reviewer in (s,cov['from']) or reviewer not in w['seats'] or
                reviewer not in obs[s]['contacts'] or (cid,breached) in seen):
                deny(s,'no unique assessed breach or eligible third seat was found');continue
            reviewed_food=min(rules['award_cap'],_installment_food(w,cov))
            case={'id':f'arbitration-{now:03d}-{s}','covenant':cid,'installment_turn':breached,
                  'claimant':s,'respondent':cov['from'],'parties':sorted((s,cov['from'])),
                  'reviewer':reviewer,'requested_turn':now,'consent_until':now+rules['consent_window'],
                  'review_until':None,'consents':[],'authorized_turn':None,'status':'awaiting_consent',
                  'max_food':reviewed_food,'evidence':None,'outcome':None}
            cases[case['id']]=case;seen.add((cid,breached))
            emit('arbitration_requested',s,'Requested a third-seat fictional review. Evidence remains undisclosed.',case)
        elif order in ('consent_arbitration','decline_arbitration'):
            curr=prior.get(detail)
            if not curr or s not in curr['parties']:
                deny(s,'only an original covenant party can give or decline consent');continue
            if order=='consent_arbitration':
                if (curr['status']!='awaiting_consent' or now>curr['consent_until']
                    or curr['reviewer'] not in obs[s]['contacts']):
                    deny(s,'consent window or qualification no longer applies');continue
                consents[detail].add(s)
            else:
                if curr['status'] not in ('awaiting_consent','authorized'):
                    deny(s,'review is no longer pending');continue
                declines[detail].add(s)
        else:
            key,amount=detail.split('@');amount=int(amount);curr=prior.get(key)
            if (not curr or curr['status']!='authorized' or curr['reviewer']!=s or s in curr['parties'] or
                now>curr['review_until'] or not 0<=amount<=curr['max_food']):
                deny(s,'only the named independent reviewer can act within that cap and window');continue
            decisions[key]=(s,amount)

    executable=[]
    for key,old in sorted(prior.items()):
        case=cases[key]
        if declines[key]:
            case.update(status='withdrawn' if old['authorized_turn'] else 'declined',
                        outcome={'turn':now,'food_awarded':0,'food_paid':0,'reason':'consent was declined or withdrawn'})
            for s in sorted(declines[key]):
                emit('arbitration_withdrawn',s,'An actual party stopped future review without a stock transfer.',case)
            continue
        if old['status']=='awaiting_consent':
            case['consents']=sorted(set(old['consents'])|consents[key])
            for s in sorted(consents[key]):
                emit('arbitration_consented',s,'This party consented to the named review and capped award rule.',case)
            if set(case['consents'])==set(case['parties']):
                case.update(status='authorized',authorized_turn=now,review_until=now+rules['review_window'],
                            evidence=_evidence(w,case['covenant'],case['installment_turn']))
                emit('arbitration_authorized',case['claimant'],
                     'Both parties consented; the named reviewer received the narrow installment evidence.',case)
            elif now>=case['consent_until']:
                case.update(status='expired',outcome={'turn':now,'food_awarded':0,'food_paid':0,'reason':'both consents did not arrive'})
                emit('arbitration_expired',case['claimant'],'The case closed without sharing evidence to the proposed reviewer.',case)
        elif old['status']=='authorized':
            if key in decisions:
                reviewer,food=decisions[key]
                if not food:
                    case.update(status='dismissed',outcome={'turn':now,'food_awarded':0,'food_paid':0,'reason':'reviewer declined an award'})
                    emit('arbitration_dismissed',reviewer,'The named reviewer made no award. No stock moved.',case)
                else:
                    executable.append((reviewer,food,case))
            elif now>=case['review_until']:
                case.update(status='expired',outcome={'turn':now,'food_awarded':0,'food_paid':0,'reason':'review window expired'})
                emit('arbitration_expired',case['claimant'],'The authorized review expired with no award.',case)

    # Every simultaneous award for a given payer is priced against the same stock.
    # Failure is not evidence of their exact food amount, and no ID receives priority.
    costs=defaultdict(int)
    for _,food,case in executable:
        costs[case['respondent']]+=food
    blocked={s for s,v in costs.items() if out['seats'][s]['food']<v}
    for reviewer,food,case in executable:
        a,b=case['respondent'],case['claimant']
        if a in blocked:
            case.update(status='unfunded',outcome={'turn':now,'food_awarded':food,'food_paid':0,
                                                  'reason':'available food could not honor the award'})
            emit('arbitration_unfunded',reviewer,'The authorized award was not funded. No stock was transferred.',case,
                 food_awarded=food,food_paid=0)
            continue
        out['seats'][a]['food']-=food;out['seats'][b]['food']+=food
        case.update(status='settled',outcome={'turn':now,'food_awarded':food,'food_paid':food,'reason':'paid once from available food'})
        emit('arbitration_settled',reviewer,'The independently chosen award transferred existing private food once.',case,
             food_awarded=food,food_paid=food,transfers={a:{'food':-food},b:{'food':food}})
