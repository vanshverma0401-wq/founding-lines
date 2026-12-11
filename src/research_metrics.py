"""Opportunity-denominated research summaries; not a model ranking tool."""
import argparse
from collections import Counter
import csv
import json
from pathlib import Path

GROUPS={
 'field':{'planted':('field_planted',),'tended':('field_tended',),'harvested':('field_harvested',)},
 'trade':{'offers':('offer_posted','contract_posted','trade_offered'),'delivered':('cargo_delivered','freight_delivered','trade_cleared'),'failed':('cargo_failed','freight_cancelled'),'expired':('offer_expired','contract_expired')},
 'diplomacy':{'fulfilled':('covenant_fulfilled','terms_duty_fulfilled'),'breached':('covenant_breached','terms_duty_breached'),'withdrawn':('covenant_withdrawn','agreement_withdrawn')},
 'conflict':{'resolved':('contested','contest_defended','fictional_contest','settlement_captured','seat_eliminated','crown_control_transferred')},
}

def first(old,now):return now if old is None else old

# These are attributions from verified replay evidence, not inferred motives.
def accepted_choice(mode,decision):
    source=decision.get('source')
    if source not in ('model','manual-external'):return None
    if mode=='timed-models' and decision.get('clock_status')!='accepted':return None
    return 'manual' if source=='manual-external' else 'automatic'


