"""P02/P04/P10 joined case: one tagged crop from a paid crew through town stock to drought meals."""
import json
import unittest

import engine
import farm_work_orders as crew
from joined_drought_fixture import ARMS, BREAK, CREW_ROUND, HARVEST_ROUND, run
from orders import interpret, OrderTargetError
from town_pantry_fixture import FIELD, ROAD, SEEDS, SITE

# Contract and store events are private to the commissioning seat.
PRIVATE = ('field_crew_commissioned', 'field_tended', 'field_crew_paused', 'field_crew_closed',
           'town_pantry_opened', 'town_pantry_stocked', 'town_pantry_deferred',
           'town_pantry_dispatched', 'town_pantry_supply_blocked')
# world.py emits harvest and field deferrals as public map events (no private_to); this is
# existing engine behaviour, recorded here rather than changed.
PUBLIC_FIELD = ('field_harvested', 'field_deferred')
CHAIN = PRIVATE + PUBLIC_FIELD


def at(r, n):
    return r['turns'][n - 1]


def events(r, kind, seat='a'):
    return [(t['turn'], x) for t in r['turns'] for x in t['events'] if x['kind'] == kind and x['seat'] == seat]


def meal(r, n):
    return next(x for x in at(r, n)['events'] if x['seat'] == 'a' and x['kind'] == 'meals')


