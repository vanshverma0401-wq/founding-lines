"""A11: low- and high-savings households in two towns, through a labour interruption, a public tax and a household levy.

Same game in several arms (income_pairs_fixture): baseline, interrupted (no food grown in round 11)
and taxed (public dues from round 9), plus three arms with the opt-in household levy: levied,
levied_interrupted and levy_idle. Wages come from each town's finite wage fund.
"""
import json
import unittest

import engine as e
import household_levy as hl
from income_pairs_fixture import HIGH, INTERRUPT, LOW, TAX, config, run
from orders import OrderTargetError, choices, interpret, model_grammar

MOBILITY_EVENTS = ('tuition_granted', 'apprenticeship_started', 'cohort_wage_paid')


def events(row, seat, kind):
    return [x for x in row['events'] if x['seat'] == seat and x['kind'] == kind]


def account(row, s, k):
    return row['after']['mobility'][s]['accounts'][k]


def paid_rounds(T, s, k):
    return [r['turn'] for r in T if any(x['cohort'] == k for x in events(r, s, 'cohort_wage_paid'))]


class IncomePairs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.runs = {arm: run(arm) for arm in ('baseline', 'interrupted', 'taxed')}
        cls.base = cls.runs['baseline'][1]['turns']
        cls.cut = cls.runs['interrupted'][1]['turns']
        cls.tax = cls.runs['taxed'][1]['turns']

    def test_pairs_start_unequal_and_access_follows_savings_and_policy(self):
        T = self.base
        start = T[0]['observations']
        for s in 'ac':
            self.assertEqual({k: v['savings'] for k, v in T[0]['before']['mobility'][s]['accounts'].items()},
                             {HIGH[s]: 3, LOW[s]: 1}, s)
            self.assertEqual(start[s]['mobility']['wealth_bands'], {HIGH[s]: 'buffered', LOW[s]: 'low'}, s)
            self.assertEqual(start[s]['targets']['apprentice'], [HIGH[s] + '@grower', HIGH[s] + '@craftworker'], s)
            self.assertEqual(start[s]['targets']['tuition_grant'], [LOW[s]], s)
        # Town a's grant lifts its low household to the tuition line; it trains and earns.
        grant, = events(T[0], 'a', 'tuition_granted')
        self.assertEqual((grant['cohort'], grant['treasury_delta'], grant['savings_delta'], grant['band_before'],
                          grant['band_after'], grant['private_to']), ('a-river', -1, 1, 'low', 'buffered', ['a']))
        self.assertIn('a-river@grower', T[1]['observations']['a']['targets']['apprentice'])
        self.assertEqual(account(T[3], 'a', 'a-river')['credentials'], ['grower'])
        # Town c never uses the grant: its low household is turned away and stays low all game.
        refused, = events(T[3], 'c', 'mobility_deferred')
        self.assertEqual((refused['order'], refused['private_to'], refused['deltas']), ('apprentice', ['c'], {}))
        for row in T:
            o = row['observations']['c']
            self.assertFalse([x for x in o['targets']['apprentice'] if x.startswith('c-river@')], row['turn'])
            self.assertEqual(o['mobility']['wealth_bands']['c-river'], 'low', row['turn'])
        self.assertEqual((account(T[-1], 'c', 'c-river')['savings'], account(T[-1], 'c', 'c-river')['wages'],
                          account(T[-1], 'c', 'c-river')['credentials']), (1, 0, []))
        # The remedy stays on offer only while c's wage fund is above its floor, and c's hearth wages drain it.
        offered = [r['turn'] for r in T if 'c-river' in r['observations']['c']['targets']['tuition_grant']]
        self.assertEqual(offered, list(range(1, 15)))
        self.assertEqual(T[13]['after']['mobility']['c']['treasury'], 4)
        # The town total rises sevenfold while its low household gains nothing.
        totals = [sum(v['savings'] for v in state['mobility']['c']['accounts'].values())
                  for state in (T[0]['before'], T[-1]['after'])]
        self.assertEqual(totals, [4, 28])

    def test_household_ledgers_move_only_by_their_own_events(self):
        for arm, (_, r) in self.runs.items():
            for row in r['turns']:
                for s in e.SEATS:
                    old, new = row['before']['mobility'][s], row['after']['mobility'][s]
                    pot = lambda m: m['treasury'] + m['cooperative']['escrow'] + sum(v['savings'] for v in m['accounts'].values())
                    self.assertEqual(pot(new), 28, (arm, row['turn'], s))
                    mine = [x for x in row['events'] if x['seat'] == s and x['kind'] in MOBILITY_EVENTS]
                    self.assertEqual(new['treasury'] - old['treasury'], sum(x['treasury_delta'] for x in mine), (arm, row['turn'], s))
                    for k in new['accounts']:
                        own = [x for x in mine if x['cohort'] == k]
                        self.assertEqual(new['accounts'][k]['savings'] - old['accounts'][k]['savings'],
                                         sum(x['savings_delta'] for x in own), (arm, row['turn'], k))
                        self.assertEqual(new['accounts'][k]['wages'] - old['accounts'][k]['wages'],
                                         sum(x['savings_delta'] for x in own if x['kind'] == 'cohort_wage_paid'),
                                         (arm, row['turn'], k))
                    for x in mine:
                        self.assertEqual(x['private_to'], [s], (arm, row['turn'], x['kind']))

    def test_wages_need_a_credential_production_that_round_and_money_in_the_fund(self):
        B, C = self.base, self.cut
        self.assertEqual(B[:INTERRUPT - 1], C[:INTERRUPT - 1])
        self.assertEqual(paid_rounds(B, 'c', 'c-hearth'), list(range(4, 17)))
        self.assertEqual(paid_rounds(B, 'a', 'a-river'), list(range(5, 14)))
        self.assertEqual(paid_rounds(B, 'a', 'a-hearth'), list(range(8, 13)))
        self.assertEqual(paid_rounds(B, 'c', 'c-river'), [])
        # With no food grown in round 11 only the craftworker is paid; both growers miss that round.
        t = C[INTERRUPT - 1]
        for s in 'ac':
            self.assertEqual(t['decisions'][s]['action']['farm'], 0, s)
            self.assertEqual(events(t, s, 'production')[0]['food'], 0, s)
        self.assertEqual([(x['seat'], x['cohort'], x['savings_delta']) for x in t['events'] if x['kind'] == 'cohort_wage_paid'],
                         [('a', 'a-hearth', 2)])
        self.assertEqual(paid_rounds(C, 'a', 'a-river'), [5, 6, 7, 8, 9, 10, 12, 13])
        self.assertEqual(paid_rounds(C, 'c', 'c-hearth'), [4, 5, 6, 7, 8, 9, 10, 12, 13, 14, 15, 16, 17])
        # Each fund pays out everything it holds either way; the shock only changes who gets the last credits.
        for T in (B, C):
            self.assertEqual({s: T[-1]['after']['mobility'][s]['treasury'] for s in 'ac'}, {'a': 0, 'c': 0})
        split = lambda T: {k: account(T[-1], s, k)['wages'] for s in 'ac' for k in (HIGH[s], LOW[s])}
        self.assertEqual(split(B), {'a-hearth': 10, 'a-river': 17, 'c-hearth': 26, 'c-river': 0})
        self.assertEqual(split(C), {'a-hearth': 11, 'a-river': 16, 'c-hearth': 26, 'c-river': 0})
        last, = [x for x in events(C[12], 'a', 'cohort_wage_paid') if x['cohort'] == 'a-hearth']
        self.assertEqual((last['savings_delta'], C[12]['before']['mobility']['a']['treasury']), (1, 3))
        # Once a fund is empty, growing food pays no one.
        for T in (B, C):
            for row in T:
                if row['before']['mobility']['a']['treasury'] == 0:
                    self.assertGreater(events(row, 'a', 'production')[0]['food'], 0, row['turn'])
                    self.assertFalse(events(row, 'a', 'cohort_wage_paid'), row['turn'])

    def test_the_tax_reaches_the_town_wallet_and_never_household_savings(self):
        B, X = self.base, self.tax
        self.assertEqual(B[:TAX - 1], X[:TAX - 1])
        d1, d2 = B[TAX - 1]['decisions'], X[TAX - 1]['decisions']
        self.assertEqual({s for s in e.SEATS if d1[s] != d2[s]}, {'a', 'c'})
        for b, x in zip(B[TAX - 1:], X[TAX - 1:]):
            self.assertEqual({k for k in b['after'] if b['after'][k] != x['after'][k]} - {'market', 'revenue'}, set(), x['turn'])
            self.assertEqual(b['after']['mobility'], x['after']['mobility'], x['turn'])
        for s in 'ac':
            dues = [(r['turn'], q['collected'], q['deltas']) for r in X for q in events(r, s, 'public_dues')]
            self.assertEqual(dues, [(n, 2, {'tokens': -2, 'public_tokens': 2}) for n in (9, 12, 15, 18)], s)
            self.assertEqual((X[-1]['after']['market']['workshops'][s]['tokens'],
                              X[-1]['after']['revenue']['local'][s]['treasury']['tokens']), (4, 8), s)
            self.assertEqual(B[-1]['after']['market']['workshops'][s]['tokens'], 12, s)
        self.assertFalse([r['turn'] for r in X for x in r['events'] if x['kind'] == 'public_dues' and x['seat'] in 'bd'])

    def test_outsiders_see_no_household_accounts_and_restart_is_exact(self):
        for row in self.base:
            for s in 'bd':
                mob = row['observations'][s]['mobility']
                self.assertEqual(sorted(mob['accounts']), [s + '-hearth', s + '-river'], (row['turn'], s))
                self.assertNotIn('a-river', json.dumps(mob))
                self.assertFalse([x for x in row['events'] if x['kind'] in MOBILITY_EVENTS + ('mobility_deferred',)
                                  and s in x['private_to'] and x['seat'] != s], (row['turn'], s))
        for arm, (cfg, r) in self.runs.items():
            for cut in (TAX, INTERRUPT - 1, 13):
                w = e.resume(cfg, json.loads(json.dumps(r['turns'][:cut])))
                self.assertEqual(w, r['turns'][cut]['before'], (arm, cut))
            self.assertEqual(run(arm, resume_at=INTERRUPT - 1)[1]['turns'], r['turns'], arm)


