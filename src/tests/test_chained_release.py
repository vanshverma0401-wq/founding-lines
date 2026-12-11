from copy import deepcopy
import unittest

import chained_release_fixture as f
import engine


SEEDS=(132422,998144)


def kinds(r,turn,k,seat=None):
    return [x for x in r['turns'][turn-1]['events'] if x['kind']==k and
            (seat is None or x['seat']==seat)]


class ChainedRelease(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.routes={(s,k):f.freight(k,s) for s in SEEDS for k in f.ROUTES}
        cls.deals={(s,k):f.partner(k,s) for s in SEEDS for k in ('honored','missed')}

    def test_inventory_and_visibility_from_live_legal_menu_not_future_state(self):
        for (seed,kind),r in self.routes.items():
            self.assertIn(f.CARGO,r['turns'][7]['observations']['a']['targets']['accept'])
            packet=kinds(r,8,'cargo_dispatched')[0]
            self.assertEqual((packet['food_reserved'],packet['timber_reserved'],packet['eta_turn']),(6,8,22))
            self.assertEqual(packet['private_to'],['a','c'])
            self.assertFalse(r['turns'][20]['observations']['a']['infrastructure']['shock_now'])
            self.assertTrue(r['turns'][21]['observations']['a']['infrastructure']['shock_now'])
            for row in r['turns']:
                for s in ('b','d'):
                    self.assertNotIn(f.CARGO,row['observations'][s]['civic']['cargo'])
                    self.assertNotIn(f.CARGO,row['observations'][s]['affordances']['barter_offers'])
            if kind=='interrupted':
                receipt=kinds(r,9,'cargo_failed')[0]
                self.assertEqual((receipt['food_returned'],receipt['timber_returned']),(6,8))
                self.assertEqual(receipt['private_to'],['a','c'])
                self.assertEqual(r['turns'][-1]['after']['civic']['cargo'][f.CARGO]['status'],'failed')
            else:
                receipt=kinds(r,22,'cargo_delivered')[0]
                self.assertEqual((receipt['food_delivered'],receipt['timber_delivered']),(6,8))
                self.assertEqual(receipt['private_to'],['a','c'])
                self.assertEqual(r['turns'][-1]['after']['civic']['cargo'][f.CARGO]['status'],'delivered')

    def test_real_arrival_enables_paid_recovery_and_production_under_matched_orders(self):
        for seed in SEEDS:
            yes=self.routes[seed,'completed'];no=self.routes[seed,'interrupted']
            for r in (yes,no):
                self.assertEqual(r['turns'][20]['after']['seats']['a']['timber'],0)
                self.assertTrue(kinds(r,22,'service_fault','a'))
                self.assertTrue(kinds(r,24,'service_repaired','a'))
            self.assertEqual(yes['turns'][22]['decisions'],no['turns'][22]['decisions'])
            self.assertEqual(yes['turns'][22]['observations']['a']['own']['timber'],8)
            self.assertEqual(no['turns'][22]['observations']['a']['own']['timber'],0)
            self.assertEqual(kinds(yes,23,'road_maintained','a')[0]['timber_paid'],1)
            self.assertTrue(kinds(no,23,'order_deferred','a'))
            self.assertEqual(kinds(yes,24,'mill_produced','a')[0]['deltas'],{'timber':-2,'boards':1})
            self.assertEqual(kinds(yes,24,'joinery_produced','a')[0]['deltas'],{'boards':-1,'tools':1})
            self.assertTrue(yes['turns'][23]['after']['infrastructure']['a']['hub']['online'])
            self.assertFalse(no['turns'][23]['after']['infrastructure']['a']['hub']['online'])
            self.assertFalse(kinds(no,24,'service_paid','a'))
            self.assertFalse(kinds(no,24,'joinery_produced','a'))
            self.assertFalse(kinds(yes,27,'service_paid','a')) # stock remains finite

    def test_actual_first_contact_and_addressed_covenant_has_household_consequence(self):
        for seed in SEEDS:
            yes=self.deals[seed,'honored'];no=self.deals[seed,'missed']
            self.assertEqual(yes['turns'][:4],no['turns'][:4])
            self.assertNotIn('c',yes['turns'][0]['observations']['a']['contacts'])
            self.assertIn('c@4:2',yes['turns'][2]['observations']['a']['targets']['offer_covenant'])
            self.assertIn('covenant-003-a',yes['turns'][3]['observations']['c']['targets']['accept_covenant'])
            self.assertNotIn('covenant-003-a',yes['turns'][3]['observations']['b']['diplomacy']['covenants'])
            keep=kinds(yes,5,'covenant_fulfilled','a')[0]
            self.assertEqual(keep['transfers'],{'a':{'food':-4},'c':{'food':4}})
            self.assertEqual(keep['private_to'],['a','c'])
            self.assertTrue(kinds(no,5,'covenant_breached','a'))
            agreed,missed=(kinds(r,5,'meals','c')[0] for r in (yes,no))
            self.assertEqual((agreed['unfed'],agreed['public_food']),(0,2))
            self.assertEqual((missed['unfed'],missed['public_food']),(3,3))
            self.assertEqual(yes['turns'][4]['after']['civic']['reserves']['c']['food'],1)
            self.assertEqual(no['turns'][4]['after']['civic']['reserves']['c']['food'],0)
            self.assertTrue(kinds(no,6,'covenant_fulfilled','a'))

    def test_restart_through_reserved_goods_and_accepted_agreement(self):
        for registry,at in ((self.routes,8),(self.deals,4)):
            for r in registry.values():
                cfg=engine.prepare(r['scenario']);partial=r['turns'][:at]
                w=engine.resume(cfg,partial)
                self.assertEqual(w,partial[-1]['after'])
                self.assertEqual(engine.record(cfg,w,r['turns'][at]['decisions'],at),r['turns'][at])
                tampered=deepcopy(partial);tampered[-1]['after']['seats']['a']['timber']+=1
                with self.assertRaisesRegex(ValueError,'deterministic resolution'):engine.resume(cfg,tampered)
