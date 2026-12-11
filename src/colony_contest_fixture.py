"""P11 settlement loss: a rival group takes a colony site while it is being built, not once it is lived in.

Seat a holds the outpost t-06-05. Seat c recruits a group at home (round 1), trains it
(rounds 3-4), marches it north to t-06-06 (rounds 5-9) and contests the outpost in round 10.
  building    a starts its colony in round 9, so the project is unfinished in round 10
  inhabited   a starts in round 6 and the colony is lived in from round 8
In the building arm c's group then steps onto the captured outpost (round 11) and turns on
a's home (round 12). Under these rules neither an inhabited colony nor a home is a lawful
target, so those contests are forced as scripted orders to show the refusals. Scripted
orders only.
"""
from pathlib import Path
import engine as e
from colony_reversal_fixture import COHORT, SITE, TILE, config

ARMS = ('building', 'inhabited')
GID = 'group-c-001'
TARGET = GID + '@' + TILE
HOME = 't-06-04'
CONTEST = 10
COLONY_START = {'building': 9, 'inhabited': 6}


def plans(arm):
    start = COLONY_START[arm]
    a = {1: ('scout', 't-06-06', 1), 2: ('expand', TILE, 2), start: ('colonize', SITE + '@' + COHORT, 3),
         start + 1: ('work_colony', SITE, 2), start + 2: ('work_colony', SITE, 2)}
    c = {1: ('recruit', 't-06-11', 3), 3: ('train', GID, 2), 4: ('train', GID, 2)}
    for n, tile in zip(range(5, 10), ('t-06-10', 't-06-09', 't-06-08', 't-06-07', 't-06-06')):
        c[n] = ('move', GID + '@' + tile, 1)
    c[CONTEST] = ('contest', TARGET, 3)
    if arm == 'building':
        c[CONTEST + 1] = ('move', TARGET, 1)
        c[CONTEST + 2] = ('contest', GID + '@' + HOME, 3)
    return {'a': a, 'c': c}


def run(arm, turns=13):
    if arm not in ARMS:
        raise ValueError('Unknown colony contest arm')
    cfg = config(turns=turns)
    world = e.start(cfg)
    plan = plans(arm)
    rows = []
    for i in range(cfg['turns']):
        ds = {}
        for s in e.SEATS:
            order, target, effort = plan.get(s, {}).get(i + 1, ('none', '', 0))
            n = world['seats'][s]['workers']
            farm = min(n - effort, 8)
            ds[s] = {'source': 'scripted', 'attempts': [], 'action': dict(
                order=order, target=target, effort=effort, farm=farm, wood=n - farm - effort,
                priority='Authored colony contest', statement='Scripted proof of colony loss rules, not model behavior.')}
        row = e.record(cfg, world, ds, i)
        rows.append(row)
        world = row['after']
    replay = e.make_replay(cfg, {s: 'Authored colony contest' for s in e.SEATS}, rows, 'scripted', {'case': arm})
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
        f = a.output_dir / f'colony-contest-{arm}.json'
        e.write(r, f)
        print(f.name, r['replay_sha256'])
