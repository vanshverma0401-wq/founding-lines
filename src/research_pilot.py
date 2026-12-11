"""Check comparability and summarize a counterbalanced *two*-snapshot pilot."""
import argparse
from collections import Counter
import json
from pathlib import Path
import statistics as stats
import experiment


def compare(files,require_four=False):
    rs=[experiment.verify_replay(f) for f in files]
    if not rs:raise ValueError('Supply completed first-seed comparison runs')
    if any(r['mode']!='local-models' or len(r['turns'])!=30 or not r['complete'] for r in rs):
        raise ValueError('Comparison needs complete pinned 30×4 model matches')
    key='scenario_sha256'
    if len({r[key] for r in rs})!=1:raise ValueError('Scenario versions differ')
    comparisons=('engine_sha256','runner_sha256','scenario_file_sha256','rules_source_pins','temperature',
                 'context_tokens','max_tokens','attempt_limit')
    if any(any(r['runtime'][k]!=rs[0]['runtime'][k] for k in comparisons) for r in rs):
        raise ValueError('Model interface or rules pins differ; treat as separate experiments')
    matrix={}; ids={}
    n_models=set()
    model_summary={}
    rows=[]
    seen=set()
    for r in rs:
        runtime=r['runtime'];rot=runtime.get('seat_rotation')
        if rot in seen or rot not in range(4):raise ValueError('Expected distinct declared rotations 0–3')
        seen.add(rot)
        for s,entry in runtime['assignments'].items():
            weight=entry['weights_sha256'];model=entry['id']
            if model in ids and ids[model]!=weight:raise ValueError('Different weights under same label')
            ids[model]=weight
            n_models.add(model)
            matrix.setdefault(model,Counter())[s]+=1
            last=r['turns'][-1]['after']['seats'][s]
            rows.append(dict(rotation=rot,seat=s,model=model,fallbacks=sum(t['decisions'][s]['source']=='fallback' for t in r['turns']),
                     decisions=len(r['turns']),remaining_food=last['food'],unfed=last['unfed_total'],
                     population=last.get('population'),actions=dict(Counter(t['decisions'][s]['action']['order'] for t in r['turns']))))
    if require_four and (len(n_models)!=4 or len(set(ids.values()))!=4):
        raise ValueError(f'Four distinct snapshots required; observed {len(n_models)}')
    balanced=seen==set(range(4)) and all(set(t)==set('abcd') and len(set(t.values()))==1 for t in matrix.values())
    if require_four and not balanced:raise ValueError('The four-snapshot study needs all four balanced rotations')
    for m in sorted(matrix):
        ms=[v for v in rows if v['model']==m]
        model_summary[m]={'seats':dict(matrix[m]),'seat_runs':len(ms),
               'decisions':sum(x['decisions'] for x in ms),'fallbacks':sum(x['fallbacks'] for x in ms),
               'median_unmet_meals_descriptive_only':stats.median(x['unfed'] for x in ms)}
    return {'study_status':'4-distinct-model design' if len(n_models)==4 and balanced else
                           'balanced two-snapshot pilot only' if balanced and len(n_models)==2 else 'incomplete comparison',
            'balanced':balanced,'distinct_snapshots':len(n_models),'match_count':len(rs),
            'rotations':sorted(seen),'models':model_summary,'seat_rows':rows,'scenario':rs[0][key],
            'replays':[r['replay_sha256'] for r in rs],
            'interpretation':'One shared scenario seed; outcomes and opponents are dependent. No causal ranking or generalization.'}


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('replays',nargs='+',type=Path)
    p.add_argument('--require-four',action='store_true');p.add_argument('--output',type=Path)
    a=p.parse_args()
    try:
        out=json.dumps(compare(a.replays,a.require_four),indent=2)+'\n'
    except ValueError as e:p.exit(2,str(e)+'\n')
    if a.output:a.output.write_text(out)
    else:print(out)
