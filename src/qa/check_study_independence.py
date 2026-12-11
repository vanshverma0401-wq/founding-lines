"""Compare submitted replay prefixes; do not count same decisions twice."""
from itertools import combinations
import argparse
import hashlib
import json
from pathlib import Path

def dig(x):
    return hashlib.sha256(json.dumps(x,sort_keys=True,separators=(',',':'),ensure_ascii=True).encode()).hexdigest()

def sequence(r,only_actions):
    if only_actions:return [dig({s:d['action'] for s,d in t['decisions'].items()}) for t in r['turns']]
    return [t['checkpoint_sha256'] for t in r['turns']]

def prefix(a,b):return next((n for n,(x,y) in enumerate(zip(a,b)) if x!=y),min(len(a),len(b)))

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('replay',type=Path,nargs='+');a=p.parse_args()
    runs=[]
    for f in a.replay:
        r=json.loads(f.read_bytes())
        assert dig({k:v for k,v in r.items() if k!='replay_sha256'})==r['replay_sha256']
        t=r['runtime']['timed']; pins=t['runtime_pins']['local']['assignments']
        runs.append({'replay_sha256':r['replay_sha256'],'active_seconds':t['active_elapsed_ns']/1e9,
            'rounds':len(r['turns']),'scenario_sha256':r['scenario_sha256'],'per_seat_models':{s:x['id'] for s,x in pins.items()},
            'models':sorted({x['id'] for x in pins.values()}),'actions':sequence(r,True),'states':sequence(r,False)})
    pairs=[]
    for l,r in combinations(runs,2):
        stop=min(l['rounds'],r['rounds'])
        action=prefix(l['actions'],r['actions']);state=prefix(l['states'],r['states'])
        pairs.append({'left':l['replay_sha256'],'right':r['replay_sha256'],'overlap':stop,
                      'common_action_prefix':action,'common_state_prefix':state,'deduplicate_for_behavior':action==state==stop})
    print(json.dumps({'scope':'Length overlap of exact canonical action and state records, not an identity attestation or a causal result',
                      'runs':[{k:v for k,v in x.items() if k not in ('actions','states')} for x in runs],
                      'paired_overlaps':pairs},indent=2))
