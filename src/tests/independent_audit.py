"""Cross-check released artifacts beyond engine.unit tests."""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import engine


def inspect(p):
    r=json.loads(Path(p).read_text())
    assert engine.verify(r)
    seats=r['seats']
    tiles={t['id'] for t in r['tiles']}
    assert len(tiles)==len(r['tiles']) and len(seats)==4
    assert len({(t['x'],t['y']) for t in r['tiles']})==len(tiles)
    assert all(s['home'] in tiles for s in seats.values())
    assert len({s['home'] for s in seats.values()})==4
    last=r['initial']; ids=set(); decided=0;touched=set();counts={}
    for t in r['turns']:
        assert t['before']==last
        assert t['checkpoint_sha256']==engine.digest(t['after'])
        assert set(t['observations'])==set(t['decisions'])==set(seats)
        for s, o in t['observations'].items():
            assert set(o['tiles'])<=tiles
            assert all(v['status'] in ('known','stale','unknown') for v in o['tiles'].values())
            assert engine.validate(t['decisions'][s]['action'],o) is not None
            a=t['decisions'][s]
            if a['source']=='model':
                attempts=a['attempts']; assert attempts and 'error' not in attempts[-1]
                assert attempts[0]['input']==engine.prompt(o)
                assert engine.validate(json.loads(attempts[-1]['output']),o)==a['action']
            elif a['source']=='fallback':
                assert a['attempts'] and all('error' in x for x in a['attempts'])
        for e in t['events']:
            assert e['id'] not in ids, 'event IDs must be stable and unique across turns'
            ids.add(e['id']); touched.add(e['kind'])
            counts[e['kind']]=counts.get(e['kind'],0)+1
            for k in ('tile','target_tile'):
                if e.get(k) is not None: assert e[k] in tiles, (k,e)
        for s in t['after']['seats'].values():
            assert 0<=s['food']<=s['capacity'] and s['timber']>=0 and s['unfed_total']>=0
        decided+=len(t['decisions'])
        last=t['after']
    print(json.dumps(dict(path=p,turns=len(r['turns']),decisions=decided,event_counts=counts,
                          replay_sha256=r['replay_sha256'],checkpoint_sha256=r['turns'][-1]['checkpoint_sha256']),
                     sort_keys=True))
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('replays',nargs='+');a=p.parse_args()
    for path in a.replays: inspect(path)
