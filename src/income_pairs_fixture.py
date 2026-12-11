"""A11 income pairs: a low- and a high-savings household in each of two towns, through an interruption and taxes.

Each town starts with one buffered household (hearth, 3 savings credits) and one low household
(river, 1 credit). Town a gives its river household a tuition grant (round 1) so it can train as a
grower (rounds 2-4); its hearth household pays its own way into a craftworker course (rounds 5-7).
Town c trains only its hearth household as a grower (rounds 1-3); c's river household is turned
away (round 4) and never receives the grant c could still have given. Wages come from each town's
finite wage fund.
  baseline     no shock
  interrupted  both towns put every worker on timber in round 11, so no food is grown that round
  taxed        both towns set public dues of 2 tokens from round 9 (ordered in round 8)
Levy arms switch on the opt-in household levy (household_levy.py), collected in rounds 3, 7, 11 and 15:
  levied              c orders 25% in round 5 (first collected in round 7) and 50% in round 7, a collection
                      round, so 50% applies from round 11; c repeats 50% in round 9, which is not listed and
                      is deferred. a orders 50% in round 8 (collected in round 11) and 0% in round 12, so a
                      collects nothing in round 15
  levied_interrupted  levied plus the interruption: no food is grown in round 11, a collection round
  levy_idle           the levy is switched on but no town sets a rate
Rounds 1-10 of interrupted and rounds 1-7 of taxed are the same as baseline. Scripted orders only.
"""
from pathlib import Path

import engine as e

ARMS = ('baseline', 'interrupted', 'taxed', 'levied', 'levied_interrupted', 'levy_idle')
LEVY_ARMS = ('levied', 'levied_interrupted', 'levy_idle')
TAX, INTERRUPT = 8, 11
LEVY_ORDERS = {5: {'c': 'levy-25'}, 7: {'c': 'levy-50'}, 8: {'a': 'levy-50'}, 9: {'c': 'levy-50'}, 12: {'a': 'levy-0'}}
HIGH, LOW = {'a': 'a-hearth', 'c': 'c-hearth'}, {'a': 'a-river', 'c': 'c-river'}


def plans(arm):
    plan = {1: {'a': ('tuition_grant', 'a-river', 0), 'c': ('apprentice', 'c-hearth@grower', 2)},
            2: {'a': ('apprentice', 'a-river@grower', 2), 'c': ('train_apprentice', 'c-hearth', 2)},
            3: {'a': ('train_apprentice', 'a-river', 2), 'c': ('train_apprentice', 'c-hearth', 2)},
            4: {'a': ('train_apprentice', 'a-river', 2), 'c': ('apprentice', 'c-river@grower', 2)},
            5: {'a': ('apprentice', 'a-hearth@craftworker', 2)},
            6: {'a': ('train_apprentice', 'a-hearth', 2)},
            7: {'a': ('train_apprentice', 'a-hearth', 2)}}
    if arm == 'taxed':
        plan[TAX] = {s: ('set_public_dues', 'dues-2', 0) for s in 'ac'}
    if arm in ('levied', 'levied_interrupted'):
        for n, orders in LEVY_ORDERS.items():
            for s, rate in orders.items():
                if s in plan.get(n, {}):
                    raise ValueError('A levy order would replace a scripted household order')
                plan.setdefault(n, {})[s] = ('set_household_levy', rate, 0)
    return plan


def config(turns=18, levy=None):
    data = e.scenario_state(e.load_config(e.ROOT / 'scenario-completion.json'))
    data.update(title='Riven Vale • Income pairs', turns=turns, drought_turns=[], extended=True,
                society=True, mobility=True, market=True, revenue=True)
    if levy is not None:
        data['household_levy'] = levy
    return e.prepare(data)


def run(arm, resume_at=None):
    if arm not in ARMS:
        raise ValueError('Unknown income pairs arm')
    cfg = config(levy=True if arm in LEVY_ARMS else None)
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
            farm = 0 if arm in ('interrupted', 'levied_interrupted') and i + 1 == INTERRUPT and s in 'ac' else min(8, n - effort)
            ds[s] = {'source': 'scripted', 'attempts': [], 'action': dict(
                order=order, target=target, effort=effort, farm=farm, wood=n - farm - effort,
                priority='Authored income pairs', statement='Scripted proof of household mobility rules, not model behavior.')}
        row = e.record(cfg, world, ds, i)
        rows.append(row)
        world = row['after']
    replay = e.make_replay(cfg, {s: 'Authored income pairs' for s in e.SEATS}, rows, 'scripted', {'case': arm})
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
        f = a.output_dir / f'income-pairs-{arm}.json'
        e.write(r, f)
        print(f.name, r['replay_sha256'])
