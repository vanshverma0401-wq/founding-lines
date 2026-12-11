"""Independent authored, two-path industry resupply and utility verification."""
from collections import Counter
import json
import unittest

import engine
from a05_flow_fixture import run, ORDER_CARGO
from completion_contract_audit import check_inventory, check_civic_transitions


def events(t,kind,s='a'):
    return [x for x in t['events'] if x['kind']==kind and x['seat']==s]


class IntegratedA05Flow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.good,cls.bad=run(),run(disrupted=True)

    def test_same_choices_until_arrival_and_private_dispatched_trade(self):
        a,b=self.good,self.bad
        self.assertEqual(a['turns'][:8],b['turns'][:8])
        for x,y in zip(a['turns'],b['turns']):
            self.assertEqual(x['decisions'],y['decisions'])
        for r in (a,b):
            offer=r['turns'][6];dispatch=r['turns'][7]
            self.assertIn('a@4:8',offer['observations']['c']['targets']['offer_timber'])
            self.assertIn(ORDER_CARGO,dispatch['observations']['a']['targets']['accept'])
            self.assertNotIn(ORDER_CARGO,dispatch['observations']['d']['targets']['accept'])
            e,=events(dispatch,'cargo_dispatched')
            self.assertEqual((e['food_reserved'],e['timber_reserved'],e['eta_turn'],e['private_to']),(4,8,22,['a','c']))
            for t in r['turns']:
                for s in 'bd':
                    self.assertNotIn(ORDER_CARGO,t['observations'][s]['civic']['cargo'])
                    self.assertFalse(any(x['id']==ORDER_CARGO for x in t['observations'][s]['offers']))
                for evt in (x for x in t['events'] if x.get('cargo')==ORDER_CARGO):
                    self.assertEqual(evt['private_to'],['a','c'])
        got,=events(a['turns'][21],'cargo_delivered')
        back,=events(b['turns'][8],'cargo_failed')
        self.assertEqual((got['food_delivered'],got['timber_delivered']),(4,8))
        self.assertEqual((back['food_returned'],back['timber_returned']),(4,8))
        for r,k in [(a,'cargo_delivered'),(b,'cargo_failed')]:
            counts=Counter(x['kind'] for t in r['turns'] for x in t['events'] if x.get('cargo')==ORDER_CARGO)
            self.assertEqual((counts['cargo_dispatched'],counts[k],counts['cargo_delivered']+counts['cargo_failed']),(1,1,1))

    def test_extraction_craft_power_downstream_and_maintenance(self):
        a,b=(self.good['turns'],self.bad['turns'])
        draw=sum(-x['stock_delta'] for t in a for x in events(t,'forest_stock_drawn','c') if t['turn']<=8)
        self.assertGreaterEqual(draw,8)
        craft,=events(a[8],'goods_crafted')
        self.assertEqual((craft['inputs'],craft['outputs']),({'timber':2},{'fuel':2}))
        for rows in (a,b):
            self.assertTrue(events(rows[20],'service_fault'))
            self.assertFalse(events(rows[20],'service_paid'))
            self.assertFalse(events(rows[20],'mill_produced'))
            sale=rows[21]['observations']['a']
            self.assertIn('hub-a',sale['targets']['repair_hub'])
            self.assertEqual(events(rows[21],'service_repaired')[0]['deltas'],{'tools':-1})
            self.assertEqual(events(rows[21],'service_paid')[0]['deltas'],{'fuel':-1})
            self.assertTrue(events(rows[24],'road_worn'))
            self.assertFalse(events(rows[24],'service_paid'))
            self.assertEqual(events(rows[25],'road_maintained')[0]['timber_paid'],1)
            self.assertTrue(all(t['decisions']['a']['action']['wood']==0 for t in rows[20:]))
        self.assertTrue(events(a[22],'mill_produced'));self.assertFalse(events(b[22],'mill_produced'))
        self.assertTrue(events(a[23],'goods_crafted'));self.assertTrue(events(b[23],'order_deferred'))
        self.assertTrue(events(a[25],'joinery_produced'));self.assertFalse(events(b[25],'joinery_produced'))
        self.assertFalse(events(b[25],'service_paid'))  # repaired network, but no affordable inputs
        self.assertEqual([x[-1]['after']['market']['workshops']['a']['tools'] for x in (a,b)],[5,2])

    def test_each_turn_balances_accounts_and_restarts_pending_and_faulted(self):
        for r in (self.good,self.bad):
            c=engine.prepare(r['scenario'])
            for t in r['turns']:
                check_inventory(t,engine.SEATS,c['rules'])
                check_civic_transitions(t,{q['id']:q for q in r['tiles']})
                for s in engine.SEATS:
                    net=Counter()
                    for x in t['events']:
                        if x['seat']!=s:continue
                        if x['kind']=='goods_crafted':
                            net.subtract(x['inputs']);net.update(x['outputs'])
                        else:net.update(x.get('deltas',{}))
                    for k in ('fuel','tools'):
                        self.assertEqual(t['after']['market']['workshops'][s][k]-t['before']['market']['workshops'][s][k],net[k])
                    self.assertEqual(t['after']['infrastructure'][s]['boards']-t['before']['infrastructure'][s]['boards'],net['boards'])
            for n in (8,21,25):
                w=json.loads(json.dumps(engine.resume(c,r['turns'][:n])))
                self.assertEqual(engine.digest(w),r['turns'][n-1]['checkpoint_sha256'])
                for old in r['turns'][n:]:
                    fresh=engine.record(c,w,old['decisions'],old['turn']-1)
                    self.assertEqual(fresh,old)
                    w=fresh['after']
