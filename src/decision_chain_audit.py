"""Exact replay decision-chain attribution, without speculation about motive or rank."""
from host_policy import receipt_host_trusted, studio_host_allowed
from collections import Counter, defaultdict
import argparse
import json
from pathlib import Path
import re
import socket

import engine
from orders import choices, interpret

FIELDS={'plant','plant_cycle','tend','harvest'}
POSTS={'offer_food','offer_timber','pledge_food','pledge_timber','counter_barter'}
MENTORSHIP={'begin_mentorship','work_mentorship','end_mentorship'}
SERVICE_WORKS={'book_service_works','work_service_works','cancel_service_works'}
CREWS={'commission_field_crew','cancel_field_crew'}
PAID_FREIGHT={'offer_workshop_freight','accept_workshop_freight','decline_workshop_freight','cancel_held_workshop_freight'}
RELIEF_VOTES={'petition_federation','approve_federation'}
ORDERS=FIELDS|POSTS|MENTORSHIP|SERVICE_WORKS|CREWS|PAID_FREIGHT|RELIEF_VOTES|{'accept','decline_barter','offer_freight','accept_freight','accept_relief','decline_freight'}
SHA=re.compile(r'(?:sha256:)?([a-f0-9]{64})')
TERMINALS={
    'field':{'field_harvested':'harvested'},
    'federation_relief':{'federation_relief_paid':'paid','federation_relief_reserve_full':'reserve_full',
                         'federation_relief_ineligible':'ineligible','federation_relief_expired':'expired',
                         'federation_relief_unfunded':'unfunded'},
    'farm_crew':{'field_crew_closed':'crew_closed'},
    'mentorship':{'mentorship_completed':'qualification_earned','mentorship_declined':'declined',
                  'mentorship_interrupted':'interrupted'},
    'service_works':{'service_works_completed':'shelter_opened','service_works_closed':'closed'},
    'barter':{'trade_cleared':'delivered','cargo_delivered':'delivered','cargo_failed':'refunded',
              'offer_expired':'expired','barter_declined':'declined','barter_pledge_withdrawn':'withdrawn'},
    'freight':{'freight_delivered':'delivered','freight_offer_expired':'expired','freight_declined':'declined',
               'workshop_freight_cancelled':'refunded'},
}
STARTS={
    'plant':('field_planted',),'plant_cycle':('field_planted',),'tend':('field_tended',),
    'harvest':('field_harvested',),'accept':('trade_cleared','cargo_dispatched'),
    'decline_barter':('barter_declined',),'offer_freight':('freight_offered',),
    'accept_freight':('freight_dispatched',),'accept_relief':('freight_dispatched',),
    'decline_freight':('freight_declined',),
    'petition_federation':('federation_relief_requested',),
    'approve_federation':('federation_relief_approved',),
    'offer_workshop_freight':('freight_offered',),'accept_workshop_freight':('freight_dispatched',),
    'decline_workshop_freight':('freight_declined',),
    'cancel_held_workshop_freight':('workshop_freight_cancelled',),
    'commission_field_crew':('field_crew_commissioned',),
    'cancel_field_crew':('field_crew_closed',),
    'begin_mentorship':('mentorship_started',),
    'work_mentorship':('mentorship_lesson','mentorship_completed'),
    'end_mentorship':('mentorship_declined',),
    'book_service_works':('service_works_booked',),
    'work_service_works':('service_works_progress','service_works_completed'),
    'cancel_service_works':('service_works_closed',),
    **{o:('offer_posted',) for o in POSTS},
}


