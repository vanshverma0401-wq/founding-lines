from unittest import TestCase

import engine
from fiscal_overlap_fixture import build, token_inventory


class SimultaneousFiscalSystems(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.shocked=build()
        cls.control=build(shock=False)

    def events(self, replay, n, kind):
        return [x for x in replay['turns'][n-1]['events'] if x['kind']==kind]

    def test_nominal_shock_delays_market_escrow_without_rewriting_routed_trade(self):
        s,c=self.shocked,self.control
        self.assertEqual(s['initial'],c['initial'])
        book=s['turns'][26]['after']['market']['book']
        [order]=book.values()
        self.assertEqual(order['escrow_tokens'],4)
        self.assertEqual(s['turns'][28]['after']['market']['book'],book)
        self.assertNotIn('fuel@4',s['turns'][28]['observations']['d']['targets']['market_ask'])
        self.assertIn('fuel@4',c['turns'][28]['observations']['d']['targets']['market_ask'])
        [fill]=self.events(c,29,'market_filled')
        self.assertEqual((fill['transaction']['price'],fill['transaction']['levy']),(4,1))
        self.assertEqual(c['turns'][28]['after']['market']['workshops']['c']['fuel'],1)
        self.assertEqual(s['turns'][28]['after']['market']['workshops']['c']['fuel'],0)
        [expiry]=self.events(s,31,'market_expired')
        self.assertEqual((expiry['market_order'],expiry['tokens_returned']),(order['id'],4))
        self.assertEqual(s['turns'][30]['after']['market']['workshops']['c']['tokens']-
                         s['turns'][29]['after']['market']['workshops']['c']['tokens'],4)
        self.assertFalse(self.events(s,32,'market_expired'))
        for r in (s,c):
            [cancelled]=self.events(r,14,'cargo_failed')
            self.assertEqual((cancelled['cargo'],cancelled['food_returned'],cancelled['timber_returned']),('offer-012-a',4,8))
            self.assertEqual(self.events(r,14,'customs_assessed'),[])
            [funded]=self.events(r,16,'barter_collateral_reserved')
            self.assertEqual(funded['deltas'],{'food':-4})
            [delivered]=self.events(r,31,'cargo_delivered')
            [customs]=self.events(r,31,'customs_assessed')
            self.assertEqual((delivered['cargo'],customs['cargo'],customs['collected']),('offer-016-a','offer-016-a',4))
            market=r['turns'][30]['after']['market']
            self.assertEqual(market['public_levy'],0 if r is s else 1)
            self.assertEqual(self.events(r,34,'town_shelter_opened')[0]['deltas'],{'shelter':2})
            self.assertEqual(self.events(r,32,'customs_assessed'),[])

    def test_debt_default_repayment_dues_and_hold_are_conservative(self):
        for r in (self.shocked,self.control):
            self.assertEqual(sum(x['deltas']['credit_pool'] for x in self.events(r,25,'credit_funded')),12)
            self.assertEqual(len(self.events(r,28,'credit_issued')),2)
            [freeze]=self.events(r,29,'credit_freeze')
            self.assertEqual(freeze['seat'],None)
            self.assertEqual(self.events(r,29,'credit_issued'),[])
            [payment]=self.events(r,30,'credit_repaid')
            self.assertEqual((payment['seat'],payment['principal'],payment['fee']),('d',4,1))
            [late]=self.events(r,31,'credit_defaulted')
            self.assertEqual((late['seat'],late['principal_lost'],late['quoted_fee_not_received']),('b',4,1))
            self.assertEqual(self.events(r,33,'credit_repaid'),[])
            [dues]=self.events(r,30,'public_dues')
            self.assertEqual((dues['seat'],dues['collected']),('b',2))
            after=r['turns'][-1]['after']
            self.assertEqual(after['revenue']['local']['b']['treasury']['tokens'],8)
            self.assertEqual(after['finance']['pool_tokens'],9)
            self.assertEqual(after['finance']['fees_received'],1)
            self.assertEqual(after['finance']['defaulted_principal'],4)
            for row in r['turns']:
                self.assertEqual(token_inventory(row['before']),48)
                self.assertEqual(token_inventory(row['after']),48)
                self.assertNotIn('loan-028-b',row['observations']['a']['finance']['own_loans'])

    def test_credit_freeze_not_lack_of_backing_blocks_the_third_borrower(self):
        s=self.shocked
        credit_only_control=build(freeze=False)
        self.assertEqual(s['turns'][27]['after']['finance']['pool_tokens'],4)
        self.assertNotIn('line-4',s['turns'][28]['observations']['c']['targets']['credit_borrow'])
        self.assertIn('line-4',credit_only_control['turns'][28]['observations']['c']['targets']['credit_borrow'])
        [issued]=self.events(credit_only_control,29,'credit_issued')
        self.assertEqual((issued['seat'],issued['principal']),('c',4))
        self.assertEqual(token_inventory(credit_only_control['turns'][28]['after']),48)

    def test_worker_independent_resume_preserves_every_hash(self):
        for on,r in ((True,self.shocked),(False,self.control)):
            rebuilt=build(shock=on,restore_at=(13,14,17,27,28,29,30,31,33))
            self.assertEqual(rebuilt['replay_sha256'],r['replay_sha256'])
            self.assertEqual([x['checkpoint_sha256'] for x in rebuilt['turns']],
                             [x['checkpoint_sha256'] for x in r['turns']])
            self.assertTrue(engine.verify(rebuilt))
