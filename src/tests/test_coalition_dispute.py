"""A09: competing offers to one seat, a breach by two members at once, then remedy or withdrawal.

Same game in two arms (coalition_dispute_fixture). Up to round 13 both arms are identical;
in round 14 a either accepts c's counter-offer of aid (remedy) or refuses it (withdrawal).
"""
import json
import unittest

import engine as e
from coalition_dispute_fixture import (ANSWER, CHARTER, COUNTER, DUE, OFFER, RELIEF, REPAY, RIVAL, run)


def events(row, seat, kind):
    return [x for x in row['events'] if x['seat'] == seat and x['kind'] == kind]


def charter(row, key=CHARTER):
    return row['after']['federation']['charters'][key]


def member(row, s):
    g = charter(row)['membership'][s]
    return g['status'], g['arrears'], g['paid']


class CoalitionDispute(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.runs = {arm: run(arm) for arm in ('remedy', 'withdrawal')}
        cls.fix = cls.runs['remedy'][1]['turns']
        cls.gone = cls.runs['withdrawal'][1]['turns']

    def test_competing_offers_reach_b_privately_and_only_the_refused_one_closes(self):
        T = self.fix
        a_invite, = events(T[8], 'a', 'federation_invited')
        d_invite, = events(T[8], 'd', 'federation_invited')
        self.assertEqual((a_invite['federation'], a_invite['private_to']), (CHARTER, ['a', 'b', 'c']))
        self.assertEqual((d_invite['federation'], d_invite['private_to']), (RIVAL, ['b', 'd']))
        b = T[9]['observations']['b']
        self.assertEqual(b['targets']['ratify_federation'], [CHARTER, RIVAL])
        self.assertEqual(b['targets']['refuse_federation'], [CHARTER, RIVAL])
        self.assertEqual(T[9]['observations']['c']['targets']['ratify_federation'], [CHARTER])
        self.assertEqual(sorted(T[9]['observations']['a']['federation']['charters']), [CHARTER])
        self.assertEqual(sorted(T[9]['observations']['d']['federation']['charters']), [RIVAL])
        refused, = events(T[9], 'b', 'federation_refused')
        self.assertEqual((refused['federation'], refused['private_to'], refused['deltas']), (RIVAL, ['b', 'd'], {}))
        self.assertEqual(charter(T[9], RIVAL)['status'], 'refused')
        self.assertEqual((charter(T[9])['status'], charter(T[9])['ratified']), ('pending', ['a', 'c']))
        started, = events(T[10], 'a', 'federation_started')
        self.assertEqual((started['next_due'], started['private_to']), (DUE, ['a', 'b', 'c']))
        # Each offer stays with its own parties for the rest of the game, in both arms.
        for T in (self.fix, self.gone):
            for row in T:
                for s in 'ac':
                    self.assertNotIn(RIVAL, json.dumps(row['observations'][s]), (row['turn'], s))
                self.assertNotIn(CHARTER, json.dumps(row['observations']['d']), row['turn'])
                for x in row['events']:
                    if x.get('federation') == RIVAL:
                        self.assertEqual(x['private_to'], ['b', 'd'], row['turn'])

    def test_two_members_breach_the_same_installment(self):
        T = self.fix
        t = T[DUE - 1]
        self.assertEqual(t['decisions']['a']['action']['order'], 'propose_terms')
        self.assertEqual(t['decisions']['c']['action']['order'], 'pay_federation')
        self.assertEqual(t['before']['seats']['c']['food'], 0)
        self.assertEqual(events(t, 'c', 'production')[0]['food'], 0)
        for s in 'ac':
            breach, = events(t, s, 'federation_dues_breached')
            self.assertEqual((breach['private_to'], breach['deltas']), (['a', 'b', 'c'], {}), s)
            self.assertEqual(member(t, s), ('suspended', 2, 0), s)
        self.assertEqual(member(t, 'b'), ('standing', 0, 2))
        self.assertEqual(charter(t)['pool'], 2)
        self.assertEqual(t['after']['seats']['c']['food'], 0)
        nxt = T[DUE]['observations']
        for s in 'ac':
            self.assertEqual(nxt[s]['targets']['settle_federation'], [CHARTER], s)
            self.assertEqual(nxt[s]['targets']['petition_federation'], [], s)
        # With one member in standing nobody can ask for or approve pooled relief.
        self.assertEqual((nxt['b']['targets']['settle_federation'], nxt['b']['targets']['petition_federation']), ([], []))
        # The negotiation is addressed to c alone; the counter replaces a's opening quote.
        offer, = events(t, 'a', 'terms_proposed')
        self.assertEqual((offer['agreement'], offer['quote'], offer['private_to']), (OFFER, 'aid-1', ['a', 'c']))
        counter, = events(T[DUE], 'c', 'terms_countered')
        self.assertEqual((counter['agreement'], counter['quote'], counter['responds_to']), (COUNTER, 'aid-2', OFFER))
        terms = T[DUE]['after']['politics']['terms']
        self.assertEqual((terms[OFFER]['status'], terms[OFFER]['counter']), ('countered', COUNTER))
        self.assertEqual((terms[COUNTER]['debtor'], terms[COUNTER]['beneficiary'], terms[COUNTER]['food']), ('a', 'c', 2))
        self.assertIn(COUNTER, T[ANSWER - 1]['observations']['a']['targets']['accept_terms'])
        for T in (self.fix, self.gone):
            for row in T:
                for s in 'bd':
                    self.assertEqual(row['observations'][s]['politics']['terms'], {}, (row['turn'], s))

    def test_arms_are_the_same_game_until_a_answers_the_counter(self):
        self.assertEqual(self.fix[:ANSWER - 1], self.gone[:ANSWER - 1])
        d1, d2 = self.fix[ANSWER - 1]['decisions'], self.gone[ANSWER - 1]['decisions']
        self.assertEqual({s for s in e.SEATS if d1[s] != d2[s]}, {'a'})
        self.assertEqual((d1['a']['action']['order'], d2['a']['action']['order']), ('accept_terms', 'refuse_terms'))
        self.assertEqual(self.fix[ANSWER - 1]['before'], self.gone[ANSWER - 1]['before'])

    def test_negotiated_aid_pays_cs_arrears_and_restores_its_access(self):
        T = self.fix
        accepted, = events(T[ANSWER - 1], 'a', 'terms_accepted')
        self.assertEqual((accepted['agreement'], accepted['due'], accepted['food'], accepted['debtor']),
                         (COUNTER, [15, 16, 17], 2, 'a'))
        t = T[REPAY - 1]
        self.assertEqual((t['before']['seats']['c']['food'], events(t, 'c', 'production')[0]['food']), (0, 0))
        paid, = events(t, 'a', 'terms_duty_fulfilled')
        self.assertEqual((paid['transfers'], paid['private_to']), ({'a': {'food': -2}, 'c': {'food': 2}}, ['a', 'c']))
        restored, = events(t, 'c', 'federation_standing_restored')
        self.assertEqual((restored['deltas'], restored['private_to']), ({'food': -2, 'federation_pool': 2}, ['a', 'b', 'c']))
        kinds = [x['kind'] for x in t['events'] if x['seat'] in 'ac' and x['kind'] in
                 ('terms_duty_fulfilled', 'federation_standing_restored')]
        self.assertEqual(kinds, ['terms_duty_fulfilled', 'federation_standing_restored'])
        self.assertEqual(charter(t)['membership']['c']['incidents'],
                         [{'turn': DUE, 'status': 'breached', 'food': 0}, {'turn': REPAY, 'status': 'restored', 'food': 2}])
        # a, still suspended, owes no dues while it pays the aid; it repays its own arrears in round 18.
        self.assertEqual([r['turn'] for r in T if events(r, 'a', 'terms_duty_fulfilled')], [15, 16, 17])
        self.assertEqual(T[16]['after']['politics']['terms'][COUNTER]['status'], 'completed')
        self.assertFalse([r['turn'] for r in T[REPAY - 1:17] if events(r, 'a', 'federation_dues_breached')])
        self.assertEqual(member(T[16], 'a'), ('suspended', 2, 0))
        self.assertEqual(events(T[17], 'a', 'federation_standing_restored')[0]['deltas'], {'food': -2, 'federation_pool': 2})
        self.assertEqual({s: member(T[17], s)[0] for s in 'abc'}, {s: 'standing' for s in 'abc'})
        # Restored standing is real access: c asks for pooled relief and the two others grant it.
        self.assertIn(CHARTER, T[18]['observations']['c']['targets']['petition_federation'])
        self.assertEqual(T[20]['observations']['a']['targets']['approve_federation'], [RELIEF])
        relief, = events(T[20], 'c', 'federation_relief_paid')
        self.assertEqual((relief['deltas'], relief['private_to']), ({'food': 3, 'federation_pool': -3}, ['a', 'b', 'c']))
        self.assertEqual(T[20]['after']['federation']['petitions'][RELIEF]['approvals'], ['a', 'b'])

    def test_refused_counter_ends_in_cs_withdrawal_with_its_arrears_uncollected(self):
        T = self.gone
        refused, = events(T[ANSWER - 1], 'a', 'terms_refused')
        self.assertEqual((refused['agreement'], refused['private_to']), (COUNTER, ['a', 'c']))
        self.assertEqual(T[ANSWER - 1]['after']['politics']['terms'][COUNTER]['status'], 'refused')
        self.assertFalse([x for r in T for x in r['events'] if x['kind'].startswith('terms_duty')])
        t = T[REPAY - 1]
        left, = events(t, 'c', 'federation_departed')
        self.assertEqual((left['private_to'], left['deltas']), (['a', 'b', 'c'], {}))
        restored, = events(t, 'a', 'federation_standing_restored')
        self.assertEqual(restored['private_to'], ['a', 'b'])
        for row in T[REPAY - 1:]:
            self.assertEqual(member(row, 'c'), ('left', 2, 0), row['turn'])
            self.assertEqual(charter(row)['status'], 'active', row['turn'])
            self.assertEqual(charter(row)['members'], ['a', 'b', 'c'], row['turn'])
        for row in T[REPAY:]:
            c = row['observations']['c']
            self.assertEqual(c['federation']['charters'], {}, row['turn'])
            for menu in ('pay_federation', 'settle_federation', 'leave_federation', 'petition_federation'):
                self.assertEqual(c['targets'][menu], [], (row['turn'], menu))
            self.assertFalse([x for x in row['events'] if x.get('federation') == CHARTER and 'c' in x['private_to']],
                             row['turn'])
        # The two remaining members carry the charter on; c's departure took nothing from the pool.
        self.assertEqual([r['turn'] for r in T if len(events(r, 'a', 'federation_dues_paid')) and
                          len(events(r, 'b', 'federation_dues_paid'))], [16, 18, 20])
        self.assertEqual(charter(T[-1])['pool'], 2 + 2 + 2 + 4 * 3)
        # In the other arm c farmed again from round 16 too; only the federation accounts differ.
        self.assertEqual(self.fix[REPAY - 1]['after']['seats']['c']['food'], t['after']['seats']['c']['food'])

    def test_food_and_pool_change_only_by_recorded_events(self):
        for arm, (_, r) in self.runs.items():
            for row in r['turns']:
                for s in e.SEATS:
                    acc = 0
                    for x in row['events']:
                        if x['seat'] == s and x['kind'] == 'production':
                            acc += x['food']
                        elif x['seat'] == s and x['kind'] == 'meals':
                            acc -= x['food']
                        elif x['seat'] == s and x['kind'] == 'overflow':
                            acc -= x['food_lost']
                        elif x['seat'] == s:
                            acc += (x.get('deltas') or {}).get('food', 0)
                        acc += (x.get('transfers') or {}).get(s, {}).get('food', 0)
                    self.assertEqual(row['after']['seats'][s]['food'] - row['before']['seats'][s]['food'], acc,
                                     (arm, row['turn'], s))
                fed = row['after']['federation']['charters'].get(CHARTER)
                if fed:
                    old = row['before']['federation']['charters'].get(CHARTER, {'pool': 0})
                    moved = sum((x.get('deltas') or {}).get('federation_pool', 0) for x in row['events']
                                if x.get('federation') == CHARTER)
                    self.assertEqual(fed['pool'] - old['pool'], moved, (arm, row['turn']))
            end = charter(r['turns'][-1])
            granted = sum(3 for q in r['turns'][-1]['after']['federation']['petitions'].values() if q['status'] == 'granted')
            self.assertEqual(end['pool'], sum(g['paid'] for g in end['membership'].values()) - granted, arm)

    def test_exact_restart_at_the_breach_and_at_the_answer(self):
        for arm, (cfg, r) in self.runs.items():
            for cut in (DUE - 1, ANSWER - 1):
                w = e.resume(cfg, json.loads(json.dumps(r['turns'][:cut])))
                self.assertEqual(w, r['turns'][cut]['before'], (arm, cut))
            self.assertEqual(run(arm, resume_at=ANSWER - 1)[1]['turns'], r['turns'], arm)


if __name__ == '__main__':
    unittest.main()