def summarize(replay):
    seats={}
    for s,identity in replay['seats'].items():
        row={'seat':s,'model_label':identity.get('policy'),'windows_with_decision':0,'first_contact_turn':None,
             'first_conflict_involved_turn':None,'first_offer_turn':None,'received_offer_turns':0,'received_offer_slots':0,
             'available_windows':Counter(),'legal_target_slots':Counter(),'chosen':Counter(),'decision_sources':Counter(),
             'clock_statuses':Counter(),'actions':Counter(),'finished_population':None,'finished_food':None,
             'first_geographic_contact_turn':None,'first_declared_rivalry_turn':None,'retired_turn':None,
             'dated_duties':Counter(), 'accepted_windows':Counter(), 'accepted_chosen':Counter(),
             'accepted_automatic_chosen':Counter(), 'accepted_manual_chosen':Counter(),
             'accepted_available_windows':Counter(), 'accepted_automatic_available_windows':Counter(),
             'accepted_manual_available_windows':Counter(), 'accepted_selected_in_menu':Counter(),
             'accepted_automatic_selected_in_menu':Counter(), 'accepted_manual_selected_in_menu':Counter(),
             'fallback_chosen':Counter(), 'scripted_chosen':Counter(), 'inactive_chosen':Counter(),
             'accepted_labor_total':Counter(),

             'finished_reserves':None,'finished_workers':None,'reserved_labor_total':Counter()}
        for turn in replay['turns']:
            t=turn['turn']; obs=turn.get('observations',{}).get(s); d=turn.get('decisions',{}).get(s)
            successors=turn.get('after',{});persons=successors.get('seats',{}).get(s,{})
            row.update(finished_population=persons.get('population'),finished_food=persons.get('food'),
                       finished_workers=persons.get('workers'),
                       finished_reserves=successors.get('civic',{}).get('reserves',{}).get(s,{}).get('food'))
            geography=successors.get('diplomacy',{}).get('contacts',{}).get(s,{})
            for contact in geography.values():
                stamp=contact.get('first_seen')
                if type(stamp) is int:
                    row['first_geographic_contact_turn']=min(row['first_geographic_contact_turn'] or stamp,stamp)
            accepted=None
            if d:
                row['windows_with_decision']+=1
                accepted=accepted_choice(replay['mode'],d)
                if accepted:row['accepted_windows'][accepted]+=1
                row['decision_sources'][d.get('source','unrecorded')]+=1
                if d.get('clock_status'):row['clock_statuses'][d['clock_status']]+=1
                a=d.get('action',{})
                if a.get('order'):
                    order=a['order'];row['chosen'][order]+=1
                    origin=d.get('source')
                    if accepted:
                        row['accepted_chosen'][order]+=1
                        row[f'accepted_{accepted}_chosen'][order]+=1
                        vals=(obs or {}).get('targets',{}).get(order,[])
                        if isinstance(vals,list) and a.get('target') in vals:
                            row['accepted_selected_in_menu'][order]+=1
                            row[f'accepted_{accepted}_selected_in_menu'][order]+=1
                    elif origin in ('fallback','scripted','inactive'):
                        row[f'{origin}_chosen'][order]+=1
                for k in ('farm','wood','effort'):
                    if type(a.get(k)) is int:
                        row['reserved_labor_total'][k]+=a[k]
                        if accepted:row['accepted_labor_total'][k]+=a[k]
            if obs:
                if obs.get('contacts'):row['first_contact_turn']=first(row['first_contact_turn'],t)
                for key,val in obs.get('targets',{}).items():
                    if isinstance(val,list) and val:
                        row['available_windows'][key]+=1
                        row['legal_target_slots'][key]+=len(val)
                        if accepted:
                            row['accepted_available_windows'][key]+=1
                            row[f'accepted_{accepted}_available_windows'][key]+=1
                trade_options=obs.get('offers',[])
                if isinstance(trade_options,list) and trade_options:
                    row['received_offer_turns']+=1
                    row['received_offer_slots']+=len(trade_options)
            for e in turn.get('events',[]):
                k=e['kind']
                if s in (e.get('seat'),e.get('peer'),e.get('target_seat')):
                    if k in ('first_contact','contact_discovered','contact_made'):
                        row['first_contact_turn']=first(row['first_contact_turn'],t)
                    if k in GROUPS['conflict']['resolved']:
                        row['first_conflict_involved_turn']=first(row['first_conflict_involved_turn'],t)
                if k=='terms_accepted' and e.get('debtor')==s:
                    row['dated_duties']['scheduled_at_signature']+=len(e.get('due',[]))
                if ((k=='charter_surrendered' and e.get('seat')==s and e.get('retired') is True) or
                    (k=='crown_control_transferred' and e.get('target_seat')==s)):
                    row['retired_turn']=first(row['retired_turn'],t)
                if e.get('seat')!=s:continue
                if k=='board_rivalry_declared':row['first_declared_rivalry_turn']=first(row['first_declared_rivalry_turn'],t)
                if k=='terms_duty_fulfilled':row['dated_duties']['fulfilled']+=1
                if k=='terms_duty_breached':row['dated_duties']['breached']+=1
                for group,actions in GROUPS.items():
                    for action,kinds in actions.items():
                        if k in kinds:row['actions'][f'{group}.{action}']+=1
                if k in GROUPS['trade']['offers']:row['first_offer_turn']=first(row['first_offer_turn'],t)
        t_end=replay['turns'][-1]['turn'] if replay['turns'] else 0
        final_world=(replay['turns'][-1]['after'] if t_end else replay.get('initial',{}))
        terms=final_world.get('politics',{}).get('terms',{}).values()
        row['dated_duties']['open_future_at_endpoint']=sum(
            sum(i>t_end for i in q.get('due',())) for q in terms
            if q.get('debtor')==s and q.get('kind')=='aid' and q.get('status')=='active')
        row['dated_duties']['resolved_due']=row['dated_duties']['fulfilled']+row['dated_duties']['breached']
        row['event_observation_end_turn']=t_end
        row['contact_to_involved_conflict_or_endpoint_turns']=None if row['first_contact_turn'] is None else (
            (row['first_conflict_involved_turn'] if row['first_conflict_involved_turn'] is not None else t_end)-row['first_contact_turn'])
        row['no_recorded_conflict']=row['first_conflict_involved_turn'] is None
        seats[s]=row
    return {'replay_sha256':replay.get('replay_sha256'),'scenario_sha256':replay.get('scenario_sha256'),
            'mode':replay.get('mode'),'committed_turns':len(replay['turns']),
            'definitions':{'available_windows':'decision-time targeted-menu entries with at least one target, by action key',
                           'legal_target_slots':'sum of targets across observations, repeats included, not unique offers',
                           'accepted_windows':'accepted automatic model and user-pasted manual totals separately; fallback, scripted and inactive orders are excluded',
                           'accepted_available_windows':'windows with the target menu among accepted decisions counted in that same source view',
                           'accepted_selected_in_menu':'accepted choices whose target was listed, the numerator for the target-menu ratio; all accepted orders also counted separately',
                           'chosen':'all committed orders including authored, fallback and inactive; neither model-only nor an affordance rate',
                           'manual':'operator-declared external labels, not proof of a provider request',
                           'received_offer_slots':'all visible barter offer entries (incoming and outgoing), counts repeated appearances; legal incoming targets remain separate',
                           'first_contact_turn':'first observed contact including founding charts; geographic discovery also reported separately',
                           'dated_duties':'aid terms scheduled at signature, actual resolved due outcomes, and active future deadlines. Cancelled trailing dates are not treated as breaches.',
                           'actions':'resolved-event counts attributed to the event seat; not decision counts',
                           'no_recorded_conflict':'seat had no attribution in configured resolved-conflict event vocabulary',
                           'labor':'cumulative committed allocations, not measured work or normalized worker-years'},
            'seats':seats}

