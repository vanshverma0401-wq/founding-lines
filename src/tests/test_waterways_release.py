"""Observed, replayed A01/A02 matched interventions, not model behavior."""
import copy
import json
import unittest

import engine
from waterways_release_fixture import freight, spring, SEEDS, RIVER, ROAD, SHIPMENT, SPRING, PERMIT


def events(replay, kind, seat=None):
    return [(r['turn'], x) for r in replay['turns'] for x in r['events']
            if x['kind']==kind and (seat is None or x['seat']==seat)]


def turn(replay, n):
    return replay['turns'][n-1]


class WaterwaysReleaseTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.r={seed:(freight(seed,False),freight(seed,True),freight(seed,False,False),
                     spring(seed,False),spring(seed,True)) for seed in SEEDS}

    def test_all_modes_with_exact_duration_and_once_only_resources(self):
        for seed,(clear,held,_,_,_) in self.r.items():
            for replay,arrival in ((clear,23),(held,24)):
                with self.subTest(seed=seed,arrival=arrival):
                    dispatched,=events(replay,'freight_dispatched')
                    rejection,=events(replay,'transport_deferred','b')
                    self.assertEqual((rejection[0],rejection[1]['reason_code'],rejection[1]['deltas']),
                                     (1,'target_unavailable',{}))
                    self.assertFalse(turn(replay,1)['after']['transport']['projects'])
                    self.assertEqual(turn(replay,2)['after']['transport']['projects']['port-t-13-03']['berth'],'t-12-03')
                    self.assertEqual((dispatched[0],dispatched[1]['deltas']),(14,{'food':-4,'freight_food':4}))
                    cargo=turn(replay,14)['after']['transport']['freight'][SHIPMENT]
                    self.assertEqual([x['mode'] for x in cargo['route']['steps']],
                                     ['transfer','river','transfer','road','transfer','sea','transfer'])
                    self.assertEqual(cargo['route']['duration_turns'],9)
                    self.assertEqual(cargo['route']['steps'][1]['direction'],'downstream')
                    delivered,=events(replay,'freight_delivered')
                    self.assertEqual((delivered[0],delivered[1]['deltas']),(arrival,{'food':4,'freight_food':-4}))
                    for n in range(14,29):
                        record=turn(replay,n)['after']['transport']['freight'][SHIPMENT]
                        self.assertEqual(record['food_reserved'],4 if n<arrival else 0)
                    for s in 'cd':
                        self.assertNotIn(SHIPMENT,turn(replay,15)['observations'][s]['transport']['freight'])

    def test_matched_closure_and_stale_chart_controls(self):
        for seed,(clear,held,stale,_,_) in self.r.items():
            with self.subTest(seed=seed):
                self.assertEqual([t['after'] for t in clear['turns'][:15]], [t['after'] for t in held['turns'][:15]])
                (n,event),=events(held,'freight_held')
                self.assertEqual((n,event['edge'],event['eta_turn'],event['deltas']),(16,RIVER,24,{}))
                f=turn(held,16)
                for k in ('route','tile','step_index','step_elapsed','food_reserved'):
                    self.assertEqual(f['before']['transport']['freight'][SHIPMENT][k],f['after']['transport']['freight'][SHIPMENT][k])
                self.assertFalse(events(clear,'freight_held'))
                self.assertEqual([t['after'] for t in clear['turns'][:12]], [t['after'] for t in stale['turns'][:12]])
                self.assertEqual(turn(stale,14)['observations']['b']['tiles']['t-10-03']['status'],'stale')
                self.assertNotIn(ROAD,turn(stale,14)['observations']['b']['civic']['roads'])
                self.assertIn(ROAD,turn(clear,14)['observations']['b']['civic']['roads'])
                self.assertEqual(events(stale,'transport_deferred','b')[1][1]['reason_code'],'no_shared_route')
                self.assertFalse(events(stale,'freight_dispatched'))
                self.assertEqual(len(events(stale,'freight_offer_expired')),1)
                raw=copy.deepcopy(clear['scenario'])
                raw['transport']['disruptions']=[{'turn':16,'edge':RIVER.replace('river:','sea:')}]
                with self.assertRaisesRegex(ValueError,'invalid or duplicate transport disruption'):
                    engine.prepare(raw)

    def test_shared_drought_rotation_recharge_and_real_yields(self):
        def allot(r,n):
            return turn(r,n)['after']['watershed']['springs'][SPRING]['last_allocation']
        def harvest(r,n):
            return {x['seat']:x['food'] for x in turn(r,n)['events'] if x['kind']=='field_harvested'}
        for seed,(_,_,_,no,yes) in self.r.items():
            with self.subTest(seed=seed):
                self.assertEqual(no['turns'][:19],yes['turns'][:19])
                for r in (no,yes):
                    self.assertEqual(turn(r,13)['after']['watershed']['springs'][SPRING]['storage'],1)
                    self.assertEqual(allot(r,14),{'a':'depleted','c':'granted'})
                    self.assertEqual(harvest(r,14),{'a':3,'c':9})
                    for t in r['turns']:
                        be=t['before']['watershed']['springs'][SPRING]['storage']
                        af=t['after']['watershed']['springs'][SPRING]['storage']
                        change=sum(x.get('storage_after',0)-x.get('storage_before',0) if x['kind']=='spring_recharged' else
                                   -1 if x['kind']=='spring_draw' else 0 for x in t['events'] if x.get('source')==SPRING)
                        self.assertEqual(af,be+change)
                        self.assertLessEqual(0,af);self.assertLessEqual(af,2)
                    self.assertNotIn(PERMIT,turn(r,14)['observations']['d']['watershed']['permits'])
                    self.assertEqual([x['private_to'] for _,x in events(r,'water_access_ratified')],[['a','c'],['a','c']])
                self.assertEqual(turn(yes,20)['after']['watershed']['springs'][SPRING]['storage'],0)
                (n,repair),=events(yes,'watershed_restored')
                self.assertEqual((n,repair['ready_turn'],repair['deltas']),(20,21,{'timber':-3}))
                self.assertEqual((allot(yes,21),harvest(yes,21)),({'a':'granted','c':'depleted'},{'a':9,'c':3}))
                self.assertEqual((allot(no,21),harvest(no,21)),({'a':'depleted','c':'depleted'},{'a':3,'c':3}))
                self.assertEqual([n for n,_ in events(yes,'spring_recharged','a') if n>=7],[21,22,23])

    def test_exact_restart_held_freight_and_dry_regeneration(self):
        for seed,(_,hold,_,_,water) in self.r.items():
            for r,cut in ((hold,16),(water,20)):
                with self.subTest(seed=seed,cut=cut):
                    cfg=engine.prepare(r['scenario'])
                    prefix=json.loads(json.dumps(r['turns'][:cut]))
                    world=engine.resume(cfg,prefix)
                    for row in r['turns'][cut:]:
                        rebuilt=engine.record(cfg,world,row['decisions'],row['turn']-1)
                        self.assertEqual(rebuilt,row)
                        world=rebuilt['after']
