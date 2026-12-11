"""P12: the same workshop shock and delayed timber freight, with and without a drought."""
import json
import unittest

import engine
from infrastructure import YARD_COST
from yard_repair_fixture import run

DROUGHT = tuple(range(19, 27))
REPAIR = 25          # round the yard repair is booked (or refused)
INDUSTRY = ('service_fault', 'service_off', 'service_on', 'service_paid', 'mill_produced', 'goods_crafted',
            'workshop_on', 'workshop_off', 'service_yard_repair_denied', 'service_yard_repair_started',
            'service_yard_repair_completed', 'freight_delivered', 'workshop_freight_admitted')


def b_events(r, n, kinds=None):
    return [x for x in r['turns'][n - 1]['events'] if x['seat'] == 'b' and (kinds is None or x['kind'] in kinds)]


def meals(r, n):
    return b_events(r, n, ('meals',))[0]


class YardRepairUnderDrought(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.runs = {(arm, dry): run(arm, DROUGHT if dry else ())
                    for arm in ('repair', 'refuse-repair') for dry in (False, True)}

    def test_drought_does_not_move_the_shock_freight_or_repair(self):
        for arm in ('repair', 'refuse-repair'):
            wet, dry = self.runs[(arm, False)], self.runs[(arm, True)]
            with self.subTest(arm=arm):
                for n in range(18, 29):
                    self.assertEqual(sorted(x['kind'] for x in b_events(wet, n, INDUSTRY)),
                                     sorted(x['kind'] for x in b_events(dry, n, INDUSTRY)), n)
        dry = self.runs[('repair', True)]
        self.assertEqual([n for n in range(1, 29) if b_events(dry, n, ('service_yard_repair_completed',))], [26])
        self.assertEqual([n for n in range(1, 29) if b_events(dry, n, ('mill_produced',))], [20, 21, 26])

    def test_repair_labour_costs_meals_only_in_the_drought(self):
        for dry in (False, True):
            fix, hold = self.runs[('repair', dry)], self.runs[('refuse-repair', dry)]
            with self.subTest(drought=dry):
                self.assertEqual(fix['turns'][:REPAIR - 1], hold['turns'][:REPAIR - 1])
                a, b = (r['turns'][REPAIR - 1]['decisions']['b']['action'] for r in (fix, hold))
                self.assertEqual((a['effort'], b['effort']), (YARD_COST['effort'], 0))
                self.assertEqual(b['farm'] - a['farm'], YARD_COST['effort'])
        for n in range(18, 29):
            for arm in ('repair', 'refuse-repair'):
                self.assertEqual(meals(self.runs[(arm, False)], n)['unfed'], 0)
        fix, hold = self.runs[('repair', True)], self.runs[('refuse-repair', True)]
        grown = [b_events(r, REPAIR, ('production',))[0]['food'] for r in (fix, hold)]
        self.assertEqual(grown, [13, 16])
        self.assertEqual([meals(r, REPAIR)['unfed'] for r in (fix, hold)], [6, 3])
        self.assertEqual([meals(r, REPAIR + 1)['unfed'] for r in (fix, hold)], [4, 4])

    def test_both_drought_arms_recover_to_the_same_settlement(self):
        fix, hold = self.runs[('repair', True)], self.runs[('refuse-repair', True)]
        for n in (27, 28):
            x, y = (r['turns'][n - 1]['after']['seats']['b'] for r in (fix, hold))
            self.assertEqual({k: x[k] for k in ('food', 'workers', 'population')},
                             {k: y[k] for k in ('food', 'workers', 'population')}, n)
            self.assertEqual([meals(r, n)['unfed'] for r in (fix, hold)], [0, 0])
        self.assertEqual(fix['turns'][26]['after']['seats']['b']['food'], 19)
        self.assertTrue(b_events(fix, 26, ('mill_produced',)))
        self.assertFalse(any(b_events(hold, n, ('mill_produced',)) for n in range(22, 29)))

    def test_exact_restart_just_before_the_repair_choice(self):
        for arm in ('repair', 'refuse-repair'):
            r = self.runs[(arm, True)]
            with self.subTest(arm=arm):
                c = engine.prepare(r['scenario'])
                self.assertEqual(c['drought_turns'], list(DROUGHT))
                w = engine.resume(c, json.loads(json.dumps(r['turns'][:REPAIR - 1])))
                self.assertEqual(w, r['turns'][REPAIR - 1]['before'])
                for row in r['turns'][REPAIR - 1:]:
                    out = engine.record(c, w, row['decisions'], row['turn'] - 1)
                    self.assertEqual(out, row)
                    w = out['after']
                self.assertTrue(engine.verify(json.loads(json.dumps(r, sort_keys=True))))


if __name__ == '__main__':
    unittest.main()
