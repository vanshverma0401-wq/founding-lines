"""Exact neutral territorial expansion checks under the opt-in contract."""
from copy import deepcopy
import unittest

import engine
from fixture import order
from orders import OrderTargetError, interpret, model_grammar


class ExpansionContract(unittest.TestCase):
    def setUp(self):
        self.raw=engine.scenario_state(engine.load_config())
        self.raw['expansion_contract']=1
        self.c=engine.prepare(self.raw)
        self.w=engine.start(self.c)

    def execute(self,action,c=None,w=None):
        return engine.resolve(self.c if c is None else c,self.w if w is None else w,
                     {s:action if s=='a' else order() for s in engine.SEATS},0)

    def observe(self,w=None):
        return engine.observe(self.c,self.w if w is None else w,'a',0)

    def event(self,events):
        return next(e for e in events if e['kind']=='order_deferred' and e['seat']=='a')

    def test_valid_expansion_uses_same_turn_wood_and_does_not_spend_effort_twice(self):
        self.w['seats']['a']['timber']=1
        a=order('expand','t-06-05',farm=8,effort=2)
        o=self.observe()
        self.assertEqual(interpret(a,o),a)
        self.assertIn(a['target'],o['targets']['expand'])
        self.assertEqual((o['expansion_contract']['minimum_effort'],o['expansion_contract']['timber_cost'],
                          o['expansion_contract']['opening_timber']),(2,3,1))
        self.assertIn('pay 3 timber at claim resolution',engine.prompt(o))
        self.assertIn('Current timber is 1',engine.prompt(o))
        nl=next(line for line in model_grammar(o,engine.allowed_orders(o)).splitlines() if r'\"expand\"' in line)
        self.assertTrue(nl.endswith('work-2'))
        after,events=self.execute(a)
        self.assertEqual(after['ownership']['t-06-05'],'a')
        self.assertEqual(after['seats']['a']['timber'],0)
        self.assertEqual(len([e for e in events if e['seat']=='a' and e['kind']=='expanded']),1)

    def test_stale_target_not_listed_or_exposed_to_opponent(self):
        target='t-06-05'
        self.w=deepcopy(self.w)
        self.w['memory']['a'][target]['last_seen']=-1
        o=self.observe()
        self.assertNotIn(target,o['targets']['expand'])
        a=order('expand',target,farm=8,effort=2)
        with self.assertRaisesRegex(OrderTargetError,'stale'):
            interpret(a,o)
        after,events=self.execute(a);e=self.event(events)
        self.assertEqual(e['reason_code'],'target_stale')
        self.assertEqual((e['private_to'],e['target_listed']),(['a'],False))
        self.assertNotIn(target,after['ownership'])

    def test_unknown_target_diagnosis_does_not_depend_on_hidden_occupancy(self):
        target=engine.founding_sites(self.c)['d']
        _,events=self.execute(order('expand',target,farm=8,effort=2))
        e=self.event(events)
        self.assertEqual(e['binding_reasons'],['target_not_listed'])
        self.assertNotIn('owner',e)
        self.assertIsNone(e['target_tile'])

    def test_effort_and_timber_split_without_mutating_order(self):
        target='t-06-05'
        after,events=self.execute(order('expand',target,farm=11,effort=1));e=self.event(events)
        self.assertEqual(e['binding_reasons'],['insufficient_effort'])
        self.assertEqual((e['allocated_effort'],e['required_effort']),(1,2))
        self.assertNotIn(target,after['ownership'])
        self.w['seats']['a']['timber']=1
        after,events=self.execute(order('expand',target,farm=9,effort=2));e=self.event(events)
        self.assertEqual(e['binding_reasons'],['insufficient_timber'])
        self.assertEqual((e['opening_timber'],e['timber_at_claim'],e['required_timber']),(1,2,3))
        self.assertEqual(after['seats']['a']['timber'],2)
        _,events=self.execute(order('expand',target,farm=11,effort=1));e=self.event(events)
        self.assertEqual(e['binding_reasons'],['insufficient_effort','insufficient_timber'])

    def test_legacy_reason_stays_byte_for_byte_compatible(self):
        raw=deepcopy(self.raw);raw.pop('expansion_contract')
        c=engine.prepare(raw);w=engine.start(c)
        w['seats']['a']['timber']=1; self.w['seats']['a']['timber']=1
        a=order('expand','t-06-05',farm=9,effort=2)
        after,legacy=self.execute(a,c,w)
        candidate,events=self.execute(a)
        self.assertEqual(candidate,after)
        e=self.event(legacy)
        self.assertEqual(e['reason'],'target is not eligible or lacks allocated effort or timber')
        self.assertNotIn('reason_code',e)
        self.assertEqual([x for x in legacy if x!=e],[x for x in events if x!=self.event(events)])

    def test_version_strict(self):
        for wrong in [True,0,2,{'version':1}]:
            with self.subTest(wrong=wrong),self.assertRaisesRegex(ValueError,'version 1'):
                engine.prepare({**self.raw,'expansion_contract':wrong})


if __name__=='__main__':unittest.main()
