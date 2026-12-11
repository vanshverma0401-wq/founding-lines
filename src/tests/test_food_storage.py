"""P04: storage overflow and spoilage, with and without a granary, through two poor harvests."""
import json
import unittest

import engine as e
import world

DROUGHT = (5, 8)
TURNS = 12


def run(granary):
    raw = e.scenario_state(e.load_config())
    raw.update(extended=True, turns=TURNS, drought_turns=list(DROUGHT))
    c = e.prepare(raw); w = e.start(c); rows = []
    for i in range(TURNS):
        ds = {}
        for s, o in w['seats'].items():
            order, effort = ('granary', 3) if granary and s == 'a' and i == 0 else ('none', 0)
            free = o['workers'] - effort; farm = max(0, free - 1)
            ds[s] = {'source': 'scripted', 'attempts': [], 'action': dict(
                farm=farm, wood=free - farm, effort=effort, order=order, target='',
                priority='Authored storage check', statement='Not a model choice.')}
        t = e.record(c, w, ds, i); rows.append(t); w = t['after']
    r = e.make_replay(c, {s: 'Authored storage check' for s in e.SEATS}, rows, 'scripted', {'granary': granary})
    e.verify(r)
    return c, r


def a_events(t):
    return [x for x in t['events'] if x['seat'] == 'a']


def lost(r, kind):
    return sum(x['food_lost'] for t in r['turns'] for x in a_events(t) if x['kind'] == kind)


class FoodStorage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.runs = {g: run(g) for g in (False, True)}

    def test_overflow_then_spoilage_follow_the_rules_every_round(self):
        floor = world.RULES['field_spoilage_floor']
        for granary, (c, r) in self.runs.items():
            for t in r['turns']:
                with self.subTest(granary=granary, round=t['turn']):
                    seat = t['after']['seats']['a']
                    rate = 20 if 'granary' in seat['projects'] else 7
                    food = t['before']['seats']['a']['food']; seen = []
                    for x in a_events(t):
                        if x['kind'] == 'production': food += x['food']
                        if x['kind'] == 'meals': food -= x['food']
                        if x['kind'] == 'overflow':
                            self.assertEqual(x['food_lost'], food - seat['capacity'])
                            food -= x['food_lost']
                        if x['kind'] == 'spoilage':
                            self.assertEqual(x['food_lost'], max(0, food - floor) // rate)
                        food += x.get('deltas', {}).get('food', 0)
                        seen.append(x['kind'])
                    self.assertEqual(food, seat['food'])
                    self.assertLessEqual(seat['food'], seat['capacity'])
                    self.assertEqual(seen[-1], 'spoilage')   # the last food step of every round here

    def test_granary_keeps_more_stock_through_both_poor_harvests(self):
        (_, plain), (_, kept) = self.runs[False], self.runs[True]
        self.assertEqual([t['after']['seats']['a']['capacity'] for t in (plain['turns'][0], kept['turns'][0])], [42, 62])
        for n in DROUGHT:
            with self.subTest(round=n):
                self.assertEqual([r['turns'][n - 1]['observations']['a']['harvest'] for r in (plain, kept)], [1, 1])
                self.assertEqual([r['turns'][n - 1]['after']['seats']['a']['food'] for r in (plain, kept)], [32, 55])
                for r in (plain, kept):
                    self.assertEqual([x['unfed'] for x in a_events(r['turns'][n - 1]) if x['kind'] == 'meals'], [0])
                    # The seat's own next-round view reports the stock it actually kept.
                    self.assertEqual(r['turns'][n]['observations']['a']['own']['food'], r['turns'][n - 1]['after']['seats']['a']['food'])
        self.assertEqual((lost(plain, 'spoilage'), lost(kept, 'spoilage')), (46, 23))
        self.assertEqual((lost(plain, 'overflow'), lost(kept, 'overflow')), (104, 96))
        for s in 'bcd':   # other seats are untouched by seat a's granary
            self.assertEqual([t['after']['seats'][s] for t in plain['turns']], [t['after']['seats'][s] for t in kept['turns']])

    def test_spoilage_rule_at_its_boundaries(self):
        # Food values where the floor (12) and the rate (7, or 20 with a granary) each change the loss.
        cases = [(12, False, 0), (18, False, 0), (19, False, 1), (25, False, 1), (26, False, 2),
                 (31, True, 0), (32, True, 1), (51, True, 1), (52, True, 2)]
        for food, granary, loss in cases:
            with self.subTest(food=food, granary=granary):
                out = {'seats': {'a': {'food': food, 'projects': ['granary'] if granary else []}}}; got = []
                world.spoilage(out, 'a', lambda kind, s, text, **kw: got.append((kind, kw)))
                self.assertEqual(out['seats']['a']['food'], food - loss)
                self.assertEqual(got, [('spoilage', {'food_lost': loss, 'deltas': {'food': -loss}})] if loss else [])

    def test_exact_restart_before_the_second_poor_harvest(self):
        for granary, (c, r) in self.runs.items():
            with self.subTest(granary=granary):
                cut = DROUGHT[1] - 1
                w = e.resume(c, json.loads(json.dumps(r['turns'][:cut])))
                self.assertEqual(w, r['turns'][cut]['before'])
                for row in r['turns'][cut:]:
                    out = e.record(c, w, row['decisions'], row['turn'] - 1)
                    self.assertEqual(out, row)
                    w = out['after']


if __name__ == '__main__':
    unittest.main()
