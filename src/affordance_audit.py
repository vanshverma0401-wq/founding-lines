"""Local replay evidence: listed, opening-stock-funded, conditionally executable, actual."""
import argparse
from collections import Counter
from copy import deepcopy
import inspect
import json
from pathlib import Path
import socket
import sys

import affordances
import engine

FLOW={'offer_posted','offer_expired','cargo_dispatched','cargo_delivered','cargo_failed',
      'freight_offered','freight_offer_expired','freight_dispatched','freight_delivered',
      'freight_held','field_planted','field_tended','field_harvested','freight_disruption','barter_declined','freight_declined'}
FIELD_OUTCOMES={'tend':'field_tended','harvest':'field_harvested'}


def fulfilled(events,seat,kind,target):
    if kind=='accept':
        success=('cargo_dispatched','trade_cleared')
        key='cargo'
    else:
        success=('freight_dispatched',)
        key='freight'
    for e in events:
        if e['kind'] in success and (e.get('initiator') or e.get('seat'))==seat and (e.get(key) or e.get('offer'))==target:
            return True,e['kind']
        if e['kind'] in ('order_deferred','transport_deferred') and e.get('seat')==seat and e.get('order')==kind:
            return False,e.get('reason_code',e['reason'])
    return False,'no_matching_resolution_event'


def field_action(chosen,kind,target,required,adjust=False):
    """No invented workers: fund minimum effort from wood first, then farm."""
    out=dict(chosen,order=kind,target=target)
    if not adjust:return out
    gap=max(0,required-chosen['effort'])
    if gap>chosen['farm']+chosen['wood']:return None
    wood=min(chosen['wood'],gap)
    out.update(wood=chosen['wood']-wood,farm=chosen['farm']-(gap-wood),effort=chosen['effort']+gap)
    return out


def field_outcome(events,s,kind,target):
    for e in events:
        if e['seat']!=s:continue
        if e['kind']==FIELD_OUTCOMES[kind] and e.get('field')==target:
            return e['kind'],e.get('food')
        if e['kind']=='field_deferred' and e.get('order')==kind and e.get('choice_id',target)==target:
            return e.get('reason_code') or e.get('reason'),None
    return 'no_matching_resolution_event',None


def observe_fields(c,t,s,o,choices,result,examples):
    if o.get('governor_inactive'):return
    for kind in FIELD_OUTCOMES:
        menu=o['targets'].get(kind,[])
        if not menu:continue
        group=result[kind]
        group['listed_seat_rounds']+=1
        group['orders_selected_on_listed_rounds'][choices[s]['order']]+=1
        group['listed_field_rounds']+=len(menu)
        group['unique_fields'].update((s,fid) for fid in menu)
        req=o['rules']['cost_effort_timber'][kind][0]
        if o['own']['workers']<req:
            group['not_enough_total_labour_seat_rounds']+=1
            group['not_enough_total_labour_examples'].append(
                {'round':t['turn'],'seat':s,'workers':o['own']['workers'],'minimum_effort':req,'fields':len(menu)})
        if choices[s]['effort']>=req:group['recorded_labour_covers_seat_rounds']+=1
        for fid in menu:
            if (choices[s]['order'],choices[s]['target'])==(kind,fid):
                outcome,y=field_outcome(t['events'],s,kind,fid)
                group['actual_selected_outcomes'][outcome]+=1
            a=field_action(choices[s],kind,fid,req)
            siblings={**choices,s:a}
            _,events=engine.resolve(c,t['before'],siblings,t['turn']-1)
            outcome,y=field_outcome(events,s,kind,fid)
            group['fixed_labour_outcomes'][outcome]+=1
            adjusted=field_action(choices[s],kind,fid,req,adjust=True)
            if adjusted is None:
                group['minimal_reallocation_outcomes']['not_enough_total_labour']+=1
                continue
            if adjusted==a:altered,z=outcome,y
            else:
                _,events=engine.resolve(c,t['before'],{**choices,s:adjusted},t['turn']-1)
                altered,z=field_outcome(events,s,kind,fid)
            group['minimal_reallocation_outcomes'][altered]+=1
            if y is not None:group['fixed_harvest_food'][y]+=1
            if z is not None:group['reallocated_harvest_food'][z]+=1
            if kind=='harvest' and altered=='field_harvested' and len(examples)<8:
                examples.append({'round':t['turn'],'seat':s,'field':fid,'chosen_order':choices[s]['order'],
                    'fixed_outcome':outcome,'fixed_food':y,'minimal_reallocation_food':z,
                    'effort_added':adjusted['effort']-a['effort'],'wood_labor_used':a['wood']-adjusted['wood'],
                    'farm_labor_used':a['farm']-adjusted['farm']})


