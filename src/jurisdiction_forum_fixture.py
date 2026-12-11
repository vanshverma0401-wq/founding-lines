"""A07 scripted proof: one disputed land right, three elected towns, a later change in office.

Seat a titles its outpost t-06-05 as commons, and its local hardship appeal is denied. a's
scouts meet two other towns, c and then b. d is elected every term but a never meets it.
From round 15 a can take the denied appeal to either c or b, never to both.

Arms (the scripted decisions are the same in every arm except one):
  granted  - round 15: a asks c; c consents and restores mixed use.
  upheld   - round 15: a asks b instead; b consents and upholds the commons title.
  declined - as granted, but in round 16 c declines instead of consenting.

b, c and d submit the same consent and decision orders in every arm; only the named reviewer's
count. a later tries the other forum (rounds 17 and 21) and is refused in every arm. In round 19
a, b and c all elect a new delegate. Under its new delegate a plants, tends and harvests the
disputed tile (rounds 20-24); only the granted arm lets it. Round 24's election, with no
nominees, leaves every town in caretaker status.
"""
from copy import deepcopy
import engine

ARMS = ('granted', 'upheld', 'declined')
TURNS = 24
TILE = 't-06-05'
FIELD = 'field-' + TILE
APPEAL = 'appeal-006-a'
CASE = 'civreview-015-a'
CHOICE = 15      # a picks the forum
ANSWER = 16      # the reviewer answers
OFFICE = 19      # the later change in office
PLAN = {
    1: {'a': ('nominate_delegate', 'a-hearth', 0), 'c': ('nominate_delegate', 'c-hearth', 0),
        'd': ('nominate_delegate', 'd-hearth', 0)},
    2: {'a': ('expand', TILE, 2)},
    3: {'a': ('scout', 't-06-06', 1)},
    4: {'a': ('scout', 't-06-09', 1)},                       # a meets c
    5: {'a': ('register_title', TILE + '@commons', 1)},
    6: {'a': ('appeal_title', TILE, 0), 'c': ('nominate_delegate', 'c-hearth', 0),
        'd': ('nominate_delegate', 'd-hearth', 0)},
    7: {'a': ('nominate_delegate', 'a-hearth', 0)},
    8: {'a': ('scout', 't-07-03', 1)},                       # the local appeal is denied this round
    9: {'a': ('scout', 't-10-03', 1)},
    10: {'a': ('scout', 't-13-03', 1)},
    11: {'a': ('scout', 't-15-03', 1), 'b': ('nominate_delegate', 'b-hearth', 0),   # a meets b
         'c': ('nominate_delegate', 'c-hearth', 0), 'd': ('nominate_delegate', 'd-hearth', 0)},
    12: {'a': ('nominate_delegate', 'a-hearth', 0)},
    CHOICE: {'a': ('request_civic_review', APPEAL + '@c', 0)},
    ANSWER: {s: ('consent_civic_review', CASE, 0) for s in ('b', 'c', 'd')},
    17: {'a': ('request_civic_review', APPEAL + '@b', 0), 'b': ('decide_civic_review', CASE + '@uphold', 0),
         'c': ('decide_civic_review', CASE + '@mixed', 0)},
    18: {'a': ('nominate_delegate', 'a-river', 0), 'b': ('nominate_delegate', 'b-river', 0),
         'c': ('nominate_delegate', 'c-river', 0), 'd': ('nominate_delegate', 'd-hearth', 0)},
    20: {'a': ('plant', TILE, 2)},
    21: {'a': ('request_civic_review', APPEAL + '@c', 0)},
    22: {'a': ('tend', FIELD, 2)},
    23: {'a': ('tend', FIELD, 2)},
    24: {'a': ('harvest', FIELD, 1)},
}


def plan(arm):
    if arm not in ARMS: raise ValueError('Unknown jurisdiction forum arm')
    p = deepcopy(PLAN)
    if arm == 'upheld': p[CHOICE]['a'] = ('request_civic_review', APPEAL + '@b', 0)
    if arm == 'declined': p[ANSWER]['c'] = ('decline_civic_review', CASE, 0)
    return p


def config():
    data = engine.scenario_state(engine.load_config(engine.ROOT / 'scenario-completion.json'))
    data.update(title='Riven Vale • One right, three towns', turns=TURNS, drought_turns=[], extended=True,
                society=True, diplomacy=True, jurisdiction=True, institutions=True, government_forms=True,
                civic_appeal=1)
    return data


def decide(p, w, i):
    ds = {}
    for s in engine.SEATS:
        n = w['seats'][s]['workers']; order, target, effort = p.get(i + 1, {}).get(s, ('none', '', 0))
        farm = min(8, n - effort)
        ds[s] = {'source': 'scripted', 'attempts': [], 'action': dict(
            order=order, target=target, farm=farm, wood=n - effort - farm, effort=effort,
            priority='Authored jurisdiction forum', statement='Scripted check of a disputed right, not model behavior.')}
    return ds


def run(arm, resume_at=None):
    p = plan(arm); c = engine.prepare(config()); w = engine.start(c); rows = []
    for i in range(c['turns']):
        if i == resume_at: w = engine.resume(c, rows)
        row = engine.record(c, w, decide(p, w, i), i); rows.append(row); w = row['after']
    r = engine.make_replay(c, {s: 'Authored fixture' for s in engine.SEATS}, rows, 'scripted',
                           {'purpose': 'one disputed right across three elected towns and a later change in office',
                            'arm': arm})
    engine.verify(r)
    return r


if __name__ == '__main__':
    import argparse
    from pathlib import Path
    ap = argparse.ArgumentParser(); ap.add_argument('arm', choices=ARMS)
    ap.add_argument('--resume-at', type=int); ap.add_argument('--output', type=Path, required=True)
    a = ap.parse_args(); r = run(a.arm, a.resume_at); engine.write(r, a.output); print(r['replay_sha256'])