LEVY_EVENTS = ('household_levy_set', 'household_levy_active', 'household_levy_collected', 'household_levy_deferred')
BOOK = ('rate', 'pending', 'collected', 'last_collection_turn')
FLOOR = hl.RULES['protected_savings']


def collections(T, seat=None):
    return [(r['turn'], x['seat'], x['cohort'], x['rate'], x['savings_before'], x['collected'])
            for r in T for x in r['events'] if x['kind'] == 'household_levy_collected' and seat in (None, x['seat'])]


def unnumbered(evs):
    return [{k: v for k, v in x.items() if k != 'id'} for x in evs]


def without_levy(state):
    return {k: v for k, v in state.items() if k != 'household_levy'}


class HouseholdLevy(unittest.TestCase):
    """The opt-in levy on household savings above a protected floor, paid into the town treasury."""

    @classmethod
    def setUpClass(cls):
        cls.runs = {arm: run(arm) for arm in ('baseline', 'levied', 'levied_interrupted', 'levy_idle')}
        cls.base = cls.runs['baseline'][1]['turns']
        cls.lev = cls.runs['levied'][1]['turns']
        cls.cut = cls.runs['levied_interrupted'][1]['turns']
        cls.idle = cls.runs['levy_idle'][1]['turns']

    def test_low_savings_households_pay_nothing_and_high_savings_households_pay(self):
        self.assertEqual(collections(self.lev), [
            (7, 'c', 'c-hearth', 25, 9, 1), (7, 'c', 'c-river', 25, 1, 0),
            (11, 'a', 'a-hearth', 50, 9, 3), (11, 'a', 'a-river', 50, 14, 6),
            (11, 'c', 'c-hearth', 50, 16, 7), (11, 'c', 'c-river', 50, 1, 0),
            (15, 'c', 'c-hearth', 50, 17, 7), (15, 'c', 'c-river', 50, 1, 0)])
        for T in (self.lev, self.cut):
            for r in T:
                for x in (x for x in r['events'] if x['kind'] == 'household_levy_collected'):
                    held, paid = x['savings_before'], x['collected']
                    self.assertEqual((x['protected_savings'], x['assessed_base']), (FLOOR, max(0, held - FLOOR)), r['turn'])
                    self.assertEqual(paid, max(0, held - FLOOR) * x['rate'] // 100, (r['turn'], x['cohort']))
                    self.assertGreaterEqual(held - paid, min(held, FLOOR), (r['turn'], x['cohort']))
                    # Town c's low household is at or below the floor at every collection and never pays.
                    if x['cohort'] == LOW['c']:
                        self.assertEqual((held, paid, x['band_before'], x['band_after']), (1, 0, 'low', 'low'), r['turn'])
                    if x['cohort'] == HIGH['c']:
                        self.assertGreater(paid, 0, r['turn'])
            self.assertFalse([r['turn'] for r in T for x in r['events'] if x['kind'] in LEVY_EVENTS and x['seat'] in 'bd'])
        # The levy follows savings, not the starting label: a's river household, lifted by the grant, pays more.
        self.assertEqual({k: v for _, s, k, _, _, v in collections(self.lev, 'a')}, {'a-hearth': 3, 'a-river': 6})
        end = self.lev[-1]['after']
        self.assertEqual({s: end['household_levy'][s]['collected'] for s in e.SEATS}, {'a': 9, 'b': 0, 'c': 15, 'd': 0})
        # Paying into the fund that funds the grant keeps c's remedy on offer all game, yet c never uses it.
        offered = [r['turn'] for r in self.lev if 'c-river' in r['observations']['c']['targets']['tuition_grant']]
        self.assertEqual(offered, list(range(1, 19)))
        self.assertFalse([r['turn'] for r in self.lev if events(r, 'c', 'tuition_granted')])
        river = account(self.lev[-1], 'c', 'c-river')
        self.assertEqual((river['savings'], river['wages'], river['credentials']), (1, 0, []))
        self.assertEqual({k: account(self.lev[-1], s, k)['wages'] for s in 'ac' for k in (HIGH[s], LOW[s])},
                         {'a-hearth': 14, 'a-river': 22, 'c-hearth': 30, 'c-river': 0})

    def test_a_rate_change_applies_from_the_next_collection(self):
        T = self.lev
        sets = [(r['turn'], x['seat'], x['rate_before'], x['rate'], x['effective_turn'])
                for r in T for x in r['events'] if x['kind'] == 'household_levy_set']
        self.assertEqual(sets, [(5, 'c', 0, 25, 7), (7, 'c', 25, 50, 11), (8, 'a', 0, 50, 11), (12, 'a', 50, 0, 15)])
        active = [(r['turn'], x['seat'], x['rate_before'], x['rate_after'])
                  for r in T for x in r['events'] if x['kind'] == 'household_levy_active']
        self.assertEqual(active, [(7, 'c', 0, 25), (11, 'a', 0, 50), (11, 'c', 25, 50), (15, 'a', 50, 0)])
        # c orders 50% in round 7, a collection round: that round still collects at 25%, round 11 at 50%.
        self.assertEqual({(n, rate) for n, s, _, rate, _, _ in collections(T, 'c')}, {(7, 25), (11, 50), (15, 50)})
        self.assertEqual({(n, rate) for n, s, _, rate, _, _ in collections(T, 'a')}, {(11, 50)})
        o = T[6]['observations']['c']['household_levy']
        self.assertEqual((o['rate'], o['next_collection_turn'], o['rate_at_next_collection'], o['new_rate_applies_from']),
                         (0, 7, 25, 11))
        self.assertEqual(T[6]['observations']['c']['targets']['set_household_levy'], ['levy-0', 'levy-50'])
        # Repeating the rate already scheduled is not listed; the order is declined privately and changes nothing.
        self.assertEqual(T[8]['observations']['c']['targets']['set_household_levy'], ['levy-0', 'levy-25'])
        refused, = events(T[8], 'c', 'household_levy_deferred')
        self.assertEqual((refused['order'], refused['private_to'], refused['deltas']), ('set_household_levy', ['c'], {}))
        self.assertEqual(T[8]['after']['household_levy']['c'], T[8]['before']['household_levy']['c'])
        # A rate order alone moves nothing: until the first collection the game is the baseline game.
        for b, x in zip(self.base[:6], T[:6]):
            self.assertEqual(without_levy(b['after']), without_levy(x['after']), x['turn'])
            self.assertEqual(unnumbered(b['events']), unnumbered(y for y in x['events'] if y['kind'] not in LEVY_EVENTS), x['turn'])
        self.assertNotEqual(self.base[6]['after']['mobility'], T[6]['after']['mobility'])
        # a's cut to 0% in round 12 stops collection from round 15; c keeps collecting.
        self.assertEqual(T[14]['after']['household_levy']['a'],
                         {'rate': 0, 'pending': None, 'collected': 9, 'last_collection_turn': 11})
        self.assertEqual([x for x in collections(T) if x[0] == 15], [(15, 'c', 'c-hearth', 50, 17, 7), (15, 'c', 'c-river', 50, 1, 0)])

    def test_the_interruption_does_not_pause_the_levy(self):
        L, C = self.lev, self.cut
        self.assertEqual(L[:INTERRUPT - 1], C[:INTERRUPT - 1])
        self.assertIn('does not pause', hl.RULES['interruption'])
        self.assertTrue(hl.is_collection(INTERRUPT))
        t = C[INTERRUPT - 1]
        for s in 'ac':
            self.assertEqual(events(t, s, 'production')[0]['food'], 0, s)
        lost = {x['cohort']: x['savings_delta'] for x in events(L[INTERRUPT - 1], 'a', 'cohort_wage_paid') + events(L[INTERRUPT - 1], 'c', 'cohort_wage_paid')}
        kept = {x['cohort']: x['savings_delta'] for x in events(t, 'a', 'cohort_wage_paid') + events(t, 'c', 'cohort_wage_paid')}
        self.assertEqual((lost, kept), ({'a-hearth': 2, 'a-river': 2, 'c-hearth': 2}, {'a-hearth': 2}))
        here = {k: (rate, held, paid) for n, s, k, rate, held, paid in collections(C) if n == INTERRUPT}
        there = {k: (rate, held, paid) for n, s, k, rate, held, paid in collections(L) if n == INTERRUPT}
        self.assertEqual(here, {'a-hearth': (50, 9, 3), 'a-river': (50, 12, 5), 'c-hearth': (50, 14, 6), 'c-river': (50, 1, 0)})
        # Collected on schedule at the same rate; only the base moves, by exactly the wage the round did not pay.
        for k in here:
            self.assertEqual(there[k][1] - here[k][1], lost.get(k, 0) - kept.get(k, 0), k)
        self.assertEqual({k: there[k][2] - here[k][2] for k in here}, {'a-hearth': 0, 'a-river': 1, 'c-hearth': 1, 'c-river': 0})
        self.assertEqual({s: C[-1]['after']['household_levy'][s]['collected'] for s in 'ac'}, {'a': 8, 'c': 14})

    def test_town_fund_and_household_ledgers_close_every_round(self):
        kinds = MOBILITY_EVENTS + ('household_levy_collected',)
        for arm in ('levied', 'levied_interrupted', 'levy_idle'):
            for row in self.runs[arm][1]['turns']:
                for s in e.SEATS:
                    old, new = row['before']['mobility'][s], row['after']['mobility'][s]
                    pot = lambda m: m['treasury'] + m['cooperative']['escrow'] + sum(v['savings'] for v in m['accounts'].values())
                    self.assertEqual(pot(new), 28, (arm, row['turn'], s))
                    mine = [x for x in row['events'] if x['seat'] == s and x['kind'] in kinds]
                    levied = [x for x in mine if x['kind'] == 'household_levy_collected']
                    self.assertEqual(new['treasury'] - old['treasury'], sum(x['treasury_delta'] for x in mine), (arm, row['turn'], s))
                    for k in new['accounts']:
                        own = [x for x in mine if x['cohort'] == k]
                        self.assertEqual(new['accounts'][k]['savings'] - old['accounts'][k]['savings'],
                                         sum(x['savings_delta'] for x in own), (arm, row['turn'], k))
                        self.assertEqual(new['accounts'][k]['wages'] - old['accounts'][k]['wages'],
                                         sum(x['savings_delta'] for x in own if x['kind'] == 'cohort_wage_paid'), (arm, row['turn'], k))
                    for x in levied:
                        self.assertEqual((x['savings_delta'], x['treasury_delta'], x['deltas']),
                                         (-x['collected'], x['collected'], {'savings': -x['collected'], 'town_treasury': x['collected']}))
                    b0, b1 = row['before']['household_levy'][s], row['after']['household_levy'][s]
                    self.assertEqual(b1['collected'] - b0['collected'], sum(x['collected'] for x in levied), (arm, row['turn'], s))
                    self.assertEqual(b1['last_collection_turn'], row['turn'] if levied else b0['last_collection_turn'], (arm, row['turn'], s))
                    self.assertEqual(len(levied), 2 if levied else 0, (arm, row['turn'], s))

    def test_levy_records_are_private_to_the_town_and_complete_for_researchers(self):
        for T in (self.lev, self.cut):
            seen = [x for r in T for x in r['events'] if x['kind'] in LEVY_EVENTS]
            self.assertEqual({x['kind'] for x in seen}, set(LEVY_EVENTS))
            for x in seen:
                self.assertEqual(x.get('private_to'), [x['seat']], x['kind'])
            for row in T:
                # The replay keeps every town's levy book; each governor sees only its own.
                self.assertEqual(sorted(row['after']['household_levy']), list(e.SEATS))
                for s in e.SEATS:
                    o = row['observations'][s]
                    self.assertEqual({k: o['household_levy'][k] for k in BOOK}, row['before']['household_levy'][s], (row['turn'], s))
                    self.assertEqual(set(o['household_levy']) - set(BOOK),
                                     {'rules', 'next_collection_turn', 'rate_at_next_collection', 'new_rate_applies_from'})
                for s in 'bd':
                    text = json.dumps(row['observations'][s])
                    for k in ('a-hearth', 'a-river', 'c-hearth', 'c-river'):
                        self.assertNotIn(k, text, (row['turn'], s))

    def test_restart_is_exact_around_a_collection(self):
        for arm in ('levied', 'levied_interrupted'):
            cfg, r = self.runs[arm]
            for cut in (6, 7, 10, 11, 14, 15):
                w = e.resume(cfg, json.loads(json.dumps(r['turns'][:cut])))
                self.assertEqual(w, r['turns'][cut]['before'], (arm, cut))
            for at in (INTERRUPT - 1, INTERRUPT):
                self.assertEqual(run(arm, resume_at=at)[1]['turns'], r['turns'], (arm, at))

    def test_the_decision_path_lists_validates_and_prompts_the_order(self):
        o = self.lev[4]['observations']['c']
        self.assertIn('set_household_levy', e.allowed_orders(o))
        self.assertEqual(choices('set_household_levy', o), ['levy-25', 'levy-50'])
        act = dict(self.lev[4]['decisions']['c']['action'])
        self.assertEqual((act['order'], act['target']), ('set_household_levy', 'levy-25'))
        self.assertEqual(interpret(e.validate(act, o), o), act)
        for bad in ('levy-0', 'levy-30', ''):
            with self.assertRaises(OrderTargetError):
                interpret({**act, 'target': bad}, o)
        grammar = model_grammar(o, e.allowed_orders(o))
        self.assertIn(json.dumps(json.dumps('set_household_levy')), grammar)
        self.assertIn(json.dumps(json.dumps('levy-50')), grammar)
        self.assertNotIn(json.dumps(json.dumps('levy-0')), grammar)
        self.assertIn('set_household_levy', e.action_schema(o)['properties']['order']['enum'])
        self.assertIn(hl.PROMPT, e.prompt(o))
        # Without the field the order is not on the menu and the engine refuses it.
        b = self.base[4]['observations']['c']
        self.assertNotIn('set_household_levy', e.allowed_orders(b))
        with self.assertRaisesRegex(ValueError, 'Order must be one of the listed choices'):
            e.validate(act, b)

    def test_without_the_field_nothing_changes(self):
        plain = config()
        self.assertNotIn('household_levy', plain)
        self.assertEqual(config(levy=False), plain)
        self.assertNotIn('household_levy', json.dumps(self.runs['baseline'][1]))
        self.assertNotIn('Household levy', json.dumps([e.prompt(o) for r in self.base for o in r['observations'].values()]))
        self.assertEqual(e.prepare(e.scenario_state(plain)), plain)
        for bad in (1, 'yes', None, [True]):
            with self.assertRaisesRegex(ValueError, 'household_levy must be a boolean'):
                e.prepare({**e.scenario_state(plain), 'household_levy': bad})
        data = e.scenario_state(plain)
        data.pop('mobility')
        with self.assertRaisesRegex(ValueError, 'household_levy requires mobility'):
            e.prepare({**data, 'household_levy': True})
        # Switched on with no rate set, the levy adds its own book and menu but changes no outcome.
        for b, x in zip(self.base, self.idle):
            self.assertEqual(without_levy(b['after']), without_levy(x['after']), x['turn'])
            self.assertEqual((b['events'], b['decisions']), (x['events'], x['decisions']), x['turn'])
            for s in e.SEATS:
                ob, ox = b['observations'][s], dict(x['observations'][s])
                ox.pop('household_levy')
                ox['targets'] = {k: v for k, v in ox['targets'].items() if k != 'set_household_levy'}
                self.assertEqual(ob, ox, (x['turn'], s))


if __name__ == '__main__':
    unittest.main()
