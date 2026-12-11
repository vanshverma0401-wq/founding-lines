from concurrent.futures import ThreadPoolExecutor
import unittest
from budget_ledger import Budget

class Reservation(unittest.TestCase):
    def test_concurrent_limits_and_unresolved_billing(self):
        b=Budget('USD',20,100)
        with ThreadPoolExecutor(max_workers=12) as t:
            ok=list(t.map(lambda r:b.reserve(str(r),'USD',5,25),range(40)))
        self.assertEqual(sum(ok),4)
        key=str(ok.index(True))
        b.unknown(key)
        self.assertFalse(b.reserve('retry','USD',1,1))
        self.assertEqual(b.totals()['unresolved'],1)
        self.assertTrue(b.settle(key,'USD',1,7))
        self.assertTrue(b.reserve('retry','USD',4,18))
        with self.assertRaises(ValueError):b.reserve('retry','USD',1,1)
    def test_uncertain_charge_and_currency(self):
        b=Budget('USD',8,40)
        b.reserve('x','USD',2,10)
        with self.assertRaises(ValueError):b.settle('x','EUR',1,4)
        self.assertFalse(b.settle('x','USD',9,12))
        self.assertFalse(b.reserve('z','USD',0,0))
        self.assertEqual(b.totals()['unresolved'],1)