def identity(replay,s,d):
    runtime=replay.get('runtime') or {}
    clock=runtime.get('timed') or {}
    source=d['source']; plan=runtime.get('seat_plan',{}).get('seats',{})
    assign=clock.get('assignments',{}).get(s,{}) or plan.get(s,{}) or d.get('assignment',{})
    local=clock.get('runtime_pins',{}).get('local') or runtime
    ld=local.get('assignments',{}).get(s,{})
    pin=SHA.fullmatch(ld.get('weights_sha256',''))
    label=replay['seats'][s].get('policy')
    result={'control':source,'declared_label':label,'identity_evidence':'not_a_model_choice'}
    if source not in ('model','manual-external'):
        return result
    result.update(declared_model=assign.get('model') or ld.get('id'),
                  declared_provider=assign.get('provider') or local.get('backend'))
    if source=='manual-external':
        return {**result,'identity_evidence':'operator_declared_only'}
    if clock.get('evidence')=='synthetic':
        return {**result,'control':'synthetic_adapter','identity_evidence':'not_a_model_choice'}
    # Replay verification separately reconstructs accepted raw response and engine
    # state. Pins corroborate identity in this artifact, not remote attestation.
    attempt=(d.get('attempts') or [{}])[-1]
    native_seed=(not clock or (type(ld.get('seed_base')) is int and ld['seed_base']==assign.get('seed_base')
                               and type(attempt.get('seed')) is int))
    if (pin and native_seed and ld.get('name')==label==attempt.get('model') and
        ((clock.get('evidence')=='studio-real-clock' and receipt_host_trusted(clock.get('host')) and
          assign.get('mode')=='local' and assign.get('label')==label and d.get('clock_status')=='accepted')
          or (not clock and receipt_host_trusted(local.get('machine'))))):
        return {**result,'control':'pinned_local','identity_evidence':'recorded_weight_pin',
                'weights_sha256':pin[1]}
    return {**result,'control':'declared_automatic','identity_evidence':'not_weight_verified'}


def option_evidence(o,order):
    if order not in engine.allowed_orders(o):
        return None
    # Some 'accept' targets are treaties; keep this audit's barter denominator exact.
    targets=list(choices(order,o))
    if order=='accept':
        barter={x['id'] for x in o.get('offers',[]) if x['kind'] in ('offer_food','offer_timber')}
        targets=[v for v in targets if v in barter]
    if not targets:return None
    effort,timber=o['rules']['cost_effort_timber'].get(order,(0,0))
    enough_workers=o['own']['workers']>=effort
    resolution='conditional_unchecked'
    if not enough_workers:
        resolution='insufficient_entire_workforce'
    elif order=='harvest':
        resolution='workable_if_allocated_yield_conditional'
    elif order in FIELDS:
        resolution='opening_timber_shortfall_production_can_change' if timber>o['own']['timber'] else 'costs_coverable_if_allocated'
    facts=o.get('affordances',{})
    inbound={}
    if order in ('accept','accept_freight', 'accept_relief'):
        cards=facts.get('barter_offers' if order=='accept' else 'freight_offers',{})
        for target in targets:
            if target in cards:
                card=cards[target]
                inbound[target]={k:card[k] for k in ('own_opening_stock_covers','route_evidence',
                                     'expires_round_inclusive','public_eta_rounds') if k in card}
    return {'listed':targets,'worker_feasible_targets':len(targets) if enough_workers else 0,
            'minimum_effort':effort,'timber_cost':timber,'execution_evidence':resolution,
            **({'known_inbound_terms':inbound} if inbound else {})}


def family(order):
    if order in RELIEF_VOTES:return 'federation_relief'
    if order in CREWS:return 'farm_crew'
    if order in MENTORSHIP:return 'mentorship'
    if order in SERVICE_WORKS:return 'service_works'
    return 'field' if order in FIELDS else 'freight' if 'freight' in order or order=='accept_relief' else 'barter'


def correlated(turn,s,action,kind):
    o=action['order'];target=action['target']
    if kind['kind'] not in STARTS[o]:return False
    if o=='cancel_held_workshop_freight':return kind.get('freight')==target and s in kind.get('requesters',[])
    if kind.get('seat')!=s and not (o in ('accept_freight','accept_relief','accept_workshop_freight') and kind.get('initiator')==s):
        return False
    if o=='petition_federation':return kind.get('federation')==target
    if o=='approve_federation':return kind.get('petition')==target
    if o in CREWS:
        return kind.get('field')==target and (o!='cancel_field_crew' or kind.get('reason')=='cancelled')
    if o=='begin_mentorship':
        return f"{kind.get('mentor')}@{kind.get('learner')}"==target
    if o in ('work_mentorship','end_mentorship'):
        return kind.get('mentorship')==target and (o!='end_mentorship' or kind.get('reason')=='governor_ended')
    if o=='book_service_works':
        return kind.get('client')==target
    if o=='work_service_works':
        if kind.get('works')!=target:return False
        # Last funded stage also emits a progress receipt, but it's one choice.
        return kind['kind']=='service_works_completed' or not any(
            e['kind']=='service_works_completed' and e.get('works')==target and e.get('seat')==s
            for e in turn['events'])
    if o=='cancel_service_works':
        return kind.get('works')==target and kind.get('reason')=='administrator_cancelled'
    if o in ('plant','plant_cycle'):return kind.get('tile')==target and bool(kind.get('standing'))==(o=='plant_cycle')
    if o in ('tend','harvest'):return kind.get('field')==target and not kind.get('standing') and not kind.get('crew')
    if o in ('accept','decline_barter','accept_freight','accept_relief','decline_freight','accept_workshop_freight','decline_workshop_freight'):
        return any(kind.get(k)==target for k in ('offer','cargo','freight'))
    if o in ('offer_freight','offer_workshop_freight'):
        f=turn['after'].get('transport',{}).get('offers',{}).get(kind.get('freight'),{})
        return bool(f and (f['origin']+'@'+f['destination'])==target and
                    ('timber' in f)==(o=='offer_workshop_freight'))
    if o in POSTS:
        f=next((x for x in turn['after']['offers'] if x['id']==kind.get('offer')),None)
        if not f:return False
        return f['to']==target.split('@',1)[0] and f['from']==s
    return False