def export_csv(report,path):
    rows=[]
    for run in report['runs']:
        for x in run['seats'].values():
            cols={k:v for k,v in x.items() if not isinstance(v,dict)}
            cols.update(replay_sha256=run['replay_sha256'],scenario_sha256=run['scenario_sha256'],mode=run['mode'])
            for k,v in x.items():
                if isinstance(v,dict):
                    for name,n in v.items():cols[f'{k}.{name}']=n
            rows.append(cols)
    fields=sorted({k for row in rows for k in row})
    with Path(path).open('x',newline='') as f:
        out=csv.DictWriter(f,fieldnames=fields);out.writeheader();out.writerows(rows)

def planned_neighbor_balance(replays):
    rotation=('ABCD','BADC','CDBA','DCAB')
    scope={'rotations':rotation,'each_model_once_per_seat':
           all(set(x)==set('ABCD') for x in zip(*rotation))}
    if not replays or len({r.get('scenario_sha256') for r in replays})!=1:
        return scope
    charts=replays[0].get('scenario',{}).get('economic_play',{}).get('public_land_charts',[])
    if not charts:return scope
    pairs=Counter()
    for layout in rotation:
        for entry in charts:
            x,y=entry['parties']
            pairs[''.join(sorted(layout['abcd'.index(s)] for s in (x,y)))]+=1
    scope['founding_chart_pair_counts']={a+b:pairs[a+b] for i,a in enumerate('ABCD') for b in 'ABCD'[i+1:]}
    scope['founding_chart_neighbors_balanced']=len(set(scope['founding_chart_pair_counts'].values()))==1
    return scope


def compare(replays):
    runs=[summarize(d) for d in replays]
    return {'schema':'founding-lines/research-metrics/1',
            'matched_scenario':bool(runs) and all(x.get('scenario_sha256') for x in runs) and len({x['scenario_sha256'] for x in runs})==1,
            'matched_committed_turns':len({x['committed_turns'] for x in runs})==1,'source_breakdown':1,'runs':runs,
            'planned_rotation_design':planned_neighbor_balance(replays),
            'caution':'Descriptive only. Matching scenario hashes do not establish equal clock, information or inference settings.'}

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('replays',type=Path,nargs='+');p.add_argument('--output',type=Path);p.add_argument('--csv',type=Path)
    a=p.parse_args()
    import experiment
    out=compare([experiment.verify_replay(x) for x in a.replays])
    if a.csv:export_csv(out,a.csv)
    body=json.dumps(out,indent=2,sort_keys=True)+'\n'
    if a.output:
        with a.output.open('x') as f:f.write(body)
    else:print(body,end='')
