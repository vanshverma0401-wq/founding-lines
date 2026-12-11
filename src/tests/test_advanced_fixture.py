import unittest
from advanced_fixture import fixture


class RealAdvancedFixture(unittest.TestCase):
    def test_water_rights_reallocate_one_token_and_match_stock(self):
        a=fixture(False,True);b=fixture(False,False);c=fixture(True,False)
        def grants(r):
            return {x['seat']:x['food_bonus'] for x in r['turns'][4]['events'] if x['kind']=='watershed_harvest'}
        self.assertEqual(grants(a),{'a':2,'c':0})
        self.assertEqual(grants(b),{'a':0,'c':2})
        self.assertEqual(grants(c),grants(b))
        for d in (a,b,c):
            ev=[x for t in d['turns'] for x in t['events']]
            self.assertEqual(sum(e['kind']=='market_filled' for e in ev),2)
            self.assertEqual(sum(e['kind']=='goods_crafted' for e in ev),2)
            self.assertEqual(sum(e['kind']=='market_canceled' for e in ev),1)
            self.assertEqual(sum(e['kind']=='market_expired' for e in ev),1)
            self.assertEqual(d['turns'][-1]['after']['market']['public_levy'],2)
