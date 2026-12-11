import json
import unittest

import engine
from orders import interpret, model_grammar, OrderTargetError
from transport import WORKSHOP_ACCEPT, WORKSHOP_DECLINE
from workshop_freight_fixture import ARMS, SHIPMENT, config, run


def by_kind(r,kind):
    return [(t['turn'],e) for t in r['turns'] for e in t['events'] if e['kind']==kind]


class WorkshopFreight(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.runs={arm:run(arm) for arm in ARMS}

    def test_funded_reservation_holds_paid_assets_without_duplication(self):
        r=self.runs['held']
        dispatch,=by_kind(r,'freight_dispatched')
        self.assertEqual((dispatch[0],dispatch[1]['payment_seat']),(14,'b'))
        self.assertEqual(dispatch[1]['deltas'],{'timber':-4,'freight_timber':4,'tokens':-3,'freight_tokens':3})
        for n in range(14,24):
            w=r['turns'][n-1]['after']; shipment=w['transport']['freight'][SHIPMENT]
            self.assertEqual((shipment['timber_reserved'],shipment['tokens_reserved']),(4,3))
            self.assertEqual(w['market']['workshops']['a']['tokens'],12)
            self.assertEqual(w['market']['workshops']['b']['tokens'],9)
            self.assertEqual(w['market']['workshops']['b']['yard_timber'],0)
        w=r['turns'][23]['after']
        self.assertEqual((w['market']['workshops']['a']['tokens'],w['market']['workshops']['b']['tokens']),(15,9))
        self.assertEqual((w['transport']['freight'][SHIPMENT]['timber_reserved'],w['transport']['freight'][SHIPMENT]['tokens_reserved']),(0,0))
        self.assertEqual(len(by_kind(r,'workshop_freight_paid')),1)
        self.assertEqual(len(by_kind(r,'workshop_freight_admitted')),1)

    def test_real_route_disruption_and_actual_fuel_then_tools_from_yard_not_private_stock(self):
        held,clear=[self.runs[x] for x in ('held','clear')]
        self.assertEqual([by_kind(r,'freight_delivered')[0][0] for r in (held,clear)],[24,23])
        self.assertEqual([e['mode'] for _,e in by_kind(held,'freight_moved')],
                         ['transfer','river','transfer','road','transfer','sea'])
        self.assertEqual(by_kind(held,'freight_held')[0][0],16)
        (_,tax),=by_kind(held,'customs_assessed')
        self.assertEqual((tax['collected'],tax['asset']),(1,'timber'))
        parts=[(n,e['outputs']) for n,e in by_kind(held,'goods_crafted')]
        self.assertEqual(parts,[(25,{'fuel':2}),(26,{'tools':1})])
        self.assertEqual(held['turns'][24]['before']['seats']['b']['timber'],0)
        self.assertEqual(held['turns'][25]['after']['market']['workshops']['b']['yard_timber'],0)
        self.assertEqual([(n,e['qty']) for n,e in by_kind(held,'workshop_yard_consumed')],[(25,2),(26,1)])

    def test_privacy_and_negative_controls(self):
        r=self.runs['held'];t=r['turns'][13]
        o=t['observations']
        for s in 'abcd':
            self.assertEqual(o[s]['targets'][WORKSHOP_ACCEPT],[SHIPMENT] if s=='b' else [])
            self.assertEqual(o[s]['targets'][WORKSHOP_DECLINE],[SHIPMENT] if s=='b' else [])
            self.assertEqual(SHIPMENT in model_grammar(o[s],engine.allowed_orders(o[s])),s=='b')
            if s in ('c','d'):
                self.assertNotIn(SHIPMENT,engine.prompt(o[s]))
                a={**t['decisions'][s]['action'],'order':WORKSHOP_ACCEPT,'target':SHIPMENT}
                with self.assertRaises(OrderTargetError):interpret(a,o[s])
        for arm in ('decline','uncharted'):
            fixture=self.runs[arm]
            self.assertFalse(by_kind(fixture,'freight_dispatched') or by_kind(fixture,'goods_crafted'))
            self.assertEqual(fixture['turns'][-1]['after']['market']['workshops']['b']['tokens'],12)
        self.assertEqual(by_kind(self.runs['uncharted'],'transport_deferred')[0][1]['reason_code'],'no_shared_route')

    def test_ordinary_configuration_has_no_yard_or_price_orders_and_roundtrip_passes(self):
        raw=engine.scenario_state(config('held'));del raw['transport']['workshop_freight']
        c=engine.prepare(raw);w=engine.start(c)
        self.assertNotIn('yard_timber',w['market']['workshops']['a'])
        self.assertNotIn(WORKSHOP_ACCEPT,engine.allowed_orders(engine.observe(c,w,'b',0)))
        for r in self.runs.values():engine.verify(json.loads(json.dumps(r,sort_keys=True)))
