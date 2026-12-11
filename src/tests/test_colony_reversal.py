import unittest

import engine as e
from colony_reversal_fixture import COHORT, SITE, STARVE_FROM, run


def seat_events(row, kind, seat='a'):
    return [x for x in row['events'] if x.get('seat') == seat and x['kind'] == kind]


def town(world, tid):
    return next(x for x in world['settlements'] if x['id'] == tid)


class ColonyReversal(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cfg, cls.starved = run('starved')
        _, cls.fed = run('fed')

    def test_shared_history_through_founding(self):
        for a, b in zip(self.fed['turns'][:STARVE_FROM - 1], self.starved['turns'][:STARVE_FROM - 1]):
            self.assertEqual(a['checkpoint_sha256'], b['checkpoint_sha256'])
        founded = seat_events(self.starved['turns'][4], 'colony_founded')
        self.assertEqual([(x['settlement'], x['relocated']) for x in founded], [(SITE, 3)])
        self.assertEqual(self.starved['turns'][4]['after']['settlement_development']['colonies'][SITE]['population'], 3)

    def test_fed_colony_never_reverses(self):
        for row in self.fed['turns']:
            self.assertEqual(seat_events(row, 'household_departure'), [])
            self.assertEqual(seat_events(row, 'colony_population_adjusted'), [])
            if row['turn'] >= 5:
                self.assertEqual(row['after']['settlement_development']['colonies'][SITE]['population'], 3)

    def test_home_empties_before_the_colony_gives_back(self):
        reversals = []
        for row in self.starved['turns'][STARVE_FROM - 1:]:
            before, after = row['before'], row['after']
            colony_before = before['settlement_development']['colonies'][SITE]['population']
            cohort_after = after['society']['a']['cohorts'][COHORT]['population']
            colony_after = after['settlement_development']['colonies'][SITE]['population']
            adjusted = seat_events(row, 'colony_population_adjusted')
            if cohort_after >= colony_before:
                self.assertEqual(adjusted, [], row['turn'])
                self.assertEqual(colony_after, colony_before, row['turn'])
            else:
                deficit = colony_before - cohort_after
                self.assertEqual([(x['settlement'], x['location_delta']) for x in adjusted], [(SITE, -deficit)])
                self.assertEqual(colony_after, cohort_after)
                reversals.append(row['turn'])
            self.assertLessEqual(colony_after, cohort_after)
            self.assertEqual(town(after, SITE)['population'], colony_after)
        self.assertEqual(reversals, [21])
        last = self.starved['turns'][-1]['after']
        self.assertEqual(last['society']['a']['cohorts'][COHORT]['population'], 2)
        self.assertEqual(last['settlement_development']['colonies'][SITE]['population'], 2)

    def test_reversal_moves_no_one_twice(self):
        for row in self.starved['turns']:
            before, after = row['before']['seats']['a'], row['after']['seats']['a']
            left = len(seat_events(row, 'household_departure'))
            arrived = len(seat_events(row, 'household_arrival'))
            self.assertEqual(after['population'] - before['population'], arrived - left, row['turn'])
            colonies = sum(x['population'] for x in row['after']['settlement_development']['colonies'].values() if x['seat'] == 'a')
            self.assertEqual(town(row['after'], 'home-a')['population'] + colonies, after['population'], row['turn'])
            for x in seat_events(row, 'colony_population_adjusted'):
                self.assertEqual(x['deltas'], {})
        self.assertGreater(sum(len(seat_events(r, 'household_departure')) for r in self.starved['turns']), 5)

    def test_exact_restart_before_reversal(self):
        rows = self.starved['turns']
        self.assertEqual(e.resume(self.cfg, rows[:19]), rows[18]['after'])
        self.assertEqual(e.resume(self.cfg, rows), rows[-1]['after'])


if __name__ == '__main__':
    unittest.main()
