"""Replay exact rejected responses under old and new public-note limits; no new inference."""
import argparse
from collections import Counter
import json
from pathlib import Path

import engine
from orders import interpret

GAMEPLAY=('farm','wood','effort','order','target')


def evaluate(r):
    engine.verify(r)
    rows=[]
    for turn in r['turns']:
        for seat,decision in turn['decisions'].items():
            obs=turn['observations'][seat]
            if 'choice_text_v2' in obs:
                raise ValueError('Require a replay recorded before the optional public-note change')
            current={**obs,'choice_text_v2':engine.CHOICE_TEXT_V2}
            executed={k:decision['action'][k] for k in GAMEPLAY}
            for i,a in enumerate(decision.get('attempts',[])):
                if a.get('error')!='Invalid priority field': continue
                raw=json.loads(a['output'])
                try:
                    engine.validate(raw,obs)
                except ValueError as e:
                    if str(e)!=a['error']:raise ValueError('Recorded rejection did not reproduce') from e
                else:
                    raise ValueError('Legacy validation unexpectedly accepted the reply')
                row={'turn':turn['turn'],'seat':seat,'attempt':i+1,'old_result':a['error'],
                     'priority_chars':len(raw['priority'].strip()),'input_sha256':engine.digest(a['output']),
                     'executed':executed,'executed_source':decision['source']}
                try:
                    candidate=engine.validate(raw,current)
                    assert candidate==raw, 'Canonical input was changed by validation'
                    if obs.get('order_targets_version'):
                        candidate=interpret(candidate,current)
                    row['candidate']={k:candidate[k] for k in GAMEPLAY}
                    row['differences']=[k for k in GAMEPLAY if candidate[k]!=executed[k]]
                    row['new_result']='legal unchanged text'
                except ValueError as e:
                    row['new_result']='still rejected: '+str(e)
                rows.append(row)
    first={}
    for row in rows:
        first.setdefault((row['turn'],row['seat']),row)
    return {
      'replay_sha256':r['replay_sha256'],'recovered_attempt_counts':dict(Counter(row['new_result'] for row in rows)),
      'distinct_decision_windows_with_note_rejection':len(first),
      'first_rejections_recovered_with_different_gameplay':sum(bool(row.get('differences')) for row in first.values()),
      'first_rejections_recovered_with_same_gameplay':sum('differences' in row and not row['differences'] for row in first.values()),
      'rows':rows,
      'limit':'Frozen raw replies parsed using the exact recorded observation with only a new public-note limit added. Does not reapply choices, simulate downstream outcomes, edit the match, or measure model preference. The actual next-generation prompt is different.'
    }


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('replay',type=Path,nargs='+')
    args=p.parse_args()
    print(json.dumps({'schema':'founding-lines/public-note-validation-audit/1',
                      'runs':[evaluate(json.loads(f.read_bytes())) for f in args.replay]},indent=2,sort_keys=True))

if __name__=='__main__':main()
