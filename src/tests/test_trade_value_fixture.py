import unittest

from trade_value_fixture import case, candidates, PRICES


class TradeValueFixture(unittest.TestCase):
    def test_price_difference_and_complementary_counterquote(self):
        self.assertEqual(len(candidates()),2)

    def test_accept_dispatch_and_delivery_at_both_prices(self):
        for amount in PRICES:
            with self.subTest(amount=amount):
                _, r=case(amount,'accept')
                self.assertEqual(len(r['dispatch']),1)
                self.assertEqual(len(r['delivery']),1)
                self.assertEqual(r['delivery'][0]['food_delivered'],4)
                self.assertEqual(r['delivery'][0]['timber_delivered'],amount)
                self.assertFalse(r['escrow_returns'])

    def test_decline_or_wait_returns_pledge_once_without_delivery(self):
        for amount in PRICES:
            for response in ('decline_barter','none'):
                with self.subTest(amount=amount,response=response):
                    _, r=case(amount,response)
                    self.assertEqual(len(r['escrow_returns']),1)
                    self.assertEqual(len(r['decline']),int(response=='decline_barter'))
                    self.assertFalse(r['dispatch'])
                    self.assertFalse(r['delivery'])


if __name__=='__main__':
    unittest.main()
