"""Actual town provisioning, road obstruction and conserved reserve transfers."""
import json
from copy import deepcopy
import unittest

import engine
from orders import interpret, model_grammar, OrderTargetError
from town_pantry_fixture import run, CASES, SEEDS, SITE, TILE, FIELD, ROAD


def at(r,n):return r['turns'][n-1]


def events(r,k,seat='a'):
    return [(t['turn'],x) for t in r['turns'] for x in t['events'] if x['kind']==k and x['seat']==seat]


class RealTownPantryTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.runs={s:{k:run(s,k) for k in CASES} for s in SEEDS}

    def test_scout_to_founded_town_and_real_eligible_crop(self):
        for seed,c in self.runs.items():
            r=c['funded']
            with self.subTest(seed=seed):
                self.assertEqual(events(r,'scouted')[0][0],1)
                (n,found),=events(r,'colony_founded')
                self.assertEqual((n,found['settlement'],found['relocated']),(5,SITE,3))
                self.assertNotIn(SITE,at(r,5)['observations']['a']['targets']['establish_town_pantry'])
                self.assertIn(SITE,at(r,6)['observations']['a']['targets']['establish_town_pantry'])
                (n,harvest),=events(r,'field_harvested')
                self.assertEqual((n,harvest['field']),(9,FIELD))
                self.assertGreaterEqual(harvest['food'],4)
                record=at(r,11);o=record['observations']['a'];target=SITE+'@'+FIELD
                self.assertIn(target,o['targets']['stock_town_pantry'])
                self.assertEqual(interpret(record['decisions']['a']['action'],o)['target'],target)
                with self.assertRaises(OrderTargetError):interpret(record['decisions']['a']['action'],record['observations']['c'])
                self.assertNotIn(target,at(r,12)['observations']['a']['targets']['stock_town_pantry'])
                line=next(x for x in model_grammar(o,engine.allowed_orders(o)).splitlines() if target in x and 'stock_town_pantry' in x)
                self.assertTrue(line.endswith('work-1'))
                (n,load),=events(r,'town_pantry_stocked')
                self.assertEqual((n,load['cycle'],load['deltas'],load['private_to']),
                                 (11,1,{'food':-4,'pantry_food':4},['a']))
                self.assertFalse(at(r,12)['observations']['c']['town_pantry']['pantries'])

    def test_actual_served_meals_repeat_only_when_route_and_policy_allow(self):
        for seed,c in self.runs.items():
            funded,held,blocked,empty=[c[k] for k in CASES]
            with self.subTest(seed=seed):
                self.assertEqual(funded['turns'][:16],held['turns'][:16])
                self.assertEqual(funded['turns'][:20],blocked['turns'][:20])
                meal=lambda branch,n: next(e for e in at(branch,n)['events'] if e['seat']=='a' and e['kind']=='meals')
                release=events(funded,'town_pantry_dispatched')
                self.assertEqual([(n,q['route'],q['deltas']) for n,q in release],
                               [(18,[ROAD],{'pantry_food':-2,'public_food':2}),(21,[ROAD],{'pantry_food':-2,'public_food':2})])
                self.assertEqual([n for n,_ in events(funded,'town_pantry_supply_blocked')],[19,20])
                self.assertEqual([n for n,_ in events(blocked,'town_pantry_dispatched')],[18])
                self.assertFalse(events(held,'town_pantry_dispatched'))
                self.assertFalse(events(empty,'town_pantry_dispatched'))
                for n,comparison in ((18,held),(21,blocked)):
                    self.assertEqual(meal(funded,n)['public_food'],2)
                    self.assertEqual(meal(comparison,n)['public_food'],0)
                    self.assertEqual(meal(comparison,n)['unfed']-meal(funded,n)['unfed'],2)
                for r,stock in ((funded,0),(held,4),(blocked,2),(empty,0)):
                    for row in r['turns'][9:]:
                        p=row['after']['town_pantry']['pantries'][SITE]
                        prior=row['before']['town_pantry']['pantries'].get(SITE,{'stock':0})
                        deltas=sum(e.get('deltas',{}).get('pantry_food',0) for e in row['events'])
                        self.assertEqual(p['stock'],prior['stock']+deltas)
                        self.assertEqual(p['received']-p['dispatched'],p['stock'])
                    self.assertEqual(p['stock'],stock)

    def test_explicit_hold_before_release_and_exact_resumes(self):
        for seed,c in self.runs.items():
            r=c['funded'];cfg=engine.prepare(r['scenario']);row=at(r,18)
            with self.subTest(seed=seed):
                choices=deepcopy(row['decisions']);choices['a']['action'].update(order='hold_town_supply',target=SITE)
                stopped=engine.record(cfg,row['before'],choices,17)
                self.assertFalse(events({'turns':[stopped]},'town_pantry_dispatched'))
                self.assertEqual(stopped['after']['town_pantry']['pantries'][SITE]['stock'],4)
                off=deepcopy(r['scenario']);off.pop('town_pantry')
                c0=engine.prepare(off);o=engine.observe(c0,engine.start(c0),'a',0)
                self.assertNotIn('town_pantry',o)
                for r in c.values():
                    prefix=json.loads(json.dumps(r['turns'][:20]))
                    w=engine.resume(cfg,prefix)
                    for row in r['turns'][20:]:
                        out=engine.record(cfg,w,row['decisions'],row['turn']-1)
                        self.assertEqual(out,row);w=out['after']
