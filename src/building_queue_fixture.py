"""P05 through the engine: two roads queued at once, one opened and maintained, one cancelled, plus a granary.

Seat a expands to t-06-05 and t-05-04, starts a road to each (rounds 3 and 4), works
the first until it opens, tries to work it again after it opened (refused), cancels
the second while pending, builds a granary, and maintains the first road after it wears.
"""
from pathlib import Path
import engine as e

R1 = 't-06-04@t-06-05'
R2 = 't-05-04@t-06-04'
PLAN = {1: ('expand', 't-06-05', 2), 2: ('expand', 't-05-04', 2), 3: ('build_road', R1, 2), 4: ('build_road', R2, 2),
        5: ('work_road', R1, 2), 6: ('work_road', R1, 2), 7: ('work_road', R1, 2), 8: ('cancel_road', R2, 0),
        9: ('granary', '', 3), 12: ('maintain_road', R1, 1)}


def config(turns=14):
    raw = e.scenario_state(e.load_config(e.ROOT / 'scenario-completion.json'))
    raw.update(title='Two roads, a cancellation and a granary', turns=turns, drought_turns=[], extended=True, civic=True)
    return e.prepare(raw)


def run(turns=14):
    cfg = config(turns)
    world = e.start(cfg)
    rows = []
    for i in range(cfg['turns']):
        ds = {}
        for s in e.SEATS:
            order, target, effort = PLAN.get(i + 1, ('none', '', 0)) if s == 'a' else ('none', '', 0)
            n = world['seats'][s]['workers']
            farm = min(n - effort, 6)
            ds[s] = {'source': 'scripted', 'attempts': [], 'action': dict(
                farm=farm, wood=n - farm - effort, effort=effort, order=order, target=target,
                priority='Authored building queue', statement='Scripted proof of project states, not model behavior.')}
        row = e.record(cfg, world, ds, i)
        rows.append(row)
        world = row['after']
    replay = e.make_replay(cfg, {s: 'Authored building queue' for s in e.SEATS}, rows, 'scripted', {'case': 'queue'})
    e.verify(replay)
    return cfg, replay


if __name__ == '__main__':
    import argparse
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output-dir', type=Path, required=True)
    a = p.parse_args()
    a.output_dir.mkdir(parents=True, exist_ok=True)
    _, r = run()
    f = a.output_dir / 'building-queue.json'
    e.write(r, f)
    print(f.name, r['replay_sha256'])
