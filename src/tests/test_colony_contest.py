"""P11 settlement loss: what a rival group can and cannot take from a seat.

Under these rules an outpost whose colony is still being built can be taken, and the
project dies with its paid supplies; an inhabited colony and a home cannot be taken.
"""
import json
import unittest

import engine as e
import settlement
from colony_contest_fixture import CONTEST, GID, HOME, SITE, TARGET, TILE, run

COLONY_SPEND = {'food': -settlement.RULES['found_food'], 'timber': -settlement.RULES['found_timber']}


def events(row, seat, kind):
    return [x for x in row['events'] if x['seat'] == seat and x['kind'] == kind]


class ColonyContest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.runs = {arm: run(arm) for arm in ('building', 'inhabited')}
        cls.cfg = cls.runs['building'][0]
        cls.built = cls.runs['building'][1]['turns']
        cls.lived = cls.runs['inhabited'][1]['turns']

    def test_unfinished_colony_site_is_lost_with_its_paid_supplies(self):
        T = self.built
        self.assertEqual(T[:5], self.lived[:5])
        queued, = events(T[8], 'a', 'colony_queued')
        self.assertEqual(queued['deltas'], COLONY_SPEND)
        self.assertEqual(T[8]['after']['settlement_development']['projects'][SITE]['seat'], 'a')
        t = T[CONTEST - 1]
        self.assertIn(TARGET, t['observations']['c']['targets']['contest'])
        self.assertIn(SITE, t['observations']['a']['targets']['work_colony'])
        taken, = events(t, 'c', 'contested')
        self.assertEqual((taken['tile'], taken['owner_before'], taken['owner_after'], taken['unit']), (TILE, 'a', 'c', GID))
        self.assertEqual(t['after']['ownership'][TILE], 'c')
        lost, = events(t, 'a', 'colony_cancelled')
        self.assertEqual((lost['settlement'], lost['deltas']), (SITE, {}))
        # The same-round work order on the lost project is refused without charge.
        late, = events(t, 'a', 'colony_deferred')
        self.assertEqual((late['order'], late['reason'], late['deltas']), ('work_colony', 'project no longer belongs to this seat', {}))
        # Nothing is handed over: the site is c's plain outpost, with no project and no colony.
        for row in T[CONTEST - 1:]:
            dev = row['after']['settlement_development']
            self.assertEqual((dev['projects'], dev['colonies']), ({}, {}), row['turn'])
            site, = [x for x in row['after']['settlements'] if x['id'] == SITE]
            self.assertEqual((site['seat'], 'development' in site), ('c', False), row['turn'])
        # What a spent on the colony is spent once and never returned.
        spent = {}
        for row in T:
            for x in row['events']:
                if x['seat'] == 'a' and x['kind'].startswith('colony_'):
                    for k, v in x['deltas'].items():
                        spent[k] = spent.get(k, 0) + v
        self.assertEqual(spent, COLONY_SPEND)
        self.assertFalse(any(x['kind'] == 'colony_founded' for row in T for x in row['events']))
        # No households move with the land.
        for s in ('a', 'c'):
            before, after = T[CONTEST - 2]['after'], t['after']
            self.assertEqual(before['seats'][s]['population'], after['seats'][s]['population'], s)
            self.assertEqual({k: v['population'] for k, v in before['society'][s]['cohorts'].items()},
                             {k: v['population'] for k, v in after['society'][s]['cohorts'].items()}, s)
        nxt = T[CONTEST]
        a = nxt['observations']['a']
        self.assertEqual((a['targets']['work_colony'], a['targets']['colonize']), ([], []))
        self.assertEqual(a['settlement_development']['projects'], {})
        self.assertEqual((a['tiles'][TILE]['owner'], 'development' in a['tiles'][TILE]['settlement']), ('c', False))
        self.assertEqual(events(nxt, 'a', 'colony_deferred')[0]['reason'], 'target is unavailable in the recorded observation')
        for s in 'bd':
            self.assertNotIn(TILE, nxt['observations'][s]['tiles'], s)

    def test_inhabited_colony_cannot_be_taken_and_the_refusal_is_free(self):
        T = self.lived
        founded, = [x for row in T for x in events(row, 'a', 'colony_founded')]
        self.assertEqual(T[7]['after']['settlement_development']['colonies'][SITE]['status'], 'inhabited')
        t = T[CONTEST - 1]
        self.assertEqual(t['observations']['c']['targets']['contest'], [])
        self.assertEqual(t['decisions']['c']['action']['order'], 'contest')
        refused, = events(t, 'c', 'order_deferred')
        self.assertEqual(refused['order'], 'contest')
        self.assertFalse(any(x['kind'] == 'contested' for row in T for x in row['events']))
        for row in T[CONTEST - 1:]:
            self.assertEqual(row['after']['ownership'][TILE], 'a', row['turn'])
            col = row['after']['settlement_development']['colonies'][SITE]
            self.assertEqual((col['seat'], col['status'], col['population']), ('a', 'inhabited', 3), row['turn'])
        # c stood in the same place in both arms; only the lawful capture charged it.
        self.assertEqual(self.built[CONTEST - 2]['after']['seats']['c'], T[CONTEST - 2]['after']['seats']['c'])
        paid = T[CONTEST - 1]['after']['seats']['c']['timber'] - self.built[CONTEST - 1]['after']['seats']['c']['timber']
        self.assertEqual(paid, self.cfg['rules']['cost_effort_timber']['contest'][1])

    def test_home_cannot_be_taken_even_from_next_door(self):
        T = self.built
        t = T[CONTEST + 1]
        self.assertEqual(t['before']['units'][GID]['tile'], TILE)
        self.assertEqual(t['before']['units'][GID]['status'], 'ready')
        self.assertEqual(t['observations']['c']['targets']['contest'], [])
        self.assertEqual(t['decisions']['c']['action']['target'], GID + '@' + HOME)
        refused, = events(t, 'c', 'order_deferred')
        self.assertEqual(refused['order'], 'contest')
        self.assertEqual(t['after']['ownership'][HOME], 'a')
        self.assertEqual(t['after']['seats']['c']['timber'], t['before']['seats']['c']['timber'])
        self.assertEqual(T[-1]['after']['ownership'][HOME], 'a')

    def test_exact_restart_before_the_contest(self):
        for arm, (c, r) in self.runs.items():
            cut = CONTEST - 1
            w = e.resume(c, json.loads(json.dumps(r['turns'][:cut])))
            self.assertEqual(w, r['turns'][cut]['before'], arm)
            for row in r['turns'][cut:]:
                out = e.record(c, w, row['decisions'], row['turn'] - 1)
                self.assertEqual(out, row, arm)
                w = out['after']


if __name__ == '__main__':
    unittest.main()
