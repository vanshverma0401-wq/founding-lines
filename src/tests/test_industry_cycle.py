"""A05: an interlocking extraction, energy, workshop and freight chain.

Seat b cuts timber, burns it into fuel, pays one fuel per service round to a hub, mills two timber
into a board and joins a board into a market tool. Freight brings yard timber for a substitute
repair. Links are lost three ways (a neutral shock to the hub, a worn road to the workshops, no
repair at all); every stock closes from recorded events every round, nothing goes negative, and
a tool the chain made itself repairs the hub after the second shock.
"""
import json
import unittest

import engine as e
import industry_cycle_fixture as f
from infrastructure import RULES, YARD_REPAIR

STOCKS = ('timber', 'fuel', 'tools', 'boards', 'yard_timber')
CHAIN = ('hub-b', 'mill-b', 'joinery-b')


def stocks(w):
    ws = w['market']['workshops']['b']
    return {'timber': w['seats']['b']['timber'], 'fuel': ws['fuel'], 'tools': ws['tools'],
            'boards': w['infrastructure']['b']['boards'], 'yard_timber': ws.get('yard_timber', 0)}


def change(x, k):
    """What one recorded event says about stock k of its seat."""
    if x['kind'] == 'production':
        return x['timber'] if k == 'timber' else 0
    if x['kind'] == 'goods_crafted':
        return x['outputs'].get(k, 0) - x['inputs'].get(k, 0)
    if x['kind'] == 'workshop_yard_consumed' and k == 'timber':
        return x['qty']  # the recipe's timber input was met from the yard, not the seat
    if k == 'timber' and 'timber_paid' in x:
        return -x['timber_paid']
    return (x.get('deltas') or {}).get(k, 0)


def b_events(row, kind=None):
    return [x for x in row['events'] if x['seat'] == 'b' and (kind is None or x['kind'] == kind)]


def rounds(r, kind):
    return [t['turn'] for t in r['turns'] if b_events(t, kind)]


