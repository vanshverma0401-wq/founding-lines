"""Independently separate visible options, selected actions, and resolved outcomes."""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path

ACTIONS={'expand','accept','accept_freight','harvest','tend'}
OUTCOMES={'expanded','trade_cleared','cargo_dispatched','cargo_delivered','freight_delivered','field_harvested','field_tended','order_deferred'}


def replay_counts(replay):
    rows={s:{'visible_turns':Counter(),'selected':Counter(),'outcomes':Counter(),
             'accepted':0,'non_model':0} for s in 'abcd'}
    for turn in replay['turns']:
        for s,row in rows.items():
            obs=turn['observations'][s]; dec=turn['decisions'][s]
            row['visible_turns'].update(k for k in ACTIONS if obs['targets'].get(k))
            from_model=dec['source'] in ('model','manual-external')
            row['accepted']+=int(from_model and dec.get('clock_status')=='accepted')
            row['non_model']+=int(not from_model)
            if from_model and dec['action']['order'] in ACTIONS:
                row['selected'][dec['action']['order']]+=1
        for e in turn['events']:
            if e['kind'] in OUTCOMES and e.get('seat') in rows:
                rows[e['seat']]['outcomes'][e['kind']]+=1
    return rows


def probe_counts(probe, replay):
    if probe['replay_sha256']!=replay['replay_sha256'] or probe['host']!='Mac-Studio.local':
        raise ValueError('Wrong experiment input or host')
    pairs=defaultdict(list)
    counts=defaultdict(Counter)
    for q in probe['samples']:
        pairs[(q['model'],q['case'],q['seat'],q['round'])].append(q)
        name=q['presentation'];count=counts[name]
        count['calls']+=1
        if 'error' in q:
            count['errors']+=1
            continue
        count['choices_valid']+=1
        count['selected_'+q['action']['order']]+=1
        for e,n in q['resolution'].items():
            if e in OUTCOMES or e.endswith('_deferred') or e=='study_started':
                count['resolved_'+e]+=n
        if q['opportunities']!={k:len(replay['turns'][q['round']-1]['observations'][q['seat']]['targets'].get(k,[]))
                                for k in ('expand','accept','harvest','tend')}:
            raise ValueError('Opportunity counts differ from the replay')
    for pair in pairs.values():
        if len(pair)!=2 or {q['presentation'] for q in pair}!={'original','sidebar'}:
            raise ValueError('Incomplete or duplicated treatment pair')
        left,right=pair
        for k in ('seed','observation_sha256','controls_sha256','opportunities'):
            if left[k]!=right[k]:
                raise ValueError('Unmatched state, seed, or controls')
        if left['prompt_sha256']==right['prompt_sha256']:
            raise ValueError('Matched prompts were not independently presented')
    if len(pairs)!=6:
        raise ValueError('Expected six matched pairs')
    return counts


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('replay',type=Path)
    cli.add_argument('--probe',type=Path)
    a=cli.parse_args()
    r=json.loads(a.replay.read_text())
    result={'replay_sha256':r['replay_sha256'],'rounds':len(r['turns']),'seats':replay_counts(r)}
    if a.probe:result['paired_probe']=probe_counts(json.loads(a.probe.read_text()),r)
    print(json.dumps(result,sort_keys=True,indent=2))
