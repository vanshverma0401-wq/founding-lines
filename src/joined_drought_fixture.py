"""Joined P02/P04/P10 case: one tagged crop from a paid field crew to town stock and drought meals.

Authored (scripted) orders only. Three matched arms share every round before the crew choice:
  crew      the legal crew is booked, staffed, the crop is harvested, stocked and later fed
  declined  the same crew offer is visible but declined, so no crop matures
  short     the crew is booked and funded but no farm worker is assigned, so it pauses
Every arm then meets the same drought (rounds 18-22) and the same road break (round 19).
"""
from copy import deepcopy

import engine as e
from farm_work_orders import START, CANCEL
from town_pantry_fixture import HOME, TILE, SITE, FIELD, ROAD, SEEDS

ARMS = ('crew', 'declined', 'short')
CREW_ROUND = 7          # the crew offer is first taken (or declined) here
HARVEST_ROUND = 10      # the crop is mature here in the crew arm
DROUGHT = [18, 19, 20, 21, 22]
BREAK = 19
PLAN = {
    1: ('scout', 't-06-06', 1), 2: ('expand', TILE, 2), 3: ('colonize', SITE + '@a-hearth', 3),
    4: ('work_colony', SITE, 2), 5: ('work_colony', SITE, 2), 6: ('plant', TILE, 2),
    7: (START, FIELD, 2),
    10: ('harvest', FIELD, 1),
    11: ('establish_town_pantry', SITE, 2), 12: ('stock_town_pantry', SITE + '@' + FIELD, 1),
    13: ('reserve_meals', HOME, 0), 14: ('build_road', ROAD, 2), 15: ('work_road', ROAD, 2),
    16: ('work_road', ROAD, 2), 17: ('open_town_supply', SITE, 1),
    21: ('maintain_road', ROAD, 1),
}
# Farm workers wanted by seat a; others always keep 8 on farms.
FARM = {15: 3, 16: 3, 17: 1, 18: 5, 19: 6, 20: 8, 21: 7, 22: 8}


def scenario(seed):
    raw = e.scenario_state(e.load_config(e.ROOT / 'scenario-completion.json'))
    raw.update(title='Joined drought: field crew to town stock to meals', seed=seed, turns=25,
               drought_turns=list(DROUGHT), extended=True, civic=True, society=True, colonies=True,
               town_pantry=True, farm_work_orders=True, terrain_overrides={TILE: 'plains'},
               route_disruptions=[{'turn': BREAK, 'edge': ROAD}])
    return e.prepare(raw)


def plan(arm):
    if arm not in ARMS:
        raise ValueError('Unknown joined-drought arm')
    p = deepcopy(PLAN)
    if arm == 'declined':
        p[CREW_ROUND] = ('none', '', 0)
    if arm == 'short':
        # Funded and booked, then left unstaffed for two rounds; cancelled with a refund at round 10.
        p[HARVEST_ROUND] = (CANCEL, FIELD, 0)
    return p


def farm_workers(arm, now, n, effort):
    if arm == 'short' and CREW_ROUND < now < HARVEST_ROUND:
        return 0
    return min(n - effort, FARM.get(now, 8))


def run(seed, arm):
    c = scenario(seed); w = e.start(c); rows = []; p = plan(arm)
    for i in range(c['turns']):
        now = i + 1; ds = {}
        for s in e.SEATS:
            order, target, effort = p.get(now, ('none', '', 0)) if s == 'a' else ('none', '', 0)
            n = w['seats'][s]['workers']
            farm = farm_workers(arm, now, n, effort) if s == 'a' else min(n - effort, 8)
            ds[s] = {'source': 'scripted', 'attempts': [], 'action': dict(
                order=order, target=target, effort=effort, farm=farm, wood=n - farm - effort,
                priority='Authored joined drought chain',
                statement='Scripted proof of one crop through crew, store and meals, not model behavior.')}
        row = e.record(c, w, ds, i); rows.append(row); w = row['after']
    r = e.make_replay(c, {s: 'Authored joined drought' for s in e.SEATS}, rows, 'scripted',
                      {'case': 'joined-drought', 'arm': arm, 'seed': seed})
    e.verify(r)
    return r


if __name__ == '__main__':
    import argparse, json
    from pathlib import Path
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--output-dir', type=Path, required=True)
    a = ap.parse_args(); a.output_dir.mkdir(parents=True, exist_ok=True)
    for seed in SEEDS:
        for arm in ARMS:
            r = run(seed, arm); f = a.output_dir / f'joined-drought-{seed}-{arm}.json'
            e.write(r, f); print(f.name, r['replay_sha256'])
