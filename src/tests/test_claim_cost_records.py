"""Opt-in claim cost records.

A successful land claim (expand or contest) charges timber. Without the scenario
field the 'expanded' and 'contested' events do not state that charge, so a stock
ledger built from the records alone is short by the claim cost in those rounds.
With "claim_cost_records": true each of those events carries deltas {'timber': -cost}.
The world state is the same either way; only the two records change.
"""
import copy
import json
import unittest

import engine as e
from fixture import ORDERS, fixture, order

CLAIMS = {'expanded': 'expand', 'contested': 'contest'}


def play(c, w, records):
    records = list(records)
    for i in range(len(records), len(ORDERS)):
        d = {s: {'action': ORDERS[i][s], 'source': 'scripted', 'attempts': []} for s in e.SEATS}
        t = e.record(c, w, d, i)
        records.append(t)
        w = t['after']
    return records


def game(**extra):
    """The eight-round scripted fixture game, with extra scenario fields."""
    base = e.scenario_state(e.load_config())
    base['turns'] = 8
    base['drought_turns'] = [3]
    base.update(extra)
    c = e.prepare(base)
    records = play(c, e.start(c), [])
    r = e.make_replay(c, {s: 'Scripted fixture' for s in e.SEATS}, records, 'scripted',
                      {'purpose': 'claim cost records, not model behavior'})
    e.verify(json.loads(json.dumps(r)))
    return c, r


def claims(r):
    return [x for t in r['turns'] for x in t['events'] if x['kind'] in CLAIMS]


def timber_gap(t, s):
    """Timber change of seat s in one round minus what its records state (trade, production, projects, deltas)."""
    stated = 0
    for v in t['events']:
        if v['kind'] == 'trade_cleared':
            stated -= (1 if s == v['food_to'] else -1 if s == v['food_from'] else 0) * v['timber']
            continue
        if v['seat'] != s:
            continue
        if v['kind'] == 'production':
            stated += v['timber']
        if v['kind'] == 'project_completed':
            stated -= v['timber']
        if v['kind'] in CLAIMS:
            stated += v.get('deltas', {}).get('timber', 0)
    return t['after']['seats'][s]['timber'] - t['before']['seats'][s]['timber'] - stated


