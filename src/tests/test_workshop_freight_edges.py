"""P06 edge cases for paid workshop freight: an unanswered offer, recall in the arrival round, and a seller without the timber."""
import json
import unittest

import engine
from orders import interpret, OrderTargetError
from test_workshop_freight import by_kind
from transport import WORKSHOP_ACCEPT, WORKSHOP_RECALL
from workshop_freight_fixture import EDGE_ARMS, SHIPMENT, config, run

RACE = 24          # the round the reopened final leg would deliver
LATE = ('freight_delivered', 'workshop_freight_paid', 'customs_assessed', 'workshop_freight_admitted')


def at(r, n):
    return r['turns'][n - 1]


class WorkshopFreightEdges(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.runs = {arm: run(arm) for arm in EDGE_ARMS + ('decline',)}

    def test_unanswered_offer_lapses_with_nothing_reserved(self):
        lapse, decline = self.runs['lapse'], self.runs['decline']
        self.assertEqual([n for n, _ in by_kind(lapse, 'freight_offered')], [12])
        (n, gone), = by_kind(lapse, 'freight_offer_expired')
        self.assertEqual((n, gone['freight'], gone['participants'], gone['deltas']), (14, SHIPMENT, ['a', 'b'], {}))
        self.assertFalse(by_kind(lapse, 'freight_dispatched'))
        for n in (13, 14):   # the last legal answer is round 14; nothing is booked while it waits
            self.assertIn(SHIPMENT, at(lapse, n)['observations']['b']['targets'][WORKSHOP_ACCEPT])
            self.assertEqual(at(lapse, n)['after']['transport']['freight'], {})
        late = at(lapse, 15)
        self.assertNotIn(SHIPMENT, late['observations']['b']['targets'][WORKSHOP_ACCEPT])
        with self.assertRaises(OrderTargetError):
            interpret({**late['decisions']['b']['action'], 'order': WORKSHOP_ACCEPT, 'target': SHIPMENT},
                      late['observations']['b'])
        # Letting the offer lapse and declining it leave every seat's stock and wallet the same.
        for x, y in zip(lapse['turns'], decline['turns']):
            self.assertEqual(x['after']['seats'], y['after']['seats'], x['turn'])
            self.assertEqual(x['after']['market']['workshops'], y['after']['market']['workshops'], x['turn'])
        self.assertEqual(at(lapse, 14)['after']['transport']['offers'], {})

    def test_recall_in_the_arrival_round_wins_and_refunds_once(self):
        recall, wait = self.runs['race-recall'], self.runs['race-wait']
        self.assertEqual(recall['turns'][:RACE - 1], wait['turns'][:RACE - 1])
        before = at(recall, RACE)['before']['transport']['freight'][SHIPMENT]
        self.assertEqual((before['status'], before['step_index'], len(before['route']['steps'])), ('held', 6, 7))
        for s in 'abcd':
            listed = [SHIPMENT] if s in 'ab' else []
            self.assertEqual(at(recall, RACE)['observations'][s]['targets'][WORKSHOP_RECALL], listed)
        o = at(recall, RACE)['observations']['c']
        with self.assertRaises(OrderTargetError):
            interpret({**at(recall, RACE)['decisions']['c']['action'], 'order': WORKSHOP_RECALL, 'target': SHIPMENT}, o)
        (n, cancel), = by_kind(recall, 'workshop_freight_cancelled')
        self.assertEqual((n, cancel['requesters'], cancel['deltas']),
                         (RACE, ['b'], {'timber': 4, 'freight_timber': -4, 'tokens': 3, 'freight_tokens': -3}))
        for kind in LATE:
            self.assertFalse(by_kind(recall, kind), kind)
            self.assertEqual([n for n, _ in by_kind(wait, kind)], [RACE], kind)
        self.assertFalse(by_kind(wait, 'workshop_freight_cancelled'))
        x, y = at(recall, RACE)['after'], at(wait, RACE)['after']
        self.assertEqual(x['seats']['a']['timber'] - y['seats']['a']['timber'], 4)
        self.assertEqual(x['market']['workshops']['b']['tokens'] - y['market']['workshops']['b']['tokens'], 3)
        self.assertEqual(y['market']['workshops']['a']['tokens'] - x['market']['workshops']['a']['tokens'], 3)
        for w, status in ((x, 'cancelled'), (y, 'delivered')):
            f = w['transport']['freight'][SHIPMENT]
            self.assertEqual((f['status'], f['timber_reserved'], f['tokens_reserved']), (status, 0, 0))
        for r in (recall, wait):
            for t in r['turns'][RACE:]:
                self.assertEqual({s: t['observations'][s]['targets'][WORKSHOP_RECALL] for s in 'abcd'},
                                 {s: [] for s in 'abcd'})

    def test_seller_without_the_timber_is_refused_and_nothing_moves(self):
        short, stocked = self.runs['short'], self.runs['stocked']
        self.assertEqual(short['turns'][:11], stocked['turns'][:11])
        for r in (short, stocked):
            self.assertEqual([n for n, _ in by_kind(r, 'freight_offered')], [12])
            terms = at(r, 12)['after']['transport']['offers'][SHIPMENT]
            self.assertEqual((terms['sender'], terms['recipient'], terms['timber'], terms['tokens']), ('a', 'b', 4, 3))
            self.assertIn(SHIPMENT, at(r, 14)['observations']['b']['targets'][WORKSHOP_ACCEPT])
        row = at(short, 14)
        self.assertLess(row['before']['seats']['a']['timber'], 4)
        refusal, = [e for e in row['events'] if e['kind'] == 'transport_deferred']
        self.assertEqual((refusal['seat'], refusal['reason_code'], refusal['choice_id'], refusal['private_to'],
                          refusal['deltas'], refusal['observed_listed']),
                         ('b', 'private_stock_shortfall', SHIPMENT, ['b'], {}, True))
        self.assertEqual([n for n, _ in by_kind(short, 'freight_offer_expired')], [14])
        self.assertFalse(by_kind(short, 'freight_dispatched') or by_kind(short, 'freight_delivered'))
        self.assertEqual(row['after']['transport']['freight'], {})
        self.assertEqual(row['after']['market']['workshops']['b']['tokens'], row['before']['market']['workshops']['b']['tokens'])
        self.assertEqual(row['after']['seats']['a']['timber'], row['before']['seats']['a']['timber'])
        # The same spending, but the seller cut wood again: the same acceptance goes through.
        ok = at(stocked, 14)
        self.assertGreaterEqual(ok['before']['seats']['a']['timber'], 4)
        self.assertFalse([e for e in ok['events'] if e['kind'] == 'transport_deferred'])
        self.assertEqual([n for n, _ in by_kind(stocked, 'freight_dispatched')], [14])
        self.assertEqual(ok['before']['market']['workshops']['b']['tokens'] - ok['after']['market']['workshops']['b']['tokens'], 3)
        self.assertEqual([n for n, _ in by_kind(stocked, 'freight_delivered')], [24])

    def test_exact_restart_just_before_expiry_and_race(self):
        for arm, cut in (('lapse', 13), ('short', 13), ('race-recall', RACE - 1), ('race-wait', RACE - 1)):
            with self.subTest(arm=arm):
                r = self.runs[arm]; c = config(arm)
                w = engine.resume(c, json.loads(json.dumps(r['turns'][:cut])))
                self.assertEqual(w, r['turns'][cut]['before'])
                for row in r['turns'][cut:]:
                    out = engine.record(c, w, row['decisions'], row['turn'] - 1)
                    self.assertEqual(out, row)
                    w = out['after']
                self.assertTrue(engine.verify(json.loads(json.dumps(r, sort_keys=True))))

    def test_outsiders_never_see_the_shipment(self):
        for arm in EDGE_ARMS:
            r = self.runs[arm]
            with self.subTest(arm=arm):
                for t in r['turns']:
                    for s in 'cd':
                        self.assertNotIn(SHIPMENT, engine.prompt(t['observations'][s]))
                    for e in t['events']:
                        if e.get('freight') == SHIPMENT:
                            audience = set(e.get('participants') or e.get('private_to') or ())
                            self.assertTrue(audience and audience <= {'a', 'b'}, e['kind'])


if __name__ == '__main__':
    unittest.main()
