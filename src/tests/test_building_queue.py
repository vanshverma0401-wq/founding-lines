import unittest

import civic
import engine as e
from building_queue_fixture import R1, R2, run


def kinds(row, seat='a'):
    return [x['kind'] for x in row['events'] if x.get('seat') == seat]


class BuildingQueue(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cfg, cls.r = run()
        cls.T = cls.r['turns']

    def after(self, turn):
        return self.T[turn - 1]['after']

    def test_pending_completed_and_cancelled_states(self):
        self.assertEqual(sorted(self.after(4)['civic']['projects']), sorted([R1, R2]))
        self.assertEqual(self.after(4)['civic']['roads'], {})
        self.assertEqual([self.after(n)['civic']['projects'].get(R1, {}).get('work_done') for n in (3, 4, 5)], [1, 1, 3])
        self.assertIn('road_completed', kinds(self.T[5]))
        road = self.after(6)['civic']['roads'][R1]
        self.assertEqual((road['condition'], road['completed_turn'], road['endpoints']), ('open', 6, ['t-06-04', 't-06-05']))
        self.assertNotIn(R1, self.after(6)['civic']['projects'])
        self.assertIn('order_deferred', kinds(self.T[6]))
        self.assertEqual(kinds(self.T[7]).count('road_canceled'), 1)
        self.assertEqual(self.after(8)['civic']['projects'], {})
        self.assertNotIn(R2, self.after(14)['civic']['roads'])
        self.assertIn('granary', self.after(9)['seats']['a']['projects'])
        self.assertEqual(self.after(9)['seats']['a']['capacity'] - self.T[8]['before']['seats']['a']['capacity'],
                         self.cfg['rules']['granary_capacity_bonus'])

    def test_materials_are_paid_once_and_cancel_returns_nothing(self):
        r = civic.RULES
        expand = self.cfg['rules']['cost_effort_timber']['expand'][1]
        granary = self.cfg['rules']['cost_effort_timber']['granary'][1]
        self.assertEqual((r['road_start_timber'], r['road_maintenance_timber']), (4, 1))
        expected = {1: expand, 2: expand, 3: r['road_start_timber'], 4: r['road_start_timber'], 9: granary,
                    12: r['road_maintenance_timber']}
        for row in self.T:
            made = sum(x.get('timber', 0) for x in row['events'] if x.get('seat') == 'a' and x['kind'] == 'production')
            spent = row['before']['seats']['a']['timber'] + made - row['after']['seats']['a']['timber']
            self.assertEqual(spent, expected.get(row['turn'], 0), row['turn'])

    def test_road_wears_on_schedule_and_maintenance_restores_it(self):
        upkeep = civic.RULES['road_upkeep_turns']
        worn = [row['turn'] for row in self.T if 'road_worn' in kinds(row)]
        self.assertEqual(worn, [6 + upkeep])
        self.assertEqual([self.after(n)['civic']['roads'][R1]['condition'] for n in range(6, 15)],
                         ['open'] * upkeep + ['worn', 'worn'] + ['open'] * 3)
        self.assertEqual(kinds(self.T[11]).count('road_maintained'), 1)
        self.assertEqual(self.after(12)['civic']['roads'][R1]['maintain_by'], 12 + upkeep)

    def test_other_seats_never_see_the_pending_works(self):
        for row in self.T:
            for s in 'bcd':
                civ = row['observations'][s]['civic']
                self.assertEqual(civ['projects'], {}, (row['turn'], s))
                self.assertNotIn(R1, civ['roads'], (row['turn'], s))
        self.assertIn(R2, self.T[4]['observations']['a']['civic']['projects'])

    def test_exact_restart_from_every_round(self):
        for i in range(1, len(self.T) + 1):
            self.assertEqual(e.digest(e.resume(self.cfg, self.T[:i])), self.T[i - 1]['checkpoint_sha256'], i)


if __name__ == '__main__':
    unittest.main()