class ClaimCostRecords(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c_off, cls.off = game()
        cls.c_on, cls.on = game(claim_cost_records=True)

    def test_the_fixture_has_both_kinds_of_claim(self):
        kinds = [x['kind'] for x in claims(self.on)]
        self.assertGreaterEqual(kinds.count('expanded'), 3)
        self.assertGreaterEqual(kinds.count('contested'), 1)
        self.assertEqual(kinds, [x['kind'] for x in claims(self.off)])

    def test_absent_field_changes_nothing(self):
        self.assertNotIn('claim_cost_records', self.c_off)
        self.assertNotIn('claim_cost_records', e.scenario_state(self.c_off))
        self.assertEqual(self.off['turns'], fixture()['turns'])
        self.assertTrue(all('deltas' not in x for x in claims(self.off)))

    def test_false_is_the_same_as_absent(self):
        c, r = game(claim_cost_records=False)
        self.assertNotIn('claim_cost_records', c)
        self.assertEqual(r['turns'], self.off['turns'])

    def test_field_must_be_a_boolean(self):
        base = e.scenario_state(e.load_config())
        for bad in (1, 'yes', None, [True]):
            with self.assertRaisesRegex(ValueError, 'claim_cost_records must be a boolean'):
                e.prepare({**base, 'claim_cost_records': bad})

    def test_each_claim_states_the_timber_it_charged(self):
        for x in claims(self.on):
            self.assertEqual(x['deltas'], {'timber': -e.COST[CLAIMS[x['kind']]][1]}, x)
        self.assertEqual({x['kind']: x['deltas']['timber'] for x in claims(self.on)},
                         {'expanded': -3, 'contested': -2})

    def test_world_state_is_identical_and_only_claim_records_differ(self):
        for a, b in zip(self.off['turns'], self.on['turns']):
            self.assertEqual(a['after'], b['after'], a['turn'])
            self.assertEqual(a['checkpoint_sha256'], b['checkpoint_sha256'])
            self.assertEqual(a['observations'], b['observations'], a['turn'])
            stripped = copy.deepcopy(b['events'])
            for x in stripped:
                if x['kind'] in CLAIMS:
                    del x['deltas']
            self.assertEqual(a['events'], stripped, a['turn'])

    def test_timber_ledger_closes_from_records_alone_only_with_the_field(self):
        short = {}
        for t_off, t_on in zip(self.off['turns'], self.on['turns']):
            for s in e.SEATS:
                self.assertEqual(timber_gap(t_on, s), 0, (t_on['turn'], s))
                gap = timber_gap(t_off, s)
                if gap:
                    short[(t_off['turn'], s)] = gap
        # Without the field the records are short by exactly the cost of each successful claim.
        expected = {}
        for t in self.off['turns']:
            for x in t['events']:
                if x['kind'] in CLAIMS:
                    key = (t['turn'], x['seat'])
                    expected[key] = expected.get(key, 0) - e.COST[CLAIMS[x['kind']]][1]
        self.assertEqual(short, expected)
        self.assertTrue(expected)

    def rival_claims(self, effort_a, effort_c):
        """Seats a and c both expand to t-06-07 from the state after round 2 (as in test_engine's tie case)."""
        w = copy.deepcopy(self.on['turns'][1]['after'])
        w['ownership']['t-06-08'] = 'c'
        e.refresh_visibility(self.c_on, w, 2)
        actions = {s: order() for s in e.SEATS}
        actions['a'] = order('expand', 't-06-07', 8, effort_a)
        actions['c'] = order('expand', 't-06-07', 8, effort_c)
        after, events = e.resolve(self.c_on, w, actions, 2)
        made = {x['seat']: x['timber'] for x in events if x['kind'] == 'production'}
        spent = {s: w['seats'][s]['timber'] + made[s] - after['seats'][s]['timber'] for s in 'ac'}
        return events, spent

    def test_a_tied_claim_charges_and_records_nothing(self):
        events, spent = self.rival_claims(3, 3)
        self.assertEqual(sorted(x['seat'] for x in events if x['kind'] == 'claim_tied'), ['a', 'c'])
        self.assertFalse([x for x in events if x['kind'] in CLAIMS])
        self.assertTrue(all('deltas' not in x for x in events if x['kind'] == 'claim_tied'))
        self.assertEqual(spent, {'a': 0, 'c': 0})

    def test_only_the_winner_of_a_rival_claim_is_charged_and_recorded(self):
        events, spent = self.rival_claims(3, 2)
        won = [x for x in events if x['kind'] in CLAIMS]
        lost = [x for x in events if x['kind'] == 'claim_lost']
        self.assertEqual([(x['kind'], x['seat'], x['deltas']) for x in won], [('expanded', 'a', {'timber': -3})])
        self.assertEqual([x['seat'] for x in lost], ['c'])
        self.assertNotIn('deltas', lost[0])
        self.assertEqual(spent, {'a': 3, 'c': 0})

    def test_exact_restart_after_the_expansion_rounds(self):
        records = self.on['turns']
        for k in (1, 3, 4):
            w = e.resume(self.c_on, records[:k])
            self.assertEqual(play(self.c_on, w, records[:k]), records, k)

    def test_replay_with_the_field_verifies_and_a_removed_record_is_rejected(self):
        r = json.loads(json.dumps(self.on))
        self.assertTrue(e.verify(r))
        self.assertTrue(r['scenario']['claim_cost_records'])
        x = next(x for t in r['turns'] for x in t['events'] if x['kind'] == 'expanded')
        del x['deltas']
        with self.assertRaises(ValueError):
            e.verify(r)


if __name__ == '__main__':
    unittest.main()
