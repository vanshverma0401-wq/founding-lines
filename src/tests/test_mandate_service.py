"""P07: an election, a town treasury grant, a failed majority and the service that does or does not follow.

Same game in two arms (town_budget_compacts_fixture). Each town elects delegates; town c funds
its works budget (round 10); a's delegate asks c for a grant. After a's delegate changes in the
round-14 election, a renews the request (round 15) and c grants it (round 16), paying for a
shelter wing that a builds in rounds 17-19.
  paid     c renominates before round 14 and keeps an elected delegate
  lapsed   c nominates no one, so its round-14 election has no majority (caretaker)
The tied-vote form of no majority is tested in test_government_forms.
"""
import json
import unittest

import engine
from town_budget_compacts_fixture import A, C, FIRST, SECOND, fixture

ELECTION, RENEW, GRANT = 14, 15, 16


def events(row, seat, kind):
    return [x for x in row['events'] if x['seat'] == seat and x['kind'] == kind]


class MandateService(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.paid = fixture('paid')['turns']
        cls.lapsed = fixture('lapsed')['turns']

    def test_the_arms_differ_only_by_c_not_renominating(self):
        self.assertEqual(self.paid[:11], self.lapsed[:11])
        d1, d2 = self.paid[11]['decisions'], self.lapsed[11]['decisions']
        self.assertEqual({s for s in engine.SEATS if d1[s] != d2[s]}, {'c'})
        self.assertEqual((d1['c']['action']['order'], d2['c']['action']['order']), ('nominate_delegate', 'none'))

    def test_no_majority_blocks_the_grant_and_the_money_stays(self):
        for arm, T in (('paid', self.paid), ('lapsed', self.lapsed)):
            vote = {s: events(T[ELECTION - 1], s, 'municipal_election')[0] for s in 'ac'}
            self.assertEqual(vote['a']['leadership_after'], 'a-hearth', arm)
            self.assertEqual(len(events(T[ELECTION - 1], 'a', 'works_compact_superseded')), 1, arm)
            self.assertEqual(T[ELECTION - 1]['after']['town_budget_compacts']['requests'][FIRST]['status'], 'superseded', arm)
            self.assertEqual(T[ELECTION - 1]['after']['town_services'][C]['cash'], 4, arm)
            grant = T[GRANT - 1]
            outsider, = events(grant, 'd', 'works_compact_deferred')
            self.assertEqual(outsider['private_to'], ['d'], arm)
        # Paid: an elected c grants the renewed request and its budget leaves for a's town.
        T = self.paid
        self.assertEqual(events(T[ELECTION - 1], 'c', 'municipal_election')[0]['leadership_after'], 'c-hearth')
        self.assertTrue(events(T[RENEW - 1], 'a', 'works_compact_requested'))
        self.assertEqual(T[GRANT - 1]['observations']['c']['targets']['grant_works_compact'], [SECOND + '@' + C])
        paid, = events(T[GRANT - 1], 'c', 'works_compact_paid')
        self.assertEqual(paid['private_to'], ['a', 'c'])
        end = T[-1]['after']['town_services']
        self.assertEqual((end[C]['cash'], end[C]['compact_out'], end[A]['spent']), (0, 4, 4))
        # Lapsed: c's election finds no majority; nobody in c may disburse, and the 4 timber stay put.
        T = self.lapsed
        caretaker, = events(T[ELECTION - 1], 'c', 'municipal_election')
        self.assertIsNone(caretaker['leadership_after'])
        self.assertIsNone(T[ELECTION - 1]['after']['land_governance']['c']['leader'])
        refused, = events(T[RENEW - 1], 'a', 'works_compact_deferred')
        self.assertEqual((refused['private_to'], refused['deltas']), (['a'], {}))
        self.assertNotIn(SECOND, T[-1]['after']['town_budget_compacts']['requests'])
        self.assertEqual(T[GRANT - 1]['observations']['c']['targets']['grant_works_compact'], [])
        self.assertEqual(T[GRANT - 1]['decisions']['c']['action']['order'], 'grant_works_compact')
        blocked, = events(T[GRANT - 1], 'c', 'works_compact_deferred')
        self.assertEqual((blocked['private_to'], blocked['deltas']), (['c'], {}))
        for row in T[ELECTION - 1:]:
            self.assertEqual(row['after']['town_services'][C]['cash'], 4, row['turn'])
            self.assertNotIn('compact_out', row['after']['town_services'][C], row['turn'])
            self.assertNotIn(A, row['after']['town_services'], row['turn'])

    def test_the_service_follows_only_the_lawful_grant(self):
        paid, lapsed = self.paid, self.lapsed
        reserved, = events(paid[16], 'a', 'town_shelter_reserved')
        self.assertEqual(reserved['deltas'], {'town_budget': -4, 'shelter_escrow': 4})
        self.assertEqual([r['turn'] for r in paid if events(r, 'a', 'town_shelter_worked')], [18, 19])
        opened, = events(paid[18], 'a', 'town_shelter_opened')
        self.assertEqual(opened['deltas'], {'shelter': 2})
        self.assertEqual(paid[-1]['after']['town_services'][A]['wing'], {'opened': 19, 'status': 'online'})
        # Every town is in caretaker status from round 19, yet a wing already paid for still opens.
        for s in 'ac':
            self.assertIsNone(paid[18]['after']['land_governance'][s]['leader'], s)
        self.assertEqual([x['kind'] for x in paid[18]['events'] if x['seat'] == 'a' and x['kind'] in
                          ('municipal_election', 'town_shelter_worked', 'town_shelter_opened')],
                         ['municipal_election', 'town_shelter_worked', 'town_shelter_opened'])
        # Without the grant the same orders are refused and no wing is ever built.
        start, = events(lapsed[16], 'a', 'town_works_deferred')
        self.assertEqual((start['order'], start['deltas']), ('start_shelter_wing', {}))
        for n in (18, 19):
            self.assertEqual([x['order'] for x in events(lapsed[n - 1], 'a', 'town_works_deferred')], ['work_shelter_wing'], n)
        self.assertFalse([x for r in lapsed for x in r['events'] if x['kind'].startswith('town_shelter')])
        for n in (19, 20, 21):
            gap = paid[n - 1]['after']['seats']['a']['shelter'] - lapsed[n - 1]['after']['seats']['a']['shelter']
            self.assertEqual(gap, 2, n)
        self.assertEqual(paid[17]['after']['seats']['a']['shelter'], lapsed[17]['after']['seats']['a']['shelter'])

    def test_outsiders_see_nothing_and_restart_is_exact(self):
        for r in self.lapsed:
            self.assertEqual(r['observations']['b']['town_budget_compacts']['requests'], {}, r['turn'])
            self.assertNotIn(FIRST, json.dumps(r['observations']['b']), r['turn'])
        self.assertEqual(fixture('lapsed', resume_at=ELECTION - 1)['turns'], self.lapsed)


if __name__ == '__main__':
    unittest.main()
