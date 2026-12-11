"""A12 era capability: the same start with or without early schooling, on declared held-out conditions.

Seat a follows learning_release_fixture's domestic path: a Learning House and soil study (rounds 1-8),
then, in round 9, the arms diverge:
  schooled    three adults are schooled (grower, artisan, grower) in rounds 9-17
  unschooled  a gives no orders in rounds 9-17, so that labour goes to timber instead
Both arms found the same colony (rounds 18-21) and in round 22 order a Reading Room charter at it.
Seat c follows the learning fixture's archive steps. Scripted orders only.

The schedule was written against the development condition only. The held-out conditions were
declared before any run of this fixture and were not used to choose or adjust it: three seeds that
appear nowhere else in the repository (new maps and starting residents), with a different drought
calendar that also falls during schooling and after the charter.
"""
from pathlib import Path

import engine as e
from learning_release_fixture import C_STEPS, OUTPOST, SCHEDULE, make

ARMS = ('schooled', 'unschooled')
DEVELOPMENT = ((283606, (8, 16, 24)),)
HELD_OUT = tuple((seed, (6, 13, 22, 27)) for seed in (135791, 402263, 918273))
CONDITIONS = DEVELOPMENT + HELD_OUT
SPLIT, CHARTER, TURNS = 9, 22, 30
SCHOOLING = range(SPLIT, 18)


def plans(arm):
    plan = {t: a for t, a in SCHEDULE['domestic'].items() if t <= 21}
    if arm == 'unschooled':
        for t in SCHOOLING:
            plan.pop(t, None)
    plan[CHARTER] = ('charter_network_site', OUTPOST + '@reading_room', 2)
    return plan


def config(seed, droughts):
    raw = make(seed)
    raw.update(title='Riven Vale • Era capability', turns=TURNS, drought_turns=list(droughts), civic_network=True)
    return e.prepare(raw)


def run(arm, seed, droughts, resume_at=None):
    if arm not in ARMS:
        raise ValueError('Unknown era capability arm')
    cfg = config(seed, droughts)
    world = e.start(cfg)
    plan = plans(arm)
    rows = []
    for i in range(cfg['turns']):
        if resume_at == i:
            world = e.resume(cfg, rows)
        ds = {}
        for s in e.SEATS:
            order, target, effort = (plan if s == 'a' else C_STEPS if s == 'c' else {}).get(i + 1, ('none', '', 0))
            n = world['seats'][s]['workers']
            effort = min(n, effort)
            farm = min(7, n - effort)
            ds[s] = {'source': 'scripted', 'attempts': [], 'action': dict(
                order=order, target=target, effort=effort, farm=farm, wood=n - farm - effort,
                priority='Authored era capability', statement='Scripted proof of era rules, not model behavior.')}
        row = e.record(cfg, world, ds, i)
        rows.append(row)
        world = row['after']
    replay = e.make_replay(cfg, {s: 'Authored era capability' for s in e.SEATS}, rows, 'scripted',
                           {'case': arm, 'seed': seed, 'held_out': (seed, droughts) in HELD_OUT})
    e.verify(replay)
    return cfg, replay


if __name__ == '__main__':
    import argparse
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output-dir', type=Path, required=True)
    a = p.parse_args()
    a.output_dir.mkdir(parents=True, exist_ok=True)
    for seed, droughts in CONDITIONS:
        for arm in ARMS:
            _, r = run(arm, seed, droughts)
            f = a.output_dir / f'era-capability-{seed}-{arm}.json'
            e.write(r, f)
            print(f.name, r['replay_sha256'])