def new_field_counts():
    return {kind:{'listed_seat_rounds':0,'listed_field_rounds':0,'recorded_labour_covers_seat_rounds':0,
                 'not_enough_total_labour_seat_rounds':0,'not_enough_total_labour_examples':[],
                 'unique_fields':set(),'orders_selected_on_listed_rounds':Counter(),'actual_selected_outcomes':Counter(),
                 'fixed_labour_outcomes':Counter(),'minimal_reallocation_outcomes':Counter(),
                 'fixed_harvest_food':Counter(),'reallocated_harvest_food':Counter()} for kind in FIELD_OUTCOMES}


def charge_line():
    rows,start=inspect.getsourcelines(engine.resolve)
    return next((start+i for i,line in enumerate(rows)
                 if "if out['seats'][seller]['food']<f or out['seats'][buyer]['timber']<t:" in line),None)


def conditional_trade(c,t,actors,kind,checkpoint,subject):
    if kind!='accept' or checkpoint is None:
        return engine.resolve(c,t['before'],actors,t['turn']-1)[1],None
    binding=[]
    def trace(frame,event,arg):
        if event=='call':return trace if frame.f_code is engine.resolve.__code__ else None
        if event=='line' and frame.f_lineno==checkpoint and frame.f_locals.get('s')==subject:
            q=frame.f_locals;stock=q['out']['seats']
            if stock[q['seller']]['food']<q['f']:binding.append('seller_food')
            if stock[q['buyer']]['timber']<q['t']:binding.append('buyer_timber')
        return trace
    old=sys.gettrace()
    try:
        sys.settrace(trace)
        _,ev=engine.resolve(c,t['before'],actors,t['turn']-1)
    finally:sys.settrace(old)
    return ev,binding


