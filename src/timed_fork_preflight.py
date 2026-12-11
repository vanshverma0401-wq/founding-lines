"""Read-only proof for a future timed continuation; this module cannot start a match."""
from __future__ import annotations

import argparse
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import branching
import engine
from match_clock import Schedule
from timed_match import source_pins


def preflight(parent, cutoff, future, schedule, *, current_sources=None):
    if parent.get('mode')!='timed-models':
        raise ValueError('Use an exact private timed replay, not a spectator copy')
    draft,prefix=branching.branch(parent,cutoff,future=future,preview_timed=True)
    c=engine.prepare(draft)
    sealed=parent['runtime']['timed']
    if schedule.policy!=sealed['schedule']['policy']:
        raise ValueError('Keep the parent policy for this preflight; switching mode is a distinct experiment')
    room=c['turns']-cutoff
    if schedule.count>room:
        raise ValueError(f'{schedule.count} new windows cannot fit the {room} remaining configured seasons')
    windows=sorted((w for w in sealed['windows'] if w['status']=='committed'),key=lambda w:w['turn'])
    origins=[{'world_turn':w['turn'],'parent_window':w['index'],
              'checkpoint_sha256':w['checkpoint_sha256']} for w in windows[:cutoff]]
    if (
        [x['world_turn'] for x in origins]!=list(range(1,cutoff+1))
        or [x['checkpoint_sha256'] for x in origins]!=[x['checkpoint_sha256'] for x in prefix]
    ):
        raise ValueError('Historical clock-to-world correspondence cannot be established')
    checkpoint=engine.resume(c,prefix)
    first={s:engine.observe(c,checkpoint,s,cutoff) for s in engine.SEATS}
    running_sources=current_sources or source_pins()
    parent_sources=sealed.get('runtime_pins',{}).get('sources',{})
    source_differences=sorted(k for k in set(running_sources)|set(parent_sources)
                              if running_sources.get(k)!=parent_sources.get(k))
    return {
        'kind':'timed-fork-preflight-only',
        'status':'verified-history-future-plan-not-launched',
        'launcher_implemented':False,
        'parent':{'logical_replay_sha256':parent['replay_sha256'],'scenario_sha256':parent['scenario_sha256'],
                  'run_id':sealed['run_id'],'receipt_evidence':sealed['evidence'],'assignments':deepcopy(sealed['assignments'])},
        'parent_history':{'cutoff_turn':cutoff,'inherited_rounds':len(prefix),
                          'prefix_sha256':engine.digest(prefix),'checkpoint_sha256':engine.digest(checkpoint),
                          'origins':origins},
        'candidate_scenario':draft,
        'candidate_scenario_sha256':engine.digest(draft),
        'future_clock_plan':{'requested_schedule':schedule.__dict__,'window_count':schedule.count,
                             'world_seasons_remaining':room,'first_world_turn':cutoff+1,
                             'new_committed_rounds':0,
                             'first_observation_sha256':{s:engine.digest(o) for s,o in first.items()}},
        # A preflight has zero generated timing evidence. Parent receipt is a source,
        # never an operating clock for this candidate or a copy of current clock totals.
        'child_clock_receipt':None,
        'parent_rule_source_comparison':{'equal':not source_differences,'changed_or_missing':source_differences},
    }


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('parent',type=Path,help='Exact private timed replay JSON')
    p.add_argument('--turn',type=int,required=True);p.add_argument('--future',type=Path,required=True)
    p.add_argument('--preset',type=int,choices=(30,60,90),required=True)
    p.add_argument('--output',type=Path)
    a=p.parse_args()
    try:
        raw=a.parent.read_bytes(); parent=json.loads(raw)
        policy=parent['runtime']['timed']['schedule']['policy']
        result=preflight(parent,a.turn,json.loads(a.future.read_text()),Schedule.preset(a.preset,policy=policy))
        result['parent']['file_sha256']=sha256(raw).hexdigest()
        document=json.dumps(result,indent=2,sort_keys=True)+'\n'
        if a.output:
            with a.output.open('x') as file:file.write(document)
        else:print(document,end='')
    except (ValueError,TypeError,KeyError,OSError) as error:p.exit(2,f'{error}\n')


if __name__=='__main__':main()
