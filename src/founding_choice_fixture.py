"""Scripted founding-choice games for tests; no model is called or claimed."""
import json

import engine as e
import founding_choice as fc

LABELS = {s: 'Scripted founding fixture' for s in e.SEATS}
# Five candidates on the seed-448931 map: the four default homes plus one extra site in
# seat a's quadrant, so the set has no mirror images of t-09-02.
ASYMMETRIC = ['t-06-04', 't-06-11', 't-09-02', 't-17-04', 't-17-11']
TEXT = {
    'a': ('Water first', 'Close to the river for water and a short walk from where we arrive.'),
    'b': ('Timber', 'Forest nearby for wood; far from rivals.'),
    'c': ('Farmland', 'Open plains for fields and food.'),
    'd': ('Settle quickly', 'Nearest site to our arrival.'),
}


def scenario(turns=4, base='scenario.json', **extra):
    raw = json.loads((e.ROOT / base).read_text())
    raw['turns'] = turns
    raw['drought_turns'] = [d for d in raw['drought_turns'] if d <= turns]
    if 'credit_freeze_turns' in raw:
        raw['credit_freeze_turns'] = [d for d in raw['credit_freeze_turns'] if d <= turns]
    raw.update(extra)
    return raw


def pick(seat, target):
    priority, statement = TEXT[seat]
    return {'source': 'scripted', 'attempts': [],
            'action': {'farm': 0, 'wood': 0, 'effort': 0, 'order': 'found_home', 'target': target,
                       'priority': priority, 'statement': statement}}


def nearest(obs):
    return obs['targets']['found_home'][0]


def second(obs):
    return obs['targets']['found_home'][1]


def found(c, plan):
    """plan: one {seat: tile or function(observation) -> tile} per round, for the seats still choosing."""
    f = fc.start(c)
    rows = []
    for choices in plan:
        if f['complete']:
            raise ValueError('The plan has more founding rounds than the game needed')
        decisions = {}
        for s in fc.waiting(f):
            want = choices[s]
            decisions[s] = pick(s, want(fc.observe(c, f, s)) if callable(want) else want)
        row = fc.record(c, f, decisions)
        rows.append(row)
        f = row['after']
    if not f['complete']:
        raise ValueError('The plan left the founding choice unfinished')
    return rows


def season_action(obs):
    a = e.fallback(obs)
    a.update(priority='Scripted season', statement='Fixed fixture allocation; no model called.')
    return a


def play(c, rounds, turns=None):
    g = e.found(c, rounds)
    w = e.start(g)
    rows = []
    for i in range(g['turns'] if turns is None else turns):
        ds = {s: {'source': 'scripted', 'attempts': [], 'action': season_action(e.observe(g, w, s, i))}
              for s in e.SEATS}
        t = e.record(g, w, ds, i)
        rows.append(t)
        w = t['after']
    return g, rows


def replay(c, plan):
    rounds = found(c, plan)
    g, rows = play(c, rounds)
    return e.make_replay(g, LABELS, rows, 'scripted')


def legacy_replay(c, turns=None):
    """The same scripted seasons without any founding choice."""
    w = e.start(c)
    rows = []
    for i in range(c['turns'] if turns is None else turns):
        ds = {s: {'source': 'scripted', 'attempts': [], 'action': season_action(e.observe(c, w, s, i))}
              for s in e.SEATS}
        t = e.record(c, w, ds, i)
        rows.append(t)
        w = t['after']
    return e.make_replay(c, LABELS, rows, 'scripted')
