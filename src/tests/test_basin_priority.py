"""A02: upstream priority in a shared basin, its cost downstream, and what recovers.

Paired arms (shared rights vs upstream priority recorded in round 1) under two seeds, one
the default and one held out. A drought on round 5 leaves the basin one water token; the
round-9 harvest is an ordinary season with two.
"""
import json
import unittest

import ecology
import engine as e
import world
from basin_fixture import BASIN, DROUGHT, NORMAL_HARVEST, PLOTS, SEEDS, run

DRY = world.RULES['field_yield_drought_dry']
BONUS = ecology.RULES['irrigation_bonus']


def harvests(row):
    return {x['seat']: x['food'] for x in row['events'] if x['kind'] == 'field_harvested'}


def without_rights(state):
    s = json.loads(json.dumps(state))
    s['ecology']['basins'][BASIN].pop('rights')
    for a in s['ecology']['basins'][BASIN]['allocations'].values():
        a.pop('rights')
    return s


class BasinPriority(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.runs = {(arm, seed): run(arm, seed) for seed in SEEDS for arm in ('share', 'priority')}

    def turns(self, arm, seed):
        return self.runs[arm, seed][1]['turns']

    def test_only_the_upstream_governor_can_claim_priority_and_it_changes_nothing_else(self):
        for seed in SEEDS:
            share, prio = self.turns('share', seed), self.turns('priority', seed)
            first = prio[0]['observations']
            self.assertEqual(first['a']['ecology']['basin']['upstream'], 'a')
            self.assertEqual(first['a']['targets']['water_priority'], [BASIN])
            self.assertEqual((first['c']['targets']['water_priority'], first['c']['targets']['water_share']), ([], []))
            changed, = [x for x in prio[0]['events'] if x['kind'] == 'water_rights_changed']
            self.assertEqual((changed['seat'], changed['basin'], changed['rights'], changed['deltas']), ('a', BASIN, 'priority', {}))
            self.assertEqual(prio[0]['after']['seats'], share[0]['after']['seats'])
            for n in range(DROUGHT - 1):
                self.assertEqual(without_rights(prio[n]['after']), without_rights(share[n]['after']), (seed, n + 1))
                self.assertEqual(prio[n]['after']['ecology']['basins'][BASIN]['rights'], 'priority')

    def test_drought_token_goes_where_the_rules_say(self):
        for (arm, seed), (c, r) in self.runs.items():
            row = r['turns'][DROUGHT - 1]
            basin = row['after']['ecology']['basins'][BASIN]
            self.assertEqual((basin['capacity'], basin['drawn']), (ecology.RULES['drought_capacity'], 1), (arm, seed))
            got = sorted(s for s, a in basin['allocations'].items() if a['approved'] and a['consumed'])
            downstream_first = arm == 'share' and (DROUGHT + seed) % 2 == 1
            winner, loser = ('c', 'a') if downstream_first else ('a', 'c')
            self.assertEqual(got, [winner], (arm, seed))
            self.assertEqual(harvests(row), {winner: DRY + BONUS, loser: DRY}, (arm, seed))
            # The loser can see from its own view why its field went dry.
            seen = r['turns'][DROUGHT]['observations'][loser]['ecology']['own_last_allocation']
            self.assertEqual((seen['field'], seen['approved'], seen['consumed'], seen['rights']),
                             ('field-' + PLOTS[loser], False, False, arm), (arm, seed))
            for s in 'bd':
                self.assertNotEqual(r['turns'][DROUGHT]['observations'][s]['ecology']['basin']['id'], BASIN)
        # Shared rights favour upstream with one seed and downstream with the other; priority never moves.
        self.assertEqual({seed: (DROUGHT + seed) % 2 for seed in SEEDS}, {SEEDS[0]: 0, SEEDS[1]: 1})

    def test_downstream_cost_is_the_upstream_gain_and_the_stock_gap_persists(self):
        same, held = SEEDS
        share, prio = self.turns('share', same), self.turns('priority', same)
        for n in range(len(share)):   # where shared order already favours upstream, priority changes no outcome
            self.assertEqual(without_rights(share[n]['after']), without_rights(prio[n]['after']), n + 1)
        share, prio = self.turns('share', held), self.turns('priority', held)
        s5, p5 = harvests(share[DROUGHT - 1]), harvests(prio[DROUGHT - 1])
        self.assertEqual((p5['c'] - s5['c'], p5['a'] - s5['a']), (-BONUS, BONUS))
        self.assertEqual(sum(p5.values()), sum(s5.values()))
        # An ordinary season gives both seats water in every arm and seed: yields and soil recover.
        for (arm, seed), (c, r) in self.runs.items():
            row = r['turns'][NORMAL_HARVEST - 1]
            self.assertEqual(harvests(row), {'a': world.RULES['field_yield_normal'] + BONUS, 'c': world.RULES['field_yield_normal'] + BONUS}, (arm, seed))
            soil = row['after']['ecology']['fields']
            self.assertEqual({soil['field-' + PLOTS[s]]['fertility'] for s in PLOTS}, {ecology.RULES['fertility_max'] - 2}, (arm, seed))
        # The drought-round loss is not made good: c's stock stays below, and a's above, the shared arm.
        for n in range(DROUGHT - 1, NORMAL_HARVEST):
            gap = {s: prio[n]['after']['seats'][s]['food'] - share[n]['after']['seats'][s]['food'] for s in PLOTS}
            self.assertLess(gap['c'], 0, n + 1)
            self.assertGreater(gap['a'], 0, n + 1)

    def test_exact_restart_before_the_drought_harvest(self):
        for (arm, seed), (c, r) in self.runs.items():
            cut = DROUGHT - 1
            w = e.resume(c, json.loads(json.dumps(r['turns'][:cut])))
            self.assertEqual(w, r['turns'][cut]['before'], (arm, seed))
            for row in r['turns'][cut:]:
                out = e.record(c, w, row['decisions'], row['turn'] - 1)
                self.assertEqual(out, row, (arm, seed))
                w = out['after']


if __name__ == '__main__':
    unittest.main()
