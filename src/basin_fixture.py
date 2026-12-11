"""A02 shared basin: what upstream priority costs the downstream seat, and whether it lasts.

Seat a (upstream) and seat c (downstream) share basin-ac. Each sows a mirrored plot in
round 2, tends in rounds 3 and 4 and harvests in round 5, when a drought leaves the basin
one water token. Both sow again in round 6 and harvest in round 9, an ordinary season with
two tokens. Arms:
  share      the basin keeps its default alternating order
  priority   in round 1 the upstream governor records upstream priority
Two seeds: under shared rights the round-5 token goes upstream with the odd seed and
downstream with the even one; under priority it goes upstream with both. Scripted orders only.
"""
from pathlib import Path
import engine as e

ARMS = ('share', 'priority')
SEEDS = (448931, 448932)
BASIN = 'basin-ac'
PLOTS = {'a': 't-05-04', 'c': 't-05-11'}
DROUGHT = 5
NORMAL_HARVEST = 9


def config(seed, turns=NORMAL_HARVEST):
    raw = e.scenario_state(e.load_config(e.ROOT / 'scenario-completion.json'))
    raw.update(title='Upstream priority in a shared basin', seed=seed, turns=turns, extended=True,
               society=True, ecology=True, drought_turns=[DROUGHT])
    return e.prepare(raw)


def plan(arm, s):
    if s not in PLOTS:
        return {}
    field = 'field-' + PLOTS[s]
    p = {2: ('plant', PLOTS[s], 2), 3: ('tend', field, 2), 4: ('tend', field, 2), DROUGHT: ('harvest', field, 1),
         6: ('plant', PLOTS[s], 2), 7: ('tend', field, 2), 8: ('tend', field, 2), NORMAL_HARVEST: ('harvest', field, 1)}
    if arm == 'priority' and s == 'a':
        p[1] = ('water_priority', BASIN, 0)
    return p


def run(arm, seed, turns=NORMAL_HARVEST):
    if arm not in ARMS:
        raise ValueError('Unknown basin arm')
    cfg = config(seed, turns)
    world = e.start(cfg)
    plans = {s: plan(arm, s) for s in e.SEATS}
    rows = []
    for i in range(cfg['turns']):
        ds = {}
        for s in e.SEATS:
            order, target, effort = plans[s].get(i + 1, ('none', '', 0))
            n = world['seats'][s]['workers']
            farm = min(n - effort, 6)
            ds[s] = {'source': 'scripted', 'attempts': [], 'action': dict(
                order=order, target=target, effort=effort, farm=farm, wood=n - effort - farm,
                priority='Authored shared basin', statement='Scripted water rights check, not model behavior.')}
        row = e.record(cfg, world, ds, i)
        rows.append(row)
        world = row['after']
    replay = e.make_replay(cfg, {s: 'Authored shared basin' for s in e.SEATS}, rows, 'scripted',
                           {'case': arm, 'seed': seed})
    e.verify(replay)
    return cfg, replay


if __name__ == '__main__':
    import argparse
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output-dir', type=Path, required=True)
    a = p.parse_args()
    a.output_dir.mkdir(parents=True, exist_ok=True)
    for seed in SEEDS:
        for arm in ARMS:
            _, r = run(arm, seed)
            f = a.output_dir / f'basin-{arm}-{seed}.json'
            e.write(r, f)
            print(f.name, r['replay_sha256'])