def key(turn,event,channel):
    if channel=='field':
        name=event.get('field')
        plot=turn['after'].get('fields',{}).get(name,{})
        return (name,plot.get('cycles')) if name and 'cycles' in plot else None
    if channel=='federation_relief':return event.get('petition')
    if channel=='farm_crew':return event.get('crew')
    if channel=='mentorship':return event.get('mentorship')
    if channel=='service_works':return event.get('works')
    return (event.get('cargo') or event.get('offer')) if channel=='barter' else event.get('freight')


def stamp(turn,ev):
    return {'round':turn['turn'],'event_id':ev['id'],'kind':ev['kind'],'event_seat':ev.get('seat')}


def still_open(last,channel,k):
    if channel=='field':
        row=last.get('fields',{}).get(k[0],{})
        return row.get('cycles')==k[1] and row['status']!='harvested'
    if channel=='barter':
        return any(r['id']==k for r in last['offers']) or last.get('civic',{}).get('cargo',{}).get(k,{}).get('status')=='traveling'
    if channel=='mentorship':
        return any((x.get('active') or {}).get('id')==k for x in last.get('resident_mentorship',{}).values())
    if channel=='service_works':return k in last.get('service_works',{}).get('active',{})
    if channel=='farm_crew':return any(q['id']==k for q in last.get('farm_work_orders',{}).values())
    if channel=='federation_relief':
        return last.get('federation',{}).get('petitions',{}).get(k,{}).get('status')=='pending'
    box=last.get('transport',{})
    return k in box.get('offers',{}) or box.get('freight',{}).get(k,{}).get('status') in ('traveling','held')