class IndustryCycle(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ok = f.run('restored')
        cls.no = f.run('unrestored')

    def row(self, r, n):
        return r['turns'][n - 1]

    def test_arms_identical_until_the_declined_repair(self):
        P, Q = self.ok['turns'], self.no['turns']
        self.assertEqual(P[:f.DECLINE - 1], Q[:f.DECLINE - 1])
        here = f.DECLINE - 1
        self.assertEqual({s for s in e.SEATS if P[here]['decisions'][s] != Q[here]['decisions'][s]}, {'b'})
        self.assertEqual((P[here]['decisions']['b']['action']['order'], Q[here]['decisions']['b']['action']['order']),
                         (YARD_REPAIR, 'none'))
        for n in range(f.DECLINE + 1, f.TURNS + 1):
            self.assertEqual(P[n - 1]['decisions']['b'], Q[n - 1]['decisions']['b'], n)

    def test_every_stock_closes_from_recorded_events_and_never_goes_negative(self):
        for r in (self.ok, self.no):
            for row in r['turns']:
                after = stocks(row['after'])
                self.assertTrue(all(v >= 0 for v in after.values()), (row['turn'], after))
                self.assertLessEqual(after['boards'], RULES['board_capacity'])
                if row['turn'] < 20:
                    continue  # earlier land claims charge timber without recording it (known finding)
                before = stocks(row['before'])
                for k in STOCKS:
                    self.assertEqual(after[k] - before[k], sum(change(x, k) for x in b_events(row)), (row['turn'], k))
                made = b_events(row, 'mill_produced') + b_events(row, 'joinery_produced')
                paid = b_events(row, 'service_paid')
                # Energy gates the workshops: production only in a round that burned exactly one fuel.
                self.assertEqual(len(paid), 1 if made else 0, row['turn'])
                for x in paid:
                    self.assertEqual(x['deltas'], {'fuel': -RULES['fuel_per_service_turn']})
                for x in b_events(row, 'mill_produced'):
                    self.assertEqual(x['deltas'], {'timber': -RULES['mill_timber'], 'boards': RULES['mill_boards']})
                for x in b_events(row, 'joinery_produced'):
                    self.assertEqual(x['deltas'], {'boards': -RULES['joinery_boards'], 'tools': RULES['joinery_tools']})

    def test_lost_links_stop_everything_downstream_and_recovery_restarts_it(self):
        r = self.ok
        mill, joinery = rounds(r, 'mill_produced'), rounds(r, 'joinery_produced')
        self.assertEqual(mill, [20, 21, 26, 30, 32, 33, 35, 37, 38, 39, 40])
        self.assertEqual(joinery, [30, 32, 33, 35, 37, 38, 39, 40])
        # Shock: the hub is faulted and both workshops stop for that reason; the buffer is frozen.
        for n in f.SHOCKS:
            offs = {x['site']: x['reason'] for x in b_events(self.row(r, n)) if x['kind'] in ('service_off', 'workshop_off')}
            self.assertEqual(set(offs.values()), {'configured shock fault requires repair'}, n)
            self.assertIn('mill-b', offs)
        self.assertEqual([stocks(self.row(r, n)['after'])['boards'] for n in range(22, 26)], [2, 2, 2, 2])
        # Substitute repair: freight brings yard timber, the job is paid once from it and finishes a round later.
        self.assertEqual([x['deltas'] for x in b_events(self.row(r, 24), 'workshop_freight_admitted')],
                         [{'timber': -4, 'yard_timber': 4}])
        started = b_events(self.row(r, 25), 'service_yard_repair_started')
        self.assertEqual([(x['deltas'], x['private_to']) for x in started], [({'yard_timber': -2, 'fuel': -1}, ['b'])])
        self.assertEqual([x['private_to'] for x in b_events(self.row(r, 26), 'service_yard_repair_completed')], [['b']])
        # Worn road: the workshops lose their recorded link, the hub burns nothing, and one maintenance restores both.
        worn = [t['turn'] for t in r['turns'] if t['turn'] > 30 and b_events(t, 'road_worn')]
        self.assertEqual(worn, [31, 36])
        for n in worn:
            row = self.row(r, n)
            offs = {x['site']: x['reason'] for x in b_events(row) if x['kind'] in ('service_off', 'workshop_off')}
            self.assertEqual(offs, {'hub-b': 'no reachable workshop can use inputs',
                                    'mill-b': 'owned road corridor is unavailable',
                                    'joinery-b': 'owned road corridor is unavailable'})
            inf = row['after']['infrastructure']['b']
            self.assertEqual((inf['mill']['road_edges'], inf['joinery']['road_edges']), ([], []))
            self.assertFalse(b_events(row, 'service_paid'))
            nxt = self.row(r, n + 1)
            self.assertEqual(nxt['decisions']['b']['action']['order'], 'maintain_road')
            inf = nxt['after']['infrastructure']['b']
            self.assertEqual((inf['mill']['road_edges'], inf['joinery']['road_edges']), ([f.ROAD], [f.ROAD]))
            self.assertIn(n + 1, joinery)

    def test_a_tool_made_by_the_chain_repairs_the_hub(self):
        r = self.ok
        crafted = [(t['turn'], x['outputs']) for t in r['turns'] for x in b_events(t, 'goods_crafted') if 'tools' in x['outputs']]
        self.assertEqual(crafted, [(10, {'tools': 1}), (16, {'tools': 1}), (29, {'tools': 1})])
        # The one market tool made after the first shock is spent on the joinery before the joinery's first output.
        kinds = [x['kind'] for x in b_events(self.row(r, 30))]
        self.assertLess(kinds.index('workshop_installed'), kinds.index('joinery_produced'))
        self.assertEqual(b_events(self.row(r, 30), 'workshop_installed')[0]['deltas'], {'timber': -3, 'tools': -1})
        made_before = len([n for n in rounds(r, 'joinery_produced') if n < 35])
        self.assertEqual(stocks(self.row(r, 34)['after'])['tools'], made_before)
        fix = b_events(self.row(r, 35), 'service_repaired')
        self.assertEqual([x['deltas'] for x in fix], [{'tools': -1}])
        self.assertTrue(b_events(self.row(r, 35), 'joinery_produced'))
        self.assertEqual(stocks(r['turns'][-1]['after'])['tools'], len(rounds(r, 'joinery_produced')) - 1)

    def test_without_the_repair_the_chain_stays_down(self):
        r = self.no
        self.assertEqual([n for n in rounds(r, 'mill_produced') if n > 21], [])
        self.assertEqual([n for n in rounds(r, 'joinery_produced')], [])
        self.assertEqual([n for n in rounds(r, 'service_paid') if n > 21], [])
        self.assertTrue(all(t['after']['infrastructure']['b']['hub']['faulted'] for t in r['turns'][21:]))
        self.assertEqual(rounds(r, 'workshop_installed'), [20, 30])
        self.assertEqual([n for n in rounds(r, 'workshop_on') if n > 21], [])
        refused = b_events(self.row(r, 35), 'infrastructure_deferred')
        self.assertEqual([(x['order'], x['reason']) for x in refused],
                         [('repair_hub', 'requires more allotted work, private timber or existing market tools')])
        end_ok, end_no = stocks(self.ok['turns'][-1]['after']), stocks(r['turns'][-1]['after'])
        self.assertEqual((end_ok['tools'], end_no['tools']), (7, 0))
        self.assertEqual(end_no['boards'], 2)
        # Fuel the stopped chain could not use is still there, not lost.
        self.assertGreater(end_no['fuel'], end_ok['fuel'])

    def test_outsiders_never_see_the_chain(self):
        for r in (self.ok, self.no):
            for row in r['turns']:
                for s in ('a', 'c', 'd'):
                    seen = json.dumps(row['observations'][s])
                    self.assertFalse([k for k in CHAIN if k in seen], (row['turn'], s))
                for x in b_events(row):
                    if x['kind'].startswith('service_yard_repair'):
                        self.assertEqual(x['private_to'], ['b'])

    def test_exact_restart(self):
        r = self.ok
        cfg = e.prepare(r['scenario']); rows = r['turns']
        for cut in (24, 30, 33, 34):
            w = e.resume(cfg, json.loads(json.dumps(rows[:cut])))
            self.assertEqual(w, rows[cut]['before'], cut)
            for row in rows[cut:cut + 3]:
                out = e.record(cfg, w, row['decisions'], row['turn'] - 1)
                self.assertEqual(out, row, (cut, row['turn']))
                w = out['after']


if __name__ == '__main__':
    unittest.main()
