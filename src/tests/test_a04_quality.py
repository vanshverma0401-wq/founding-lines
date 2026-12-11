"""Detached household service proof; no health claims outside the game."""
from collections import Counter
import json
import unittest

import engine
from a04_quality_fixture import fixture, COHORTS, SEEDS, HOST, REQUEST
from household_stress_fixture import MIGRANT
from completion_contract_audit import check_inventory


def select(t,kind,seat='c'):
    return [x for x in t['events'] if x['kind']==kind and x['seat']==seat]


def strain(t):
    return [t['after']['welfare']['c']['cohorts'][s]['strain'] for s in COHORTS]


class AuthoredHouseholdAccess(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.variants={}
        for seed in SEEDS:
            for a,b,c in ((1,1,0),(1,0,0),(0,1,0),(0,0,0),(1,1,1)):
                cls.variants[seed,a,b,c]=fixture(seed,bool(a),bool(b),shortage=bool(c))

    def test_dated_migration_and_meal_failure_even_with_services(self):
        for (seed,san,spread,dry),r in self.variants.items():
            t7,t8=r['turns'][6:8]
            self.assertIn(REQUEST+'@c-hearth',t7['observations']['c']['targets']['accept_migration'])
            self.assertEqual(t7['after']['migration']['requests'][REQUEST]['due_turn'],8)
            self.assertNotIn(REQUEST,t8['observations']['d']['migration']['requests'])
            m,=select(t8,'meals')
            q=t8['after']['migration']['requests'][REQUEST]
            if dry:
                self.assertEqual((m['unfed'],q['status']),(2,'failed'))
                self.assertEqual(q['failure_codes'],['household_meals_unmet','private_arrival_stock'])
                self.assertEqual(select(t8,'migration_failed','a')[0]['deltas'],{'timber':1})
                self.assertNotIn(MIGRANT,t8['after']['generations']['c']['residents'])
            else:
                self.assertEqual((m['unfed'],q['status']),(0,'completed'))
                arrived,=select(t8,'migration_arrived')
                self.assertEqual((arrived['resident'],arrived['deltas']),
                                 (MIGRANT,{'population':1,'workers':1,'food':-2}))
                self.assertIn(MIGRANT,t8['after']['generations']['c']['residents'])
            self.assertEqual(q['timber_escrow'],0)

    def test_matched_sanitation_and_real_two_cohort_recovery(self):
        for seed in SEEDS:
            both,hold,garden,none,dry=[self.variants[(seed,*key)] for key in ((1,1,0),(1,0,0),(0,1,0),(0,0,0),(1,1,1))]
            variants=(both,hold,garden,none)
            self.assertTrue(all(both['turns'][:4]==r['turns'][:4] for r in variants))
            self.assertEqual(both['turns'][:7],hold['turns'][:7])
            self.assertEqual(garden['turns'][:7],none['turns'][:7])
            s,=select(both['turns'][4],'sanitation_built')
            self.assertEqual(s['deltas'],{'timber':-4})
            self.assertFalse(select(garden['turns'][4],'sanitation_built'))
            for j in (10,11): # T11 and T12
                meals=[select(r['turns'][j],'meals')[0] for r in variants]
                self.assertEqual(len({(m['food'],m['unfed']) for m in meals}),1)
                self.assertEqual(meals[0]['unfed'],0)
            self.assertEqual([strain(r['turns'][11]) for r in (both,hold,garden,none,dry)],
                             [[1,1],[5,5],[9,9],[12,12],[2,2]])
            self.assertEqual([strain(r['turns'][14]) for r in (both,hold,garden,none,dry)],
                             [[1,1],[5,5],[12,12],[12,12],[2,2]])
            self.assertEqual([r['turns'][11]['after']['seats']['c']['workers'] for r in (both,hold,garden,none)],
                             [13,12,12,12])

    def test_garden_inventory_refusals_welfare_privacy_and_resume(self):
        private={'garden_established','garden_tended','garden_harvested','welfare_deferred','variety_distributed',
                 'variety_spoiled','household_variety_strain','variety_labor_effect','variety_rule_enacted'}
        for (seed,san,spread,dry),r in self.variants.items():
            c=engine.prepare(r['scenario'])
            for t in r['turns']:
                check_inventory(t,engine.SEATS,c['rules'])
                for seat in engine.SEATS:
                    pre=t['before']['welfare'][seat]; post=t['after']['welfare'][seat]
                    self.assertEqual(t['observations'][seat]['welfare']['cohorts'],pre['cohorts'])
                    stock=lambda q:sum(x['stock'] for x in q['stock'])
                    credited=sum(x.get('variety_delta',0) for x in t['events'] if x['seat']==seat)
                    self.assertEqual(stock(post)-stock(pre),credited)
                for e in t['events']:
                    if e['kind'] in private:self.assertEqual(e['private_to'],[e['seat']])
                self.assertNotIn(HOST,t['observations']['b']['welfare']['gardens'])
            t9,t11,t13,t15=(r['turns'][i-1] for i in (9,11,13,15))
            self.assertIn(HOST,t9['observations']['c']['targets']['establish_garden'])
            self.assertNotIn(HOST,t9['observations']['b']['targets']['tend_garden'])
            self.assertIn('target is not available',select(t9,'welfare_deferred','b')[0]['reason'])
            self.assertIn('two effort',select(t13,'welfare_deferred')[0]['reason'])
            self.assertEqual(select(t11,'garden_harvested')[0]['variety_delta'],4)
            if spread:
                self.assertEqual(select(t11,'variety_distributed')[0]['distribution'],dict.fromkeys(COHORTS,1))
                self.assertFalse(select(t15,'variety_spoiled'))
            else:
                self.assertFalse(select(t11,'variety_distributed'))
                self.assertEqual(select(t15,'variety_spoiled')[0]['variety_delta'],-4)
            for n in (7,11):
                w=json.loads(json.dumps(engine.resume(c,r['turns'][:n])))
                for old in r['turns'][n:]:
                    new=engine.record(c,w,old['decisions'],old['turn']-1)
                    self.assertEqual(new,old)
                    w=new['after']
