"""P02: one manually worked field from sowing to harvest, checked against what the seat was shown.

Seat a plants on its own plains in round 1, tends in rounds 2 and 3, and harvests when the
field matures. Arms: 'harvest' (round 4), 'leave' (the ripe field waits until round 6) and
'drought' (a drought falls on round 4, the harvest round). Scripted orders only.
"""
import json
import unittest

import engine as e
import world
from orders import interpret

FIELD_TILE = 't-05-04'
FIELD = 'field-' + FIELD_TILE
HARVEST_ROUND = {'harvest': 4, 'leave': 6, 'drought': 4}


def config(arm):
    raw = e.scenario_state(e.load_config(e.ROOT / 'scenario-completion.json'))
    raw.update(title='One field, sown to harvest', turns=7, extended=True, affordance_profile=3,
               drought_turns=[4] if arm == 'drought' else [])
    return e.prepare(raw)


def run(arm):
    c = config(arm)
    w = e.start(c)
    rows = []
    for i in range(c['turns']):
        now = i + 1
        ds = {}
        for s in e.SEATS:
            o = e.observe(c, w, s, i)
            order, target, effort = 'none', '', 0
            if s == 'a':
                if now == 1:
                    order, target, effort = 'plant', FIELD_TILE, world.COSTS['plant'][0]
                elif now in (2, 3):
                    order, target, effort = 'tend', FIELD, world.COSTS['tend'][0]
                elif now == HARVEST_ROUND[arm]:
                    order, target, effort = 'harvest', FIELD, world.COSTS['harvest'][0]
            n = o['own']['workers']
            farm = min(n - effort, 6)
            a = dict(order=order, target=target, effort=effort, farm=farm, wood=n - effort - farm,
                     priority='Authored field cycle', statement='Scripted field check, not model behaviour.')
            ds[s] = {'source': 'scripted', 'attempts': [], 'action': e.validate(interpret(a, o), o)}
        row = e.record(c, w, ds, i)
        rows.append(row)
        w = row['after']
    replay = e.make_replay(c, {s: 'Authored field cycle' for s in e.SEATS}, rows, 'scripted', {'case': arm})
    e.verify(replay)
    return c, replay


def ledger(row, good='food'):
    """Seat a's change in one good in a round, from its recorded events alone."""
    total = 0
    for x in row['events']:
        if x['seat'] != 'a':
            continue
        if x['kind'] == 'production':
            total += x[good]
        elif x['kind'] == 'meals':
            total -= x['food'] if good == 'food' else 0
        else:
            total += x.get('deltas', {}).get(good, 0)
    return total


def spoiled(row):
    return sum(x['deltas']['food'] for x in row['events'] if x['seat'] == 'a' and x['kind'] == 'spoilage')


def field_events(row, kind):
    return [x for x in row['events'] if x['seat'] == 'a' and x['kind'] == kind]


