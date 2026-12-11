import json
import unittest

import engine
from orders import interpret, OrderTargetError
from test_workshop_freight import by_kind
from transport import WORKSHOP_RECALL
from workshop_freight_fixture import config, run, SHIPMENT


class WorkshopRecall(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.buyer=run('recall-buyer')
        cls.joint=run('recall-joint')
        cls.wait=run('recall-wait')

    def test_refunds_both_original_bookings_only_once(self):
        for r,who in [(self.buyer,['b']),(self.joint,['a','b'])]:
            (n,e),=by_kind(r,'workshop_freight_cancelled')
            self.assertEqual((n,e['requesters'],e['seat'],e['payment_seat']),(17,who,'a','b'))
            self.assertEqual(e['deltas'],{'timber':4,'freight_timber':-4,'tokens':3,'freight_tokens':-3})
            t=r['turns'][16];ref=self.wait['turns'][16]
            self.assertEqual(t['before'],ref['before'])
            self.assertEqual(t['after']['seats']['a']['timber'],ref['after']['seats']['a']['timber']+4)
            self.assertEqual(t['after']['market']['workshops']['b']['tokens'],ref['after']['market']['workshops']['b']['tokens']+3)
            after=r['turns'][-1]['after']['transport']['freight'][SHIPMENT]
            self.assertEqual((after['status'],after['timber_reserved'],after['tokens_reserved']),('cancelled',0,0))
            for kind in ('freight_delivered','workshop_freight_admitted','customs_assessed','goods_crafted','workshop_freight_paid'):
                self.assertFalse(by_kind(r,kind))
            self.assertTrue(engine.verify(json.loads(json.dumps(r,sort_keys=True))))

    def test_held_only_audience_and_reopened_race(self):
        for s in 'abcd':
            for n in (14,16,17,18):
                t=self.buyer['turns'][n-1];o=t['observations'][s];a=t['decisions'][s]['action']
                listed=s in 'ab' and n==17
                self.assertEqual(o['targets'][WORKSHOP_RECALL],[SHIPMENT] if listed else [])
                if not listed:
                    with self.assertRaises(OrderTargetError):interpret({**a,'order':WORKSHOP_RECALL,'target':SHIPMENT},o)
                if s in 'cd':self.assertNotIn(SHIPMENT,engine.prompt(o))
        def state(r):return r['turns'][16]['after']['transport']['freight'][SHIPMENT]
        self.assertEqual(state(self.buyer)['status'],'cancelled')
        self.assertEqual(state(self.wait)['status'],'traveling')
        self.assertGreater(state(self.wait)['step_elapsed'],state(self.buyer)['step_elapsed'])
        self.assertEqual(by_kind(self.wait,'freight_delivered')[0][0],24)
        self.assertEqual([n for n,_ in by_kind(self.wait,'goods_crafted')],[25,26])
        self.assertFalse(by_kind(self.wait,'workshop_freight_cancelled'))
        self.assertNotIn(SHIPMENT,self.wait['turns'][24]['observations']['a']['targets'][WORKSHOP_RECALL])

    def test_recall_prerequisite(self):
        raw=engine.scenario_state(config('recall-wait'));del raw['transport']['workshop_freight']
        with self.assertRaisesRegex(ValueError,'requires workshop_freight'):engine.prepare(raw)
