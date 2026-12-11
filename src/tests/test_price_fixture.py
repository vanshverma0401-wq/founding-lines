from unittest import TestCase
from price_fixture import fixture
from earth_scenario import generate, authored
import engine


class GameEconomyEvidence(TestCase):
    def test_same_commands_different_price_clearance_and_no_created_money(self):
        a,b=fixture(),fixture(False)
        self.assertEqual([n['decisions'] for n in a['turns']],[n['decisions'] for n in b['turns']])
        def fills(r):return [x['transaction'] for t in r['turns'] for x in t['events'] if x['kind']=='market_filled']
        self.assertEqual([(v['turn'],v['price']) for v in fills(a)],[(3,4)])
        self.assertEqual([(v['turn'],v['price']) for v in fills(b)],[(2,2),(3,4)])
        for r in (a,b):
            for t in r['turns']:
                m=t['after']['market']
                self.assertEqual(sum(x['tokens'] for x in m['workshops'].values())+m['public_levy']+
                                 sum(x['escrow_tokens'] for x in m['book'].values()),48)
        self.assertEqual(a['turns'][1]['observations']['b']['market']['maximum_affordable_minimum_lots'],2)

    def test_earth_coast_runs_distinct_real_port_supply_and_once_only_customs(self):
        sc=generate();self.assertEqual(sc,generate())
        c=engine.prepare(sc)
        self.assertEqual(len(c['transport']['sea_tiles']),141)
        r=authored();self.assertEqual(r['scenario'],sc)
        pairs=[(t['turn'],v) for t in r['turns'] for v in t['events'] if v['kind']=='customs_assessed']
        self.assertEqual(len(pairs),1)
        turn,v=pairs[0];self.assertEqual((turn,v['delivered'],v['collected'],v['private_to']),(54,4,2,['a','b']))
        self.assertEqual(r['turns'][-1]['after']['revenue']['local']['b']['treasury']['food'],2)