def material_terminal(turn,event,channel):
    if channel=='farm_crew':
        after=turn['after']['fields'].get(event['field'],{})
        return {'closure_reason':event['reason'],'food_returned':event['food_returned'],
                'field_at_closure':after.get('status'),'field_progress_at_closure':after.get('progress'),
                'status':{'mature':'mature','mature_by_manual_work':'mature_by_manual_work',
                           'cancelled':'cancelled'}.get(event['reason'],'interrupted')}
    if channel=='mentorship' and event['kind']=='mentorship_completed':
        # A same-round departure can remove the original local ID after the lesson.
        resident=turn['after']['generations'][event['seat']]['residents'].get(event['learner'],{})
        retained=(resident.get('occupation')==event['occupation'] and
                  resident.get('occupation_provenance',{}).get('id')==event['mentorship'])
        return {'qualification':event['occupation'],'recipient':event['learner'],
                'retention_after_resolution':'confirmed_at_origin' if retained else 'not_confirmed_at_origin'}
    if channel=='federation_relief' and event['kind']=='federation_relief_paid':
        q=turn['after']['federation']['petitions'][event['petition']]
        destination='public_reserve' if 'public_food' in event['deltas'] else 'private_store'
        amount=event['deltas'].get('public_food',event['deltas'].get('food'))
        if amount!=-event['deltas']['federation_pool'] or q['status']!='granted':
            raise ValueError('Grant did not match the closed relief request')
        r={'grant_food':amount,'recipient':q['requester'],'account':destination,
           'recorded_independent_approvals':q['approvals']}
        if destination=='public_reserve':
            # The public bins are pooled: a same-round meal receipt gives context
            # but does not track sponsor-specific food through consumption.
            served=[e for e in turn['events'] if e['kind'] in ('reserve_served','household_reserve_release')
                    and e.get('seat')==q['requester']]
            r.update(same_round_all_reserve_meals=sum(e.get('food_access',e.get('public_food',0)) for e in served),
                     reserve_meal_attribution='pooled_stock_not_attributed_to_this_grant')
        return r
    if channel=='freight' and event['kind']=='workshop_freight_cancelled':
        d=event['deltas']
        if d['timber']!=-d['freight_timber'] or d['tokens']!=-d['freight_tokens']:
            raise ValueError('Workshop refund does not conserve assets')
        return {'commodity':'timber','seller_timber_refund':d['timber'],'buyer_token_refund':d['tokens'],
                'seller':event['seat'],'buyer':event['payment_seat'],'recorded_requesters':event['requesters']}
    if channel=='freight' and event['kind']=='freight_delivered' and 'timber' in event:
        receipt=[e for e in turn['events'] if e['kind']=='workshop_freight_admitted' and e.get('freight')==event['freight']]
        paid=[e for e in turn['events'] if e['kind']=='workshop_freight_paid' and e.get('freight')==event['freight']]
        if len(receipt)!=1 or len(paid)!=1:
            raise ValueError('Physical workshop freight lacks one admission and one payment')
        admitted,payment=receipt[0],paid[0]
        return {'commodity':'timber','gross_timber':event['timber'],'net_workshop_timber':admitted['timber'],
                'customs_paid':admitted['customs_paid'],'seller_payment_tokens':payment['tokens'],
                'admission_receipt_id':admitted['id'],'seller_payment_receipt_id':payment['id']}
    if channel=='service_works':
        if event['kind']=='service_works_closed':
            return {'refund':event['refund'],'reason':event['reason'],'recipient':event['seat']}
        receipts=[e for e in turn['events'] if e['kind']=='service_works_shelter_added' and e.get('works')==event['works']]
        if len(receipts)!=1 or receipts[0]['deltas']['shelter']!=event['shelter']:
            raise ValueError('Recorded service works lacks a unique household shelter receipt')
        receipt=receipts[0]
        return {'shelter_places_added':event['shelter'],'recipient':receipt['seat'],
                'recipient_receipt_id':receipt['id']}
    return {}

def unique_chain_ledger(rows):
    # Decision groups answer opportunity questions. Project-level counts must
    # not count a seller post, a buyer acceptance and a cargo receipt as three shipments.
    chains=defaultdict(list)
    for row in rows:
        k=row.get('chain_id')
        if k is not None and row.get('start'):
            chains[row['channel'], k].append(row)
    ledger=[]
    for (name,k),evidence in sorted(chains.items(),key=lambda item:repr(item[0])):
        outcomes={q['terminal']['event_id']:q['terminal'] for q in evidence
                  if 'event_id' in (q.get('terminal') or {})}
        censored=all(q['terminal']['status']=='right_censored' for q in evidence)
        terminal=next(iter(outcomes.values())) if len(outcomes)==1 else None
        status=terminal['status'] if terminal else 'right_censored' if censored else 'unknown'
        ledger.append({'channel':name,'chain_id':k,'status':status,'terminal':terminal,
                       'recorded_choices_with_effect':[{'seat':q['seat'],'round':q['round'],'order':q['order'],
                            'identity_control':q['identity']['control'],'start_event_id':q['start']['event_id']}
                            for q in evidence]})
    return ledger