class FieldCycle(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.runs = {arm: run(arm) for arm in HARVEST_ROUND}

    def view(self, arm, n):
        return self.runs[arm][1]['turns'][n - 1]['observations']['a']['affordances']['own_fields'][FIELD]

    def test_sowing_costs_once_and_registers_the_field(self):
        for arm, (c, r) in self.runs.items():
            t1, t2 = r['turns'][:2]
            self.assertIn(FIELD_TILE, t1['observations']['a']['targets']['plant'])
            sown, = field_events(t1, 'field_planted')
            self.assertEqual((sown['deltas'], sown['tile'], sown['field']), ({'timber': -world.COSTS['plant'][1]}, FIELD_TILE, FIELD), arm)
            f = t2['observations']['a']['fields'][FIELD]
            self.assertEqual((f['seat'], f['status'], f['progress'], f['planted_turn']), ('a', 'planted', 0, 1), arm)
            for s in 'bcd':
                self.assertNotIn(FIELD, t2['observations'][s]['affordances']['own_fields'], (arm, s))
            for row in r['turns']:   # the timber paid for sowing really leaves the stock
                self.assertEqual(row['after']['seats']['a']['timber'] - row['before']['seats']['a']['timber'],
                                 ledger(row, 'timber'), (arm, row['turn']))

    def test_stage_view_counts_down_to_the_forecast_harvest(self):
        need = world.RULES['field_maturity']
        for arm in HARVEST_ROUND:
            seen = [self.view(arm, n) for n in (2, 3, 4)]
            self.assertEqual([v['status'] for v in seen], ['planted', 'tended', 'tended'], arm)
            self.assertEqual([v['remaining_tend_rounds'] for v in seen], [2, 1, 0], arm)
            self.assertEqual([(v['work_done'], v['work_required']) for v in seen], [(0, need), (1, need), (2, need)], arm)
            self.assertEqual([v['manual_order_now'] for v in seen], ['tend', 'tend', 'harvest'], arm)
            self.assertEqual([v['manual_effort'] for v in seen],
                             [world.COSTS['tend'][0], world.COSTS['tend'][0], world.COSTS['harvest'][0]], arm)
            self.assertEqual({v['earliest_manual_harvest_round'] for v in seen}, {4}, arm)
            self.assertEqual({v['harvest_deadline_round'] for v in seen}, {None}, arm)
            r = self.runs[arm][1]
            self.assertEqual([t['turn'] for t in r['turns'] if field_events(t, 'field_harvested')], [HARVEST_ROUND[arm]], arm)
            self.assertEqual([t['turn'] for t in r['turns'] if field_events(t, 'field_tended')], [2, 3], arm)

    def test_harvest_lands_the_forecast_yield_in_town_stock(self):
        for arm in HARVEST_ROUND:
            r = self.runs[arm][1]
            n = HARVEST_ROUND[arm]
            row = r['turns'][n - 1]
            got, = field_events(row, 'field_harvested')
            forecast = self.view(arm, 4)
            drought = row['observations']['a']['harvest'] == 1
            dry = forecast['last_observed_water'] == 'dry'
            expected = forecast['conditional_yield']['drought' if drought else 'ordinary'][0 if dry else 1]
            self.assertEqual((drought, dry), (arm == 'drought', True), arm)
            self.assertEqual((got['food'], got['deltas']), (expected, {'food': expected}), arm)
            self.assertEqual(expected, world.RULES['field_yield_drought_dry' if drought else 'field_yield_normal'], arm)
        # The harvested food is really in the town's stock. Every round's stock change is the sum of
        # its recorded food events, and against the matched arm that leaves the ripe field the only
        # differences in the harvest round are the harvest itself and spoilage on the larger stock.
        for arm in HARVEST_ROUND:
            for row in self.runs[arm][1]['turns']:
                self.assertEqual(row['after']['seats']['a']['food'] - row['before']['seats']['a']['food'], ledger(row), (arm, row['turn']))
        cut, left = self.runs['harvest'][1]['turns'], self.runs['leave'][1]['turns']
        self.assertEqual(cut[:3], left[:3])
        gain = field_events(cut[3], 'field_harvested')[0]['food']
        for kind in ('production', 'meals'):   # the harvest's one worker would otherwise cut timber, not farm
            self.assertEqual([x['food'] for x in field_events(cut[3], kind)], [x['food'] for x in field_events(left[3], kind)], kind)
        gap = cut[3]['after']['seats']['a']['food'] - left[3]['after']['seats']['a']['food']
        self.assertEqual(gap, gain + spoiled(cut[3]) - spoiled(left[3]))
        self.assertGreater(gap, 0)
        self.assertEqual(self.view('leave', 5)['manual_order_now'], 'harvest')
        self.assertEqual(field_events(left[5], 'field_harvested')[0]['food'], gain)

    def test_exact_restart_before_the_harvest(self):
        for arm, (c, r) in self.runs.items():
            cut = HARVEST_ROUND[arm] - 1
            w = e.resume(c, json.loads(json.dumps(r['turns'][:cut])))
            self.assertEqual(w, r['turns'][cut]['before'], arm)
            for row in r['turns'][cut:]:
                out = e.record(c, w, row['decisions'], row['turn'] - 1)
                self.assertEqual(out, row, arm)
                w = out['after']


if __name__ == '__main__':
    unittest.main()
