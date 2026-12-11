"""P10 reversal: a founded colony gives residents back only after home is empty.

Seat a founds a colony from the hearth cohort by round 5 (three residents move).
In the 'starved' arm it stops farming from round 6; departures empty the home share
first and only then reduce the colony. The 'fed' arm keeps farming.
"""
from pathlib import Path
import engine as e
from town_pantry_fixture import SEEDS, SITE, TILE

ARMS = ('fed', 'starved')
COHORT = 'a-hearth'
STARVE_FROM = 6
PLAN = {1: ('scout', 't-06-06', 1), 2: ('expand', TILE, 2), 3: ('colonize', SITE + '@' + COHORT, 3),
        4: ('work_colony', SITE, 2), 5: ('work_colony', SITE, 2)}


def config(seed=SEEDS[0], turns=22):
    raw = e.scenario_state(e.load_config(e.ROOT / 'scenario-completion.json'))
    raw.update(title='A colony returns residents only after home is empty', seed=seed, turns=turns,
               drought_turns=[], extended=True, civic=True, society=True, colonies=True,
               terrain_overrides={TILE: 'plains'})
    return e.prepare(raw)


def decisions(world, t, arm):
    out = {}
    for s in e.SEATS:
        order, target, effort = PLAN.get(t, ('none', '', 0)) if s == 'a' else ('none', '', 0)
        n = world['seats'][s]['workers']
        farm = min(n - effort, 0 if (s == 'a' and arm == 'starved' and t >= STARVE_FROM) else 8)
        out[s] = {'source': 'scripted', 'attempts': [], 'action': dict(
            order=order, target=target, effort=effort, farm=farm, wood=n - farm - effort,
            priority='Authored colony reversal', statement='Scripted proof of colony accounting, not model behavior.')}
    return out


def run(arm, seed=SEEDS[0], turns=22):
    if arm not in ARMS:
        raise ValueError('Unknown colony reversal arm')
    cfg = config(seed, turns)
    world = e.start(cfg)
    rows = []
    for i in range(cfg['turns']):
        row = e.record(cfg, world, decisions(world, i + 1, arm), i)
        rows.append(row)
        world = row['after']
    replay = e.make_replay(cfg, {s: 'Authored colony reversal' for s in e.SEATS}, rows, 'scripted', {'case': arm})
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
        f = a.output_dir / f'colony-reversal-{arm}.json'
        e.write(r, f)
        print(f.name, r['replay_sha256'])
