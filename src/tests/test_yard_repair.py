import json
import unittest

import engine
from infrastructure import YARD_REPAIR
from orders import interpret, model_grammar, OrderTargetError
from yard_repair_fixture import ARMS, HUB, run


def events(r,k):
    return [(t['turn'],e) for t in r['turns'] for e in t['events'] if e['seat']=='b' and e['kind']==k]


class YardRepair(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases={arm:run(arm) for arm in ARMS}

    def test_real_interruption_then_freight_well_accounted_restart_of_board_output(self):
        r=self.cases['repair']
        self.assertTrue(any(t['turn']==16 and any(e['kind']=='freight_held' for e in t['events']) for t in r['turns']))
        self.assertEqual(events(r,'freight_delivered')[0][0],24)
        self.assertEqual(events(r,'service_off')[0][0],22)
        (n,denial),=events(r,'service_yard_repair_denied')
        self.assertEqual((n,denial['deltas'],denial['reason']),(23,{},'insufficient_real_inputs'))
        (n,paid),=events(r,'service_yard_repair_started')
        self.assertEqual((n,paid['deltas'],paid['private_to']),(25,{'yard_timber':-2,'fuel':-1},['b']))
        row=r['turns'][24]
        old=row['before']['market']['workshops']['b'];new=row['after']['market']['workshops']['b']
        self.assertEqual((old['yard_timber'],new['yard_timber'],old['fuel']-new['fuel'],old['tools'],new['tools']),(4,2,1,0,0))
        self.assertEqual([t for t,_ in events(r,'mill_produced')],[20,21,26])
        self.assertEqual(events(r,'mill_produced')[-1][1]['deltas'],{'timber':-2,'boards':1})
        self.assertEqual(events(r,'service_paid')[-1][1]['deltas'],{'fuel':-1})
        self.assertEqual(events(r,'service_yard_repair_completed')[0][0],26)

    def test_later_shock_holds_job_without_new_assets_then_resumes(self):
        r=self.cases['later-shock'];row=r['turns'][25]
        self.assertEqual([t for t,_ in events(r,'service_yard_repair_started')],[25])
        (n,held),=events(r,'service_yard_repair_held')
        self.assertEqual((n,held['deltas']),(26,{}))
        self.assertEqual(row['before']['infrastructure']['b']['yard_repair_pending'],
                         row['after']['infrastructure']['b']['yard_repair_pending'])
        self.assertEqual([t for t,_ in events(r,'service_yard_repair_completed')],[27])
        self.assertEqual([t for t,_ in events(r,'mill_produced')],[20,21,27])

    def test_no_freight_and_voluntary_decline_never_restore(self):
        for arm in ('no-freight','refuse-repair'):
            r=self.cases[arm]
            self.assertFalse(events(r,'service_yard_repair_started'))
            self.assertTrue(r['turns'][-1]['after']['infrastructure']['b']['hub']['faulted'])
            self.assertEqual([t for t,_ in events(r,'mill_produced')],[20,21])
        self.assertEqual([t for t,_ in events(self.cases['no-freight'],'service_yard_repair_denied')],[23,25])
        self.assertEqual(events(self.cases['refuse-repair'],'freight_delivered')[0][0],24)

    def test_private_exact_order_legality_and_replay(self):
        for r in self.cases.values():self.assertTrue(engine.verify(json.loads(json.dumps(r,sort_keys=True))))
        t=self.cases['repair']['turns'][24]
        for s,o in t['observations'].items():
            self.assertEqual(o['targets'][YARD_REPAIR],[HUB] if s=='b' else [])
            self.assertEqual(HUB in model_grammar(o,engine.allowed_orders(o)),s=='b')
            if s!='b':
                d={**t['decisions'][s]['action'],'order':YARD_REPAIR,'target':HUB}
                with self.assertRaises(OrderTargetError):interpret(d,o)
        raw=self.cases['repair']['scenario']
        with self.assertRaisesRegex(ValueError,'requires paid workshop freight'):
            engine.prepare({**raw,'transport':{**raw['transport'],'workshop_freight':False}})
