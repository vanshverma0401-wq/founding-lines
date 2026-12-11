"""A09 coalition dispute: competing offers to one seat, a two-member breach, then remedy or withdrawal.

Seats a, c and d scout in rounds 1-8 (a meets b, c and d; c meets a; d meets b). In round 9 two
offers reach b at once: a invites b and c (fed-009-abc) and d invites b alone (fed-009-bd).
b refuses d's offer (round 10) and ratifies a's (round 11), so abc's first dues fall in round 12.
c has put every worker on timber since round 9 and holds no food, so its round-12 installment
fails; a spends its round-12 order on an aid offer to c instead of paying. Two of the three
members are in breach at once. c counters for larger aid (round 13), and in round 14:
  remedy      a accepts the counter, pays c 2 food on each of rounds 15-17, c repays its
              arrears from the first installment (15), a repays its own (18), and c then
              draws pooled relief that a and b approve (19-21)
  withdrawal  a refuses the counter, c leaves the charter (15) and a repays alone
Rounds 1-13 are the same in both arms. Scripted orders only.
"""
from pathlib import Path

import engine as e
from federation_fixture import PLAN as CONTACT

ARMS = ('remedy', 'withdrawal')
CHARTER = 'fed-009-abc'
RIVAL = 'fed-009-bd'
OFFER, COUNTER = 'terms-012-a', 'terms-013-c'
RELIEF = 'fed-aid-019-c'
DUE, ANSWER, REPAY = 12, 14, 15
HARDSHIP = range(9, 16)  # rounds in which c farms nothing


def plans(arm):
    plan = {n: dict(CONTACT[n]) for n in range(1, 9)}
    plan[1].update(c=('scout', 't-06-09', 1), d=('scout', 't-17-09', 1))
    plan[2].update(c=('scout', 't-06-06', 1), d=('scout', 't-17-06', 1))
    plan[9] = {'a': ('invite_federation', 'b@c', 0), 'd': ('invite_federation', 'b', 0)}
    plan[10] = {'b': ('refuse_federation', RIVAL, 0), 'c': ('ratify_federation', CHARTER, 0)}
    plan[11] = {'b': ('ratify_federation', CHARTER, 0)}
    plan[12] = {'a': ('propose_terms', 'c@aid-1', 0), 'b': ('pay_federation', CHARTER, 0),
                'c': ('pay_federation', CHARTER, 0)}
    plan[13] = {'c': ('counter_terms', OFFER + '@aid-2', 0)}
    plan[14] = {'b': ('pay_federation', CHARTER, 0)}
    if arm == 'remedy':
        plan[14]['a'] = ('accept_terms', COUNTER, 0)
        plan[15] = {'a': ('honor_terms', COUNTER, 0), 'c': ('settle_federation', CHARTER, 0)}
        plan[16] = {'a': ('honor_terms', COUNTER, 0), 'b': ('pay_federation', CHARTER, 0),
                    'c': ('pay_federation', CHARTER, 0)}
        plan[17] = {'a': ('honor_terms', COUNTER, 0)}
        plan[18] = {'a': ('settle_federation', CHARTER, 0), 'b': ('pay_federation', CHARTER, 0),
                    'c': ('pay_federation', CHARTER, 0)}
        plan[19] = {'c': ('petition_federation', CHARTER, 0)}
        plan[20] = {s: ('pay_federation', CHARTER, 0) for s in 'abc'}
        plan[21] = {s: ('approve_federation', RELIEF, 0) for s in 'ab'}
    else:
        plan[14]['a'] = ('refuse_terms', COUNTER, 0)
        plan[15] = {'a': ('settle_federation', CHARTER, 0), 'c': ('leave_federation', CHARTER, 0)}
        for n in (16, 18, 20):
            plan[n] = {s: ('pay_federation', CHARTER, 0) for s in 'ab'}
    return plan


def config(turns=21):
    data = e.scenario_state(e.load_config(e.ROOT / 'scenario-completion.json'))
    data.update(title='Riven Vale • Coalition dispute', turns=turns, drought_turns=[],
                extended=True, diplomacy=True, politics=True, federation=True)
    return e.prepare(data)


def run(arm, resume_at=None):
    if arm not in ARMS:
        raise ValueError('Unknown coalition dispute arm')
    cfg = config()
    world = e.start(cfg)
    plan = plans(arm)
    rows = []
    for i in range(cfg['turns']):
        if resume_at == i:
            world = e.resume(cfg, rows)
        ds = {}
        for s in e.SEATS:
            order, target, effort = plan.get(i + 1, {}).get(s, ('none', '', 0))
            n = world['seats'][s]['workers']
            farm = 0 if s == 'c' and i + 1 in HARDSHIP else min(8, n - effort)
            ds[s] = {'source': 'scripted', 'attempts': [], 'action': dict(
                order=order, target=target, effort=effort, farm=farm, wood=n - farm - effort,
                priority='Authored coalition dispute', statement='Scripted proof of coalition terms, not model behavior.')}
        row = e.record(cfg, world, ds, i)
        rows.append(row)
        world = row['after']
    replay = e.make_replay(cfg, {s: 'Authored coalition dispute' for s in e.SEATS}, rows, 'scripted', {'case': arm})
    e.verify(replay)
    return cfg, replay


if __name__ == '__main__':
    import argparse
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output-dir', type=Path, required=True)
    a = p.parse_args()
    a.output_dir.mkdir(parents=True, exist_ok=True)
    for arm in ARMS:
        _, r = run(arm)
        f = a.output_dir / f'coalition-dispute-{arm}.json'
        e.write(r, f)
        print(f.name, r['replay_sha256'])
