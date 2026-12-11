from copy import deepcopy
import json
import unittest

import engine
import farm_work_orders as crew
from farm_work_order_fixture import ARMS, run, scenario
from orders import interpret, model_grammar, OrderTargetError


def events(replay,kind):
    return [(t['turn'],e) for t in replay['turns'] for e in t['events'] if e['seat']=='a' and e['kind']==kind]


class FieldCrew(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.runs={arm:run(arm) for arm in ARMS}

    def test_starts_only_after_explicit_paid_choice_and_accounts_for_real_labor(self):
        r=self.runs['follow']
        (round_,e),=events(r,'field_crew_commissioned')
        self.assertEqual((round_,e['deltas'],e['private_to']),(2,{'food':-2,'crew_food':2},['a']))
        work=events(r,'field_tended')
        self.assertEqual([i for i,_ in work],[3,4])
        self.assertEqual([e['deltas'] for _,e in work],[{'crew_food':-1}]*2)
        self.assertTrue(events(r,'project_completed'))
        production=dict(events(r,'production'))[3]
        self.assertEqual((production['farm'],production['direct_farm_workers'],production['crew_workers'],production['food']),
                         (7,6,1,18))
        (harvest_round,harvest),=events(r,'field_harvested')
        self.assertEqual((harvest_round,harvest['food']),(5,8))
        self.assertEqual(events(r,'field_crew_closed')[0][0],4)

    def test_no_worker_pauses_without_spending_and_manual_harvest_is_later(self):
        r=self.runs['pause']
        (round_,e),=events(r,'field_crew_paused')
        old,new=r['turns'][2]['before'],r['turns'][2]['after']
        self.assertEqual(round_,3)
        self.assertEqual(old['farm_work_orders'],new['farm_work_orders'])
        self.assertEqual(old['fields'],new['fields'])
        self.assertFalse(e['deltas'])
        self.assertEqual([i for i,_ in events(r,'field_tended')],[4,5])
        self.assertEqual(events(r,'field_harvested')[0][0],6)

    def test_cancel_decline_unfunded_do_not_make_work(self):
        r=self.runs['cancel']
        end=dict(events(r,'field_crew_closed'))[4]
        self.assertEqual(end['deltas'],{'food':1,'crew_food':-1})
        self.assertEqual(len(events(r,'field_tended')),1)
        self.assertFalse(events(r,'field_harvested'))
        self.assertFalse(events(self.runs['decline'],'field_crew_commissioned'))
        self.assertFalse(events(self.runs['unfunded'],'field_crew_commissioned'))
        self.assertEqual(events(self.runs['unfunded'],'field_crew_deferred')[0][1]['reason'],'insufficient_food')
        self.assertFalse(events(self.runs['unfunded'],'field_tended'))

    def test_exact_prompt_privacy_and_terminal_roundtrips(self):
        r=self.runs['follow'];o=r['turns'][1]['observations'];fid=o['a']['targets'][crew.START][0]
        self.assertIn(fid,model_grammar(o['a'],engine.allowed_orders(o['a'])))
        self.assertIn(fid,o['a']['farm_work_orders']['commission_terms'])
        for other in ('b','c','d'):
            self.assertEqual(o[other]['farm_work_orders']['commission_terms'],{})
            d=deepcopy(r['turns'][1]['decisions'][other]['action'])
            d.update(order=crew.START,target=fid)
            with self.assertRaises(OrderTargetError):interpret(d,o[other])
        for r in self.runs.values():self.assertTrue(engine.verify(json.loads(json.dumps(r,sort_keys=True))))

    def test_site_transfer_closes_and_refunds_original_commissioner_once(self):
        w=deepcopy(self.runs['follow']['turns'][1]['after'])
        q=w['farm_work_orders']['a'];f=w['fields'][q['field']]
        w['ownership'][f['tile']]='b'; f['seat']='b'
        a,b=[w['seats'][s]['food'] for s in 'ab']; events_=[]
        ev=lambda kind,s,text,**args:events_.append((kind,s,args))
        crew.reconcile(w,3,ev); crew.reconcile(w,3,ev)
        self.assertEqual((w['seats']['a']['food'],w['seats']['b']['food']),(a+2,b))
        (kind,s,args),=events_
        self.assertEqual((kind,s,args['reason']),('field_crew_closed','a','site_unavailable'))

    def test_legacy_config_and_rules_do_not_acquire_crew_options(self):
        p=engine.scenario_state(scenario());del p['farm_work_orders']
        c=engine.prepare(p);w=engine.start(c);o=engine.observe(c,w,'a',0)
        self.assertNotIn('farm_work_orders',w)
        self.assertNotIn('farm_work_orders',o)
        self.assertNotIn(crew.START,engine.allowed_orders(o))

    def test_explicit_manual_work_replaces_crew_for_same_round(self):
        r=self.runs['follow']; t=r['turns'][3]
        decisions=deepcopy(t['decisions'])
        w=t['before']; c=engine.prepare(r['scenario']); q=w['farm_work_orders']['a']
        d=decisions['a']['action']
        d.update(order='tend',target=q['field'],effort=2,wood=d['wood']-2)
        d=interpret(d,t['observations']['a'])
        record=engine.record(c,w,decisions,3)
        tended=[e for e in record['events'] if e['kind']=='field_tended' and e['seat']=='a']
        self.assertEqual(len(tended),1)
        self.assertNotIn('crew_ration_used',tended[0])
        end=[e for e in record['events'] if e['kind']=='field_crew_closed' and e['seat']=='a'][0]
        self.assertEqual((end['reason'],end['food_returned']),('mature_by_manual_work',1))
        self.assertFalse(any(e['kind']=='field_harvested' and e['seat']=='a' for e in record['events']))
