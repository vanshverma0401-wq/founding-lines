"""A06: competing claims on the same money in the same round, settled exactly once.

Three branches of the fiscal overlap game (shocked prices, a credit freeze, customs, dues, a
funded barter and a common credit pool), each one order apart:
  base   - b and d borrow 4 each in round 28; d repays, b misses its due round 31 and defaults.
  crowd  - c also applies in round 28, for 6: together the three ask 14 of a 12-token pool.
  ontime - b repays on its due round 31, the round the pool sweeps for defaults, alongside a
           shocked bid's refund, a cargo delivery and its customs.
"""
import unittest

from fiscal_overlap_fixture import build, token_inventory
from revenue import RULES as REVENUE

CROWD = {28: {'c': ('credit_borrow', 'line-6', 0)}}
ONTIME = {31: {'b': ('credit_repay', 'loan-028-b', 0)}}
REASON = 'simultaneous applications exceed existing pool backing'


def events(r, n, kind, seat=None):
    return [x for x in r['turns'][n - 1]['events'] if x['kind'] == kind and (seat is None or x['seat'] == seat)]


def every(r, kind):
    return [(t['turn'], x) for t in r['turns'] for x in t['events'] if x['kind'] == kind]


class FiscalClaims(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = build()
        cls.crowd = build(extra=CROWD)
        cls.ontime = build(extra=ONTIME)

    def test_branches_match_until_their_one_extra_order(self):
        for r, (turn, seat) in ((self.crowd, (28, 'c')), (self.ontime, (31, 'b'))):
            self.assertEqual(r['turns'][:turn - 1], self.base['turns'][:turn - 1])
            here = r['turns'][turn - 1]['decisions']; there = self.base['turns'][turn - 1]['decisions']
            self.assertEqual({s for s in here if here[s] != there[s]}, {seat})

    def test_competing_borrowers_are_all_refused_when_together_they_exceed_the_pool(self):
        r = self.crowd
        self.assertEqual(r['turns'][27]['before']['finance']['pool_tokens'], 12)
        refused = [(x['seat'], x['order'], x['reason']) for x in events(r, 28, 'order_deferred') if x['order'] == 'credit_borrow']
        self.assertEqual(refused, [(s, 'credit_borrow', REASON) for s in 'bcd'])
        # Without c's larger request the same pool honoured b and d.
        self.assertEqual([x['seat'] for x in events(self.base, 28, 'credit_issued')], ['b', 'd'])
        self.assertEqual(every(r, 'credit_issued'), [])
        self.assertEqual([t['after']['finance']['pool_tokens'] for t in r['turns'][24:]], [12] * 12)
        for s in 'bcd':  # no tokens reach any applicant
            self.assertEqual(r['turns'][27]['after']['market']['workshops'][s]['tokens'],
                             r['turns'][27]['before']['market']['workshops'][s]['tokens'], s)
        # Commitments that depended on those loans fail instead of paying anything.
        self.assertEqual([x['reason'] for x in events(r, 30, 'order_deferred', 'd')], ['credit target or funds unavailable at decision time'])
        self.assertEqual(every(r, 'credit_repaid') + every(r, 'credit_defaulted'), [])
        f = r['turns'][-1]['after']['finance']
        self.assertEqual((f['fees_received'], f['defaulted_principal']), (0, 0))

    def test_repayment_on_the_due_round_settles_before_the_default_sweep(self):
        r, b = self.ontime, self.base
        [paid] = events(r, 31, 'credit_repaid', 'b')
        self.assertEqual((paid['loan'], paid['deltas'], paid['private_to']), ('loan-028-b', {'tokens': -5, 'credit_pool': 5}, ['b']))
        self.assertEqual(every(r, 'credit_defaulted'), [])
        [late] = events(b, 31, 'credit_defaulted', 'b')
        self.assertEqual((late['principal_lost'], late['cooldown_until']), (4, 34))
        self.assertEqual((r['turns'][-1]['after']['finance']['cooldown_until']['b'], b['turns'][-1]['after']['finance']['cooldown_until']['b']), (0, 34))
        # The same round also refunds c's price-shocked bid and delivers a's cargo with its customs, once each.
        for arm in (r, b):
            [refund] = events(arm, 31, 'market_expired', 'c')
            self.assertEqual(refund['tokens_returned'], 4)
            self.assertEqual(len(events(arm, 31, 'cargo_delivered')), 1)
            [customs] = events(arm, 31, 'customs_assessed')
            self.assertEqual(customs['collected'], 4)
        f, g = r['turns'][-1]['after']['finance'], b['turns'][-1]['after']['finance']
        self.assertEqual((f['pool_tokens'], f['fees_received'], f['defaulted_principal']), (14, 2, 0))
        self.assertEqual((g['pool_tokens'], g['fees_received'], g['defaulted_principal']), (9, 1, 4))
        # Paying the debt leaves b less to give in dues: dues take only what is above the protected floor.
        floor = REVENUE['private_token_floor']
        for arm, collected in ((r, 1), (b, 2)):
            [dues] = events(arm, 33, 'public_dues', 'b')
            held = arm['turns'][32]['before']['market']['workshops']['b']['tokens']
            self.assertEqual(dues['collected'], min(dues['assessed'], max(0, held - floor)))
            self.assertEqual(dues['collected'], collected)

    def test_every_claim_closes_exactly_once_and_every_token_is_kept(self):
        for r in (self.base, self.crowd, self.ontime):
            closes = [x['loan'] for _, x in every(r, 'credit_repaid') + every(r, 'credit_defaulted')]
            self.assertEqual(sorted(closes), sorted(x['loan'] for _, x in every(r, 'credit_issued')))
            ended = [x['market_order'] for _, x in every(r, 'market_expired') + every(r, 'market_canceled')]
            self.assertEqual(len(ended), len(set(ended)))
            delivered = [x['cargo'] for _, x in every(r, 'cargo_delivered')]
            self.assertEqual(len(delivered), len(set(delivered)))
            for row in r['turns']:
                self.assertEqual(token_inventory(row['before']), 48)
                self.assertEqual(token_inventory(row['after']), 48)
                moved = sum((x.get('deltas') or {}).get('credit_pool', 0) for x in row['events'])
                self.assertEqual(row['after']['finance']['pool_tokens'] - row['before']['finance']['pool_tokens'], moved, row['turn'])

    def test_loans_stay_private_to_their_borrower(self):
        for r in (self.base, self.ontime):
            for row in r['turns']:
                for s, obs in row['observations'].items():
                    own = obs['finance']['own_loans']
                    self.assertTrue(all(x['borrower'] == s for x in (own.values() if isinstance(own, dict) else own)), (row['turn'], s))
            for _, x in every(r, 'credit_issued') + every(r, 'credit_repaid') + every(r, 'credit_defaulted'):
                self.assertEqual(x['private_to'], [x['seat']])

    def test_exact_restart_around_the_claims(self):
        for extra, r in ((CROWD, self.crowd), (ONTIME, self.ontime)):
            again = build(extra=extra, restore_at=(27, 28, 30, 31))
            self.assertEqual(again['replay_sha256'], r['replay_sha256'])


if __name__ == '__main__':
    unittest.main()
