"""P11 joined chain with no injected units: recruit, train, upkeep, march, contest, ceasefire.

Seat c expands up the plains corridor of column 6 to t-06-07 by round 4. Seat a
recruits a group at home in round 1, trains it in rounds 3 and 4, marches it to
t-06-06 and contests c's outpost in round 7. In the 'ceasefire' arm c calls a
ceasefire on a in round 7; a contests again in round 10 after it lapses.
"""
from pathlib import Path
import engine as e

ARMS = ('capture', 'ceasefire')
GID = 'group-a-001'
HOME = 't-06-04'
FRONT = 't-06-07'
TARGET = GID + '@' + FRONT


def plans(arm):
    a = {1: ('recruit', HOME, 3), 3: ('train', GID, 2), 4: ('train', GID, 2),
         5: ('move', GID + '@t-06-05', 1), 6: ('move', GID + '@t-06-06', 1), 7: ('contest', TARGET, 3)}
    c = {1: ('expand', 't-06-10', 2), 2: ('expand', 't-06-09', 2), 3: ('expand', 't-06-08', 2), 4: ('expand', FRONT, 2)}
    if arm == 'ceasefire':
        c[7] = ('ceasefire', 'a', 0)
        a[10] = ('contest', TARGET, 3)
    return {'a': a, 'c': c}


def run(arm, turns=11):
    if arm not in ARMS:
        raise ValueError('Unknown group contest arm')
    raw = e.scenario_state(e.load_config())
    raw.update(title='A recruited group takes a real outpost; a ceasefire delays it', extended=True,
               turns=turns, drought_turns=[])
    cfg = e.prepare(raw)
    world = e.start(cfg)
    plan = plans(arm)
    rows = []
    for i in range(turns):
        ds = {}
        for s in e.SEATS:
            order, target, effort = plan.get(s, {}).get(i + 1, ('none', '', 0))
            free = world['seats'][s]['workers'] - effort
            farm = max(0, free - (4 if s == 'c' else 2))
            ds[s] = {'source': 'scripted', 'attempts': [], 'action': dict(
                farm=farm, wood=free - farm, effort=effort, order=order, target=target,
                priority='Authored group contest', statement='Scripted proof of the group chain, not model behavior.')}
        row = e.record(cfg, world, ds, i)
        rows.append(row)
        world = row['after']
    replay = e.make_replay(cfg, {s: 'Authored group contest' for s in e.SEATS}, rows, 'scripted', {'case': arm})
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
        f = a.output_dir / f'group-contest-{arm}.json'
        e.write(r, f)
        print(f.name, r['replay_sha256'])
