from copy import deepcopy
import json
import unittest

import engine
from orders import model_grammar
from operational_relief_fixture import steps, setup, ID
import transport
from transport_fixture import fixture as legacy_fixture


def events(replay,kind,seat=None):
    return [(t['turn'],e) for t in replay['turns'] for e in t['events']
            if e['kind']==kind and (seat is None or e['seat']==seat)]


class OperationalRelief(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.relief=steps('relief')
        cls.ordinary=steps('ordinary')
        cls.decline=steps('decline')
        cls.clear=steps('relief',False)

    def test_dispatch_delay_and_private_net_reserve_feeds_households(self):
        (held_round,held),=events(self.relief,'freight_held')
        (arrival_round,arrival),=events(self.relief,'freight_delivered')
        self.assertEqual((held_round,arrival_round),(11,15))
        self.assertEqual(held['deltas'],{})
        self.assertEqual(arrival['deltas'],{'food':4,'freight_food':-4})
        (tax_round,tax),=events(self.relief,'customs_assessed','b')
        (admission_round,admission),=events(self.relief,'freight_relief_admitted')
        self.assertEqual((tax_round,admission_round,tax['collected'],admission['public_food']),(15,15,1,3))
        self.assertEqual(admission['deltas'],{'food':-3,'public_food':3})
        self.assertEqual(admission['private_to'],['b'])
        shortage=[]
        for arm in (self.relief,self.ordinary,self.decline):
            meals=dict(events(arm,'meals','b'))
            shortage.append(meals[15]['unfed'])
            self.assertEqual(meals[16]['unfed'],0)
        self.assertEqual(shortage,[5,6,8])
        (release_turn,release),=events(self.relief,'household_reserve_release','b')
        self.assertEqual((release_turn,release['public_food']),(15,3))
        self.assertTrue(events(self.decline,'freight_declined'))
        self.assertFalse(events(self.decline,'freight_dispatched'))
        self.assertFalse(events(self.decline,'freight_delivered'))
        self.assertEqual(self.relief['turns'][10]['after']['transport']['freight'][ID]['food_reserved'],4)

    def test_clear_route_arrives_early_but_hold_policy_banks_for_drought(self):
        (admission_round,admission),=events(self.clear,'freight_relief_admitted')
        self.assertEqual(admission_round,14)
        self.assertEqual(admission['public_food'],3)
        self.assertEqual(self.clear['turns'][13]['after']['civic']['reserves']['b'],{'food':3,'policy':'hold'})
        self.assertEqual(events(self.clear,'household_reserve_release','b')[0][0],15)
        self.assertEqual(self.clear['turns'][14]['after']['civic']['reserves']['b']['food'],0)

    def test_private_legal_choice_and_exact_round_trip(self):
        observations=self.relief['turns'][8]['observations']
        for s in 'abcd':
            o=observations[s]
            self.assertEqual(o['targets'][transport.RELIEF_ORDER],[ID] if s=='b' else [])
            self.assertEqual(ID in model_grammar(o,engine.allowed_orders(o)),s=='b')
            if s in 'cd':
                self.assertNotIn(ID,engine.prompt(o))
        for r in (self.relief,self.ordinary,self.decline,self.clear):
            engine.verify(json.loads(json.dumps(r,sort_keys=True)))
        old=legacy_fixture()
        self.assertNotIn('reserve_freight',old['scenario']['transport'])
        self.assertTrue(all('relief_admitted_turn' not in x
                            for t in old['turns'] for x in t['after']['transport']['freight'].values()))

    def test_capacity_remainder_and_no_duplicate_admission(self):
        now=15;r=self.relief['turns'][now-1]
        before=deepcopy(r['before']);out=deepcopy(r['after'])
        row=out['transport']['freight'][ID]
        del row['relief_admitted_turn']
        out['seats']['b']['food']=9
        out['civic']['reserves']['b']['food']=23
        es=[]
        ev=lambda kind,s,text,**data:es.append((kind,s,data))
        transport.admit_relief(before,out,now,ev)
        transport.admit_relief(before,out,now,ev)
        (kind,seat,e),=es
        self.assertEqual((kind,seat,e['public_food'],e['private_remainder']),('freight_relief_admitted','b',1,2))
        self.assertEqual((out['civic']['reserves']['b']['food'],out['seats']['b']['food']),(24,8))

    def test_reserve_configuration_requires_civic_and_society(self):
        raw=engine.scenario_state(setup())
        for k in ('civic','society'):
            with self.subTest(requirement=k),self.assertRaisesRegex(ValueError,'requires civic reserves and households'):
                engine.prepare({**raw,'market':False,'revenue':False,k:False})
