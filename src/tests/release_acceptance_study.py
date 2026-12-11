"""Detached opportunity, choice, and outcome denominators; no rankings."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path

SEATS='abcd'
ROTATIONS=('abcd','badc','cdba','dcab')
NO_TARGETS={'none','irrigation','granary'}
DEFER_EVENTS={'order_deferred','field_deferred','group_deferred','offer_rejected','cargo_refused','politics_deferred'}
OUTCOME_FAMILIES={
 'trade':{'trade_cleared','offer_posted','cargo_dispatched','cargo_delivered','freight_dispatched','freight_delivered','market_filled'},
 'conflict':{'board_rivalry_declared','contested','contest_defended','territory_destroyed','charter_eliminated','charter_surrendered'},
 'duty_fulfilled':{'covenant_kept','terms_duty_fulfilled','accord_duty_fulfilled'},
 'duty_breached':{'covenant_broken','terms_duty_breached','accord_duty_breached'},
}


def immutable_hash(obj):
    return hashlib.sha256(json.dumps(obj,sort_keys=True,separators=(',',':'),ensure_ascii=True).encode()).hexdigest()


def check(condition,message):
    if not condition:
        raise ValueError(message)


def selection_model(assign, pins, seat):
    item=assign.get(seat,{})
    pin=pins.get(seat,{})
    mode=item.get('mode','unknown')
    exact=pin.get('id') or item.get('exact_model') or item.get('model') or 'unknown'
    provider=item.get('provider','unknown')
    weight=pin.get('weights_sha256') or item.get('weights_sha256')
    exact_host=item.get('resolved_model_id',exact) if mode=='hosted' else exact
    return {'mode':mode,'id':exact_host,'provider':provider,
            'weights_sha256':weight if isinstance(weight,str) else None}


def opened_offer_ids(obs):
    sets={
      'barter':obs.get('offers',[]),
      'freight':obs.get('transport',{}).get('offers',{}),
      'treaty':obs.get('politics',{}).get('terms',{}),
      'covenant':obs.get('diplomacy',{}).get('covenants',{}),
    }
    return {k:{a.get('id',a.get('offer')) for a in (rows.values() if isinstance(rows,dict) else rows)
               if isinstance(a,dict) and a.get('to')==obs.get('seat') and a.get('status','offered') in ('offered','pending') and (a.get('id') or a.get('offer'))}
            for k,rows in sets.items()}


def analyze(path):
    r=json.loads(path.read_bytes())
    check(immutable_hash({k:v for k,v in r.items() if k!='replay_sha256'})==r['replay_sha256'],'Replay canonical digest mismatch')
    runtime=r.get('runtime',{}); timed=runtime.get('timed',{})
    assign=timed.get('assignments',{})
    local_pins=(timed.get('runtime_pins',{}).get('local') or {})
    identity={s:selection_model(assign,local_pins.get('assignments',{}),s) for s in SEATS}
    rows={}
    for s in SEATS:
        rows[s]={'identity':identity[s],'decision_status':Counter(),'denominators':Counter(),
                 'exposed_choices':Counter(),'exposed_targets':Counter(),
                 'exposed_in_accepted_windows':Counter(),'selected_orders':Counter(),
                 'selected_target_in_menu':Counter(),'received_offer_seat_turns':Counter(),
                 'received_unique_offer_ids':{},'resolved_events_by_event_owner':Counter(),
                 'resolved_events_as_counterparty':Counter(),'accepted_order_deferred_same_turn':Counter(),
                 'accepted_labor_totals':Counter(),'observed_reply_seconds':[],
                 'survival':None,'final_stocks':None}
    ids={s:{} for s in SEATS}
    global_events=Counter(); unknown_event_seats=Counter()
    wins={w['turn']:w for w in timed.get('windows',[]) if w.get('status')=='committed'}
    for t in r['turns']:
        n=t['turn']
        for s in SEATS:
            o=t['observations'][s];d=t['decisions'][s];a=d['action']; row=rows[s]
            source=d['source']; clock=d.get('clock_status','not-timed')
            accepted=(source in ('model','manual-external') and (not timed or clock=='accepted'))
            row['denominators']['committed_seat_turns']+=1
            row['decision_status'][source+':'+clock]+=1
            if o.get('governor_inactive') or source=='inactive':
                row['denominators']['retired_seat_turns']+=1
                check(not d.get('attempts'),'Retired seat has inference attempts')
                continue
            row['denominators']['active_committed_seat_turns']+=1
            row['denominators']['accepted_model_or_manual']+=accepted
            row['denominators']['accepted_manual']+=accepted and source=='manual-external'
            row['denominators']['accepted_automatic_model']+=accepted and source=='model'
            row['denominators']['engine_fallback']+=source=='fallback'
            row['denominators']['scripted']+=source=='scripted'
            legal={k:v for k,v in o['targets'].items() if isinstance(v,list) and v}
            row['exposed_choices'].update(legal.keys());row['exposed_targets'].update({k:len(v) for k,v in legal.items()})
            for category,seen in opened_offer_ids(o).items():
                row['received_offer_seat_turns'][category]+=len(seen)
                ids[s].setdefault(category,set()).update(seen)
            if accepted:
                order=a['order']
                row['exposed_in_accepted_windows'].update(legal.keys())
                row['selected_orders'][order]+=1
                # Reserved targetless verbs are counted as chosen but not claimed to be enumerated targets.
                if order not in NO_TARGETS and a.get('target') in legal.get(order,[]):
                    row['selected_target_in_menu'][order]+=1
                row['accepted_labor_totals'].update({k:a[k] for k in ('farm','wood','effort')})
                if any(e.get('seat')==s and e.get('order')==order and e['kind'] in DEFER_EVENTS for e in t['events']):
                    row['accepted_order_deferred_same_turn'][order]+=1
                if n in wins:
                    status=wins[n]['seats'][s]
                    if 'received_active_ns' in status and not status.get('assisted'):
                        row['observed_reply_seconds'].append((status['received_active_ns']-wins[n]['opened_active_ns'])/1e9)
        for e in t['events']:
            k=e['kind'];global_events[k]+=1
            if e.get('seat') in rows: rows[e['seat']]['resolved_events_by_event_owner'][k]+=1
            else:unknown_event_seats[k]+=1
            if e.get('target_seat') in rows: rows[e['target_seat']]['resolved_events_as_counterparty'][k]+=1
    final=r['turns'][-1]['after'] if r['turns'] else r['initial']
    for s,row in rows.items():
        row['received_unique_offer_ids']={k:len(v) for k,v in ids[s].items()}
        row['final_stocks']={k:v for k,v in final['seats'][s].items() if k in ('food','timber','workers','population','shelter','unfed_total')}
        row['final_public_food']=final.get('civic',{}).get('reserves',{}).get(s,{}).get('food')
        row['survival']=final.get('politics',{}).get('charters',{}).get(s,{}).get('status','no-charter-rules')
        row['accepted_given_menu_rate']={k:row['selected_target_in_menu'][k]/v for k,v in sorted(row['exposed_in_accepted_windows'].items()) if v}
    per_family={family:{k:global_events[k] for k in sorted(allowed)} for family,allowed in OUTCOME_FAMILIES.items()}
    sealed_obligations={k:len(v) for k,v in timed.get('unfinished',{}).items() if isinstance(v,(list,dict))}
    common={'live_mode':r['mode'],'schedule':timed.get('schedule'),'scenario_sha256':r['scenario_sha256'],
            'initial_sha256':immutable_hash(r['initial']),'runtime_source_pins':timed.get('runtime_pins',{}).get('sources'),
            'seat_seed_bases':{s:assign.get(s,{}).get('seed_base') for s in SEATS},
            'seat_budgets':{s:{k:assign.get(s,{}).get(k) for k in ('timeout_seconds','max_output_tokens','temperature')} for s in SEATS},
            'charted_neighbor_seats':sorted(sorted(q['parties']) for q in r['scenario'].get('economic_play',{}).get('public_land_charts',[])),
            'local_common_inference':{k:local_pins.get(k) for k in ('temperature','context_tokens','max_tokens','attempt_limit','backend','llama_version')}}
    return {'file':path.name,'replay_sha256':r['replay_sha256'],'final_state_sha256':immutable_hash(final),
            'common':common,'sealed_status':timed.get('status'),'clock_evidence':timed.get('evidence'),
            'active_elapsed_ns':timed.get('active_elapsed_ns'),'scheduled_windows':timed.get('scheduled_windows'),
            'missed_windows':timed.get('missed_windows'),'committed_rounds':len(r['turns']),'seats':rows,
            'all_resolved_events':global_events,'unattributed_events_not_credited_to_models':unknown_event_seats,
            'event_families_descriptive':per_family,'sealed_open_obligations_by_namespace':sealed_obligations}


def study_check(runs):
    check(len(runs)==4,'Four rotated matches required')
    base=runs[0]['common']
    check(all(r['common']==base for r in runs),'Scenario/initial state/schedule/runtime/seed or common inference mismatch')
    check(base['live_mode']=='timed-models' and base['schedule']['policy']=='automatic' and base['schedule']['preset_minutes']==60,'Study requires automatic 60-minute preset')
    check(len({r['replay_sha256'] for r in runs})==4,'Repeated replay')
    check(all(r['sealed_status']=='ended' and r['clock_evidence']=='studio-real-clock' and r['active_elapsed_ns']==3600000000000 for r in runs),'A run lacks full active Studio timing')
    ids=lambda r:[r['seats'][s]['identity'] for s in SEATS]
    first=ids(runs[0]);distinct=[('local-weights',i['weights_sha256']) if i['mode']=='local' else (i['provider'],i['id']) for i in first]
    check(len(set(distinct))==4,'Four distinct player identities, not merely four seats')
    check(all(i['mode'] not in ('manual','fixture','unknown') and
              (i['mode']!='local' or i['weights_sha256']) for i in first),'Missing pinned identity')
    check(all(r['seats'][s]['denominators']['accepted_automatic_model']>0 for r in runs for s in SEATS),'No automatic choices accepted for at least one assigned model in a run')
    for run,rot in zip(runs,ROTATIONS):
        check(ids(run)==[first[SEATS.index(s)] for s in rot],f'Exact identity rotation {rot.upper()} not observed')
    occurrences=Counter((s,immutable_hash(row['seats'][s]['identity'])) for row in runs for s in SEATS)
    check(len(occurrences)==16 and set(occurrences.values())=={1},'Each model must occupy each seat exactly once')
    # A repeated charter edge can balance seats without balancing counterpart exposure.
    first_labels={immutable_hash(x):s.upper() for s,x in zip(SEATS,first)}
    pairs=Counter()
    for row in runs:
        for s,p in base.get('charted_neighbor_seats',[]):
            pair=''.join(sorted(first_labels[immutable_hash(row['seats'][k]['identity'])] for k in (s,p)))
            pairs[pair]+=1
    pair_counts={s+p:pairs[s+p] for i,s in enumerate('ABCD') for p in 'ABCD'[i+1:]}
    return {'rotation_design':[r.upper() for r in ROTATIONS], 'each_identity_once_per_seat':True,
            'founding_public_chart_model_pair_counts':pair_counts,
            'charter_pair_exposure_balanced':bool(sum(pair_counts.values())) and len(set(pair_counts.values()))==1,
            'scope':'Verified structural design only; run independent clock/replay/source/provider trace audits; no causal or superiority claims.'}


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('replay',nargs='+',type=Path)
    p.add_argument('--four-model-60-minute-design',action='store_true')
    a=p.parse_args(); runs=[analyze(f) for f in a.replay]
    design=study_check(runs) if a.four_model_60_minute_design else {'scope':'Descriptive only; clocks/scenarios/assignments may differ.'}
    print(json.dumps({'schema':'founding-lines/independent-study/1','design':design,
       'denominator_notes':{'active_committed':'Opportunity observed by active seat in committed round; excludes skipped windows. No counts fabricated for missed inference.',
                            'accepted_given_menu':'Recorded canonical target choices / accepted decisions where target category was exposed. An exposed target is neither forged certainty nor guaranteed completion.',
                            'resolved_events':'Engine events attributed by event owner/counterparty. Multiple can occur per order, and standing actions or independent events can occur without a newly selected order.',
                            'neutral':'A full model match is not an authored ability test; models are not ranked.'},'runs':runs},indent=2,sort_keys=True))