class JoinedDroughtChain(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.runs = {seed: {arm: run(seed, arm) for arm in ARMS} for seed in SEEDS}

    def test_arms_share_history_and_the_crew_offer_is_visible_in_every_arm(self):
        for seed, c in self.runs.items():
            with self.subTest(seed=seed):
                self.assertEqual(c['crew']['turns'][:CREW_ROUND - 1], c['declined']['turns'][:CREW_ROUND - 1])
                self.assertEqual(c['crew']['turns'][:CREW_ROUND], c['short']['turns'][:CREW_ROUND])
                for arm, r in c.items():
                    o = at(r, CREW_ROUND)['observations']['a']
                    self.assertIn(FIELD, o['targets'][crew.START], arm)
                    self.assertEqual(o['farm_work_orders']['commission_terms'][FIELD]['food_to_book'], 2)

    def test_crew_arm_carries_one_tagged_crop_from_work_to_meals(self):
        for seed, c in self.runs.items():
            r = c['crew']
            with self.subTest(seed=seed):
                (n, booked), = events(r, 'field_crew_commissioned')
                self.assertEqual((n, booked['field'], booked['deltas']), (CREW_ROUND, FIELD, {'food': -2, 'crew_food': 2}))
                self.assertEqual([(n, x['deltas']) for n, x in events(r, 'field_tended')],
                                 [(8, {'crew_food': -1}), (9, {'crew_food': -1})])
                (n, closed), = events(r, 'field_crew_closed')
                self.assertEqual((n, closed['reason'], closed['food_returned']), (9, 'mature', 0))
                (n, harvest), = events(r, 'field_harvested')
                self.assertEqual((n, harvest['field'], harvest['food']), (HARVEST_ROUND, FIELD, 8))
                (n, stocked), = events(r, 'town_pantry_stocked')
                self.assertEqual((n, stocked['field'], stocked['cycle'], stocked['deltas']),
                                 (12, FIELD, 1, {'food': -4, 'pantry_food': 4}))
                claims = r['turns'][-1]['after']['town_pantry']['harvest_claims']
                self.assertEqual(claims, {FIELD + ':1': {'site': SITE, 'seat': 'a', 'turn': 12}})
                self.assertEqual([(n, x['route'], x['deltas']) for n, x in events(r, 'town_pantry_dispatched')],
                                 [(18, [ROAD], {'pantry_food': -2, 'public_food': 2}),
                                  (21, [ROAD], {'pantry_food': -2, 'public_food': 2})])
                self.assertEqual([(n, x['reason']) for n, x in events(r, 'town_pantry_supply_blocked')],
                                 [(BREAK, 'no_current_road'), (BREAK + 1, 'no_current_road')])
                self.assertTrue(events(r, 'road_maintained'))

    def test_declined_and_short_arms_end_with_labelled_reasons(self):
        for seed, c in self.runs.items():
            declined, short = c['declined'], c['short']
            with self.subTest(seed=seed):
                self.assertFalse(events(declined, 'field_crew_commissioned'))
                (n, deferred), = events(declined, 'field_deferred')
                self.assertEqual(n, HARVEST_ROUND)
                self.assertIn('not available', deferred['reason'])
                self.assertEqual(at(declined, HARVEST_ROUND)['before']['fields'][FIELD]['progress'], 0)
                self.assertEqual([x['kind'] for _, x in events(short, 'field_crew_paused')], ['field_crew_paused'] * 2)
                for n in (8, 9):
                    row = at(short, n)
                    self.assertEqual(row['before']['farm_work_orders'], row['after']['farm_work_orders'])
                    self.assertEqual(row['before']['fields'][FIELD], row['after']['fields'][FIELD])
                (n, closed), = events(short, 'field_crew_closed')
                self.assertEqual((n, closed['reason'], closed['deltas']), (HARVEST_ROUND, 'cancelled', {'food': 2, 'crew_food': -2}))
                for r in (declined, short):
                    self.assertFalse(events(r, 'field_harvested'))
                    self.assertEqual([x['reason'] for _, x in events(r, 'town_pantry_deferred')], ['town_order_unavailable'])
                    self.assertFalse(r['turns'][-1]['after']['town_pantry']['harvest_claims'])
                    self.assertFalse(events(r, 'town_pantry_dispatched'))

    def test_drought_meals_differ_only_by_the_delivered_crop(self):
        for seed, c in self.runs.items():
            with self.subTest(seed=seed):
                for n in (18, 21):
                    fed, unfed = meal(c['crew'], n), meal(c['declined'], n)
                    self.assertEqual((fed['public_food'], unfed['public_food']), (2, 0))
                    self.assertEqual(unfed['unfed'] - fed['unfed'], 2)
                for n in (BREAK, BREAK + 1):
                    self.assertEqual(meal(c['crew'], n)['public_food'], 0)

    def test_rations_and_town_stock_are_conserved_every_round(self):
        for seed, c in self.runs.items():
            for arm, r in c.items():
                with self.subTest(seed=seed, arm=arm):
                    booked = sum(x.get('deltas', {}).get('crew_food', 0) for t in r['turns'] for x in t['events'] if x['seat'] == 'a')
                    self.assertEqual(booked, 0)
                    for row in r['turns'][HARVEST_ROUND:]:
                        p = row['after']['town_pantry']['pantries'][SITE]
                        prior = row['before']['town_pantry']['pantries'].get(SITE, {'stock': 0})
                        moved = sum(x.get('deltas', {}).get('pantry_food', 0) for x in row['events'])
                        self.assertEqual(p['stock'], prior['stock'] + moved)
                        self.assertEqual(p['received'] - p['dispatched'], p['stock'])
                    self.assertEqual(p['stock'], 0)

    def test_exact_restart_immediately_before_harvest(self):
        for seed, c in self.runs.items():
            for arm, r in c.items():
                with self.subTest(seed=seed, arm=arm):
                    cfg = engine.prepare(r['scenario'])
                    prefix = json.loads(json.dumps(r['turns'][:HARVEST_ROUND - 1]))
                    w = engine.resume(cfg, prefix)
                    self.assertEqual(w, at(r, HARVEST_ROUND)['before'])
                    for row in r['turns'][HARVEST_ROUND - 1:]:
                        out = engine.record(cfg, w, row['decisions'], row['turn'] - 1)
                        self.assertEqual(out, row)
                        w = out['after']
                    self.assertTrue(engine.verify(json.loads(json.dumps(r, sort_keys=True))))

    def test_outsider_seats_never_see_or_order_the_private_chain(self):
        for seed, c in self.runs.items():
            for arm, r in c.items():
                with self.subTest(seed=seed, arm=arm):
                    for row in r['turns']:
                        for other in 'bcd':
                            o = row['observations'][other]
                            self.assertIsNone(o['farm_work_orders']['active'])
                            self.assertNotIn(FIELD, o['farm_work_orders']['commission_terms'])
                            self.assertEqual(o['town_pantry']['pantries'], {})
                            self.assertFalse(any(FIELD in str(v) or SITE in str(v) for v in o['targets'].values()))
                        for x in row['events']:
                            if x['kind'] in PRIVATE:
                                self.assertEqual((x['seat'], x['private_to']), ('a', ['a']))
                            elif x['kind'] in PUBLIC_FIELD:
                                self.assertEqual((x['seat'], 'private_to' in x), ('a', False))
                    order = dict(at(r, CREW_ROUND)['decisions']['c']['action'], order=crew.START, target=FIELD)
                    with self.assertRaises(OrderTargetError):
                        interpret(order, at(r, CREW_ROUND)['observations']['c'])


if __name__ == '__main__':
    unittest.main()