def audit(replay):
    engine.verify(replay)
    terminal=defaultdict(list);rows=[];event_decisions=defaultdict(list)
    for t in replay['turns']:
        for e in t['events']:
            for channel,kinds in TERMINALS.items():
                if e['kind'] in kinds:
                    k=key(t,e,channel)
                    if k is not None:terminal[(channel,k)].append((t,e))
        for s,d in sorted(t['decisions'].items()):
            obs=t['observations'][s]; action=d['action']
            for order in sorted(ORDERS):
                evidence=option_evidence(obs,order)
                selected=action['order']==order
                if order=='accept' and selected:
                    barter=any(q['id']==action['target'] and q['kind'] in ('offer_food','offer_timber') for q in obs.get('offers',[]))
                    # Never classify a treaty as barter or infer unlisted offer species.
                    selected=barter
                if not evidence and not selected:continue
                who=identity(replay,s,d)
                row={'round':t['turn'],'seat':s,'order':order,'identity':who,'opportunity':evidence,
                     'selected':selected,'selection':'not_selected','start':None,'terminal':None}
                rows.append(row)
                if not selected:continue
                try:
                    canonical=interpret(engine.validate(action,obs),obs)
                    valid=canonical['target']==action['target']
                except ValueError:
                    valid=False
                row['selection']='validated_target' if valid else 'target_unverified'
                row['effort_met']=bool(evidence and action['effort']>=evidence['minimum_effort'])
                if not valid:continue
                found=[e for e in t['events'] if correlated(t,s,action,e)]
                if len(found)==1:
                    e=found[0];channel=family(order);k=key(t,e,channel)
                    row['start']=stamp(t,e)
                    row['chain_id']=k;row['channel']=channel
                    event_decisions[e['id']].append(row)
                elif len(found)>1:
                    row['start_status']='unknown_ambiguous_events'
    last=replay['turns'][-1]['after'] if replay['turns'] else replay['initial']
    groups={}
    for row in rows:
        start=row['start']
        if row['selected']:
            if not start and row['selection']=='validated_target':
                row['start_status']=row.get('start_status','not_started')
            if start:
                row['start_status']='recorded'
                channel=row['channel'];k=row['chain_id']
                found=[(t,e) for t,e in terminal.get((channel,k),[]) if t['turn']>=row['round']]
                if len(found)==1:
                    t,e=found[0]; matched=event_decisions[e['id']]
                    row['terminal']={**stamp(t,e),'status':TERMINALS[channel][e['kind']],
                        'control_by_exact_event':matched[0]['identity']['control'] if len(matched)==1 else None,
                        'link':'same_recorded_chain_not_solo_causation',
                        **material_terminal(t,e,channel)}
                    # Maturation pays no food. Link a separately resolved harvest only
                    # if it used the same field and crop cycle, and never infer who chose it.
                    if channel=='farm_crew' and row['terminal']['status'] in ('mature','mature_by_manual_work'):
                        crop=key(t,e,'field')
                        later=[(ht,he) for ht,he in terminal.get(('field',crop),[]) if ht['turn']>t['turn']]
                        if len(later)==1:
                            ht,he=later[0]; choosing=event_decisions[he['id']]
                            row['subsequent_harvest']={**stamp(ht,he),'food':he['food'],
                                'control_by_exact_event':choosing[0]['identity']['control'] if len(choosing)==1 else None,
                                'link':'same_field_cycle_later_explicit_result'}
                else:
                    row['terminal']={'status':'right_censored' if k is not None and not found and still_open(last,channel,k)
                                     else 'unknown','link':'no_unique_terminal_event'}
        ident=row['identity']
        name=(ident['control'],ident.get('weights_sha256') or ident.get('declared_model')
              or ident.get('declared_label'),row['order'])
        g=groups.setdefault(name,Counter())
        if row['opportunity']:
            g['listed_windows']+=1;g['listed_targets']+=len(row['opportunity']['listed'])
            if row['opportunity']['worker_feasible_targets']:g['worker_feasible_windows']+=1
        if row['selected']:
            g['selected']+=1;g[row['selection']]+=1
        if start:g['started']+=1
        if row['terminal']:g['terminal_'+row['terminal']['status']]+=1
    summary=[{'control':k[0],'identity_key':k[1],'order':k[2],**dict(v)}
             for k,v in sorted(groups.items(),key=lambda v:repr(v[0]))]
    return {'replay_sha256':replay['replay_sha256'],'rounds':len(replay['turns']),'mode':replay['mode'],
            'verification':'engine_verify_exact',
            'scope':'Private artifact. Opportunity is conditional; chain links are not causal claims or performance rankings.',
            'limitations':['Worker feasibility is not same-round affordability, a route guarantee, or willingness to trade.',
                           'Elapsed waiting through final committed round is censored; missing or ambiguous links are unknown.',
                           'Automatic terminal events have no exact choosing controller unless independently matched to a decision.',
                           'Recorded local weight hashes are replay claims associated with exact replies, not external attestation.'],
            'groups':summary,'unique_chains':unique_chain_ledger(rows),'observations':rows}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('replay',type=Path);p.add_argument('out',type=Path)
    a=p.parse_args()
    if not studio_host_allowed():raise RuntimeError('Mac Studio only')
    if a.out.exists():raise FileExistsError('Audit output must be a new artifact')
    r=audit(json.loads(a.replay.read_text()))
    a.out.parent.mkdir(parents=True,exist_ok=True)
    import os
    with os.fdopen(os.open(a.out,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600),'w') as f:
        json.dump(r,f,indent=2,sort_keys=True);f.write('\n')
    print(r['replay_sha256'],r['rounds'],len(r['groups']))


if __name__=='__main__':
    main()