def audit(r):
    if not engine.verify(r):raise ValueError('Frozen replay did not verify')
    c=engine.prepare(r['scenario']);flows=Counter();hints=Counter();actual=Counter();sandbox=Counter();fields=Counter()
    visible={'barter':set(),'freight':set()}
    seen_choices={'barter':set(),'freight':set()}
    exemplars=[];field_examples=[];field_counts=new_field_counts();sources=Counter();errors=Counter()
    rejected_orders=Counter();lengths=Counter();stock_gate=Counter();checkpoint=charge_line()
    for t in r['turns']:
        choices={s:d['action'] for s,d in t['decisions'].items()}
        flows.update(x['kind'] for x in t['events'] if x['kind'] in FLOW)
        for s,o0 in sorted(t['observations'].items()):
            d=t['decisions'][s]
            sources[d['source']]+=1
            for a in d.get('attempts',[]):
                if 'error' not in a:continue
                errors[a.get('error_kind','unspecified')]+=1
                try:raw=json.loads(a.get('output'))
                except (TypeError,ValueError):raw={}
                if not isinstance(raw,dict):raw={}
                rejected_orders[raw.get('order') if isinstance(raw.get('order'),str) else '(unparsed)']+=1
                if a['error']=='Invalid priority field' and isinstance(raw.get('priority'),str):
                    lengths[len(raw['priority'].strip())]+=1
            o=deepcopy(o0)
            facts=(o if 'affordances' in o else affordances.observe(c,t['before'],o))['affordances']
            fields.update((q['manual_order_now'] or 'not_listed') for q in facts['own_fields'].values())
            observe_fields(c,t,s,o,choices,field_counts,field_examples)
            for kind,channel,key in [('accept','barter','barter_offers'),('accept_freight','freight','freight_offers')]:
                menu=[(k,v) for k,v in facts[key].items() if v['listed_accept']]
                if not menu:continue
                hints[f'{channel}_listed_seat_rounds']+=1
                if any(v['own_opening_stock_covers'] for k,v in menu):hints[f'{channel}_opening_stock_covers_any_seat_rounds']+=1
                for k,v in menu:
                    visible[channel].add(k)
                    hints[f'{channel}_listed_offer_rounds']+=1
                    hints[f'{channel}_own_opening_stock_{"covers" if v["own_opening_stock_covers"] else "short"}_offer_rounds']+=1
                    hints[f'{channel}_route_{v["route_evidence"]}_offer_rounds']+=1
                    if choices[s]['order']==kind and choices[s]['target']==k:
                        seen_choices[channel].add(k)
                        ok,reason=fulfilled(t['events'],s,kind,k)
                        actual[f'{channel}_{reason}']+=1
                    hypothetical={**choices,s:{**choices[s],'order':kind,'target':k}}
                    events,binding=conditional_trade(c,t,hypothetical,kind,checkpoint,s)
                    ok,reason=fulfilled(events,s,kind,k)
                    if kind=='accept' and reason in ('private_stock_shortfall','one party cannot afford the barter'):
                        stock_gate['+'.join(binding) if binding else 'not_classified']+=1
                    sandbox[f'{channel}_{reason}']+=1
                    if ok and len(exemplars)<6:
                        exemplars.append({'seat':s,'round':t['turn'],'choice':kind,'offer':k,'conditional_outcome':reason})
    for group in field_counts.values():
        group['unique_fields']=len(group['unique_fields'])
    final=r['turns'][-1]['after'] if r['turns'] else r['initial']
    outstanding=Counter()
    outstanding.update('open_barter' for x in final.get('offers',[]) if x['kind'] in ('offer_food','offer_timber'))
    outstanding.update('open_freight' for _ in final.get('transport',{}).get('offers',{}))
    outstanding.update('land_cargo_'+x['status'] for x in final.get('civic',{}).get('cargo',{}).values())
    outstanding.update('freight_'+x['status'] for x in final.get('transport',{}).get('freight',{}).values())
    return {'host':socket.gethostname(),'replay_sha256':r['replay_sha256'],'rounds':len(r['turns']),
            'actual_flows':dict(sorted(flows.items())),'listed_and_opening_stock_only':dict(sorted(hints.items())),
            'unique_listed_offers':{k:len(v) for k,v in visible.items()},
            'unique_actually_selected_offers':{k:len(v) for k,v in seen_choices.items()},'actual_accept_outcomes':dict(actual),
            'field_options':dict(fields),'conditional_resolution':dict(sorted(sandbox.items())),
            'field_executability':field_counts,'field_examples':field_examples,
            'pending_and_settled_at_seal':dict(outstanding),
            'decision_sources':dict(sources),'inference_attempt_errors':dict(errors),
            'rejected_native_order_labels':dict(rejected_orders),'rejected_priority_lengths':dict(lengths),
            'conditional_barter_stock_gate':dict(stock_gate),
            'field_interpretation':'Fixed labour replaces only the order/target; minimum reallocation adds effort only when short, spending existing wood labour first and then farm labour. Each substitution runs independently on the same frozen round and cannot be added across fields or rounds. Crop credits are before meals/storage losses; they are not net food benefits or inferred preferences.',

            'conditional_examples':exemplars,
            'interpretation':'Each conditional uses frozen state, holds other choices and all labor fixed, and replaces this seat’s special order only. This estimates executability under that condition, not preference or a delivered shipment. Affordability shown to a model uses own opening stock only; opponent private balances are never disclosed.'}


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('replay',type=Path);p.add_argument('--output',type=Path)
    a=p.parse_args();r=audit(json.loads(a.replay.read_text()))
    data=json.dumps(r,indent=2,sort_keys=True)+'\n'
    if a.output:a.output.parent.mkdir(parents=True,exist_ok=True);a.output.write_text(data)
    else:print(data,end='')
