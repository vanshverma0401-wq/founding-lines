"""Matched dated return outcomes and actual local receipt-backed wages."""
import copy
import json
import unittest

import engine
from orders import interpret
from portable_jobs_fixture import run, PERSON, FIRST, RETURN, CASES, SEEDS, PLAN


def at(r,n):
    return r['turns'][n-1]


def events(r,kind):
    return [(t['turn'],x) for t in r['turns'] for x in t['events'] if x['kind']==kind]


class PortableJobsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.worlds={seed:{k:run(seed,k) for k in CASES} for seed in SEEDS}

    def test_actual_learning_move_shelter_employment_and_nutrition(self):
        for seed,worlds in self.worlds.items():
            r=worlds['returned']
            with self.subTest(seed=seed):
                (n,learned),=events(r,'occupation_completed')
                self.assertEqual((n,learned['seat'],learned['resident'],learned['occupation']),(9,'a',PERSON,'artisan'))
                self.assertEqual(at(r,13)['after']['seats']['c']['open_lodging'],2)
                moved=at(r,15)['after']
                self.assertEqual(moved['seats']['c']['open_lodging'],1)
                self.assertEqual(moved['migration']['requests'][FIRST]['host_food_paid'],2)
                self.assertEqual(moved['generations']['c']['residents'][PERSON]['occupation'],'artisan')
                for t,seat in [(12,'a'),(14,'c'),(16,'c'),(22,'c'),(24,'a')]:
                    row=at(r,t); action=row['decisions'][seat]['action']
                    self.assertEqual(interpret(action,row['observations'][seat])['target'],PLAN[t][seat][1])
                target='home-c@'+PERSON
                self.assertNotIn(target,at(r,15)['observations']['c']['targets']['staff_toolworks'])
                self.assertIn(target,at(r,16)['observations']['c']['targets']['staff_toolworks'])
                row=at(r,21)
                self.assertTrue(any(x['seat']=='c' and x['kind']=='garden_harvested' and x['variety_delta']==4 for x in row['events']))
                self.assertEqual(row['after']['welfare']['c']['cohorts']['c-hearth']['variety'],1)
                self.assertNotIn(FIRST,at(r,16)['observations']['b']['migration']['requests'])
                self.assertFalse(at(r,19)['observations']['b']['guild_placements']['placements'])

    def test_return_and_two_controls_preserve_exact_person_and_escrow(self):
        for seed,worlds in self.worlds.items():
            yes,shock,no=[worlds[k] for k in CASES]
            with self.subTest(seed=seed):
                self.assertEqual(yes['turns'][:24],shock['turns'][:24])
                self.assertEqual(yes['turns'][:23],no['turns'][:23])
                for replay,status,eventkind,home,refunded in ((yes,'completed',None,'a',False),
                                       (shock,'failed','migration_failed','c',True),
                                       (no,'cancelled','migration_cancelled','c',True)):
                    pre=at(replay,24)['before'];end=at(replay,27)['after']
                    self.assertEqual(pre['migration']['requests'][RETURN]['timber_escrow'],1)
                    q=end['migration']['requests'][RETURN]
                    self.assertEqual((q['status'],q['timber_escrow']),(status,0))
                    if refunded:
                        (n,refund),=events(replay,eventkind)
                        self.assertEqual((n,refund['request'],refund['deltas']),(25 if status=='failed' else 24,RETURN,{'timber':1}))
                        self.assertNotIn('host_food_paid',q)
                    else:
                        self.assertEqual((q['timber_spent'],q['host_food_paid'],q['destination_home']),(1,2,'home-a'))
                    self.assertEqual(q.get('failure_codes',[]),
                                     ['household_meals_unmet','private_arrival_stock'] if status=='failed' else [])
                    for row in replay['turns']:
                        world=row['after']
                        people=[p for s in engine.SEATS if (p:=world['generations'][s]['residents'].get(PERSON))]
                        self.assertEqual(len(people),1)
                        self.assertTrue(all(len(world['generations'][s]['residents'])==world['seats'][s]['population']
                                            for s in engine.SEATS))
                    p=end['generations'][home]['residents'][PERSON]
                    self.assertEqual((p['place'],p['occupation'],p['birth_index'],p['origin_seat']),
                                     ('home-'+home,'artisan',-5,'a'))
                    self.assertEqual(p['origin_heritage'],{'identity':'heritage-a-hearth','language':'Rill Notes'})
                    self.assertEqual([q['request'] for q in p['migration_lineage']],[FIRST] if refunded else [FIRST,RETURN])

    def test_receipt_wage_and_skill_cannot_stay_in_both_towns(self):
        for seed,worlds in self.worlds.items():
            for key,r in worlds.items():
                with self.subTest(seed=seed,case=key):
                    expected=[18] if key=='returned' else [18,26]
                    wages=events(r,'guild_payroll_paid')
                    self.assertEqual([n for n,_ in wages],expected)
                    for n,p in wages:
                        receipt=next(x for x in at(r,n)['events'] if x['id']==p['production_receipt'])
                        self.assertEqual((receipt['specialized_at'],receipt['outputs']),('home-c',{'tools':2}))
                        self.assertEqual((p['seat'],p['resident'],p['cohort'],p['savings_delta'],p['treasury_delta']),
                                         ('c',PERSON,'c-hearth',1,-1))
                    self.assertEqual([x['outputs'] for x in at(r,26)['events'] if x['kind']=='goods_crafted'],[{'tools':2}])
                    final=at(r,27)['after']['mobility']
                    self.assertEqual((final['c']['treasury'],final['c']['accounts']['c-hearth']['savings'],
                                      final['c']['accounts']['c-hearth']['wages'],final['a']['accounts']['a-hearth']['wages']),
                                     (24-len(expected),3+len(expected),len(expected),0))
                    if key=='returned':
                        p=at(r,25)['after']['guild_placements']['home-c']
                        self.assertEqual((p['status'],p['end_turn'],p['end_reason']),('ended',25,'resident_relocated'))

    def test_exact_restart_and_opt_in_prerequisites(self):
        for seed,worlds in self.worlds.items():
            for key,replay in worlds.items():
                with self.subTest(seed=seed,key=key):
                    cfg=engine.prepare(replay['scenario'])
                    wrong=copy.deepcopy(replay['scenario']);wrong['welfare']=False
                    with self.assertRaisesRegex(ValueError,'portable_guild_jobs requires'):
                        engine.prepare(wrong)
                    off=copy.deepcopy(replay['scenario']);off.pop('portable_guild_jobs')
                    clean=engine.prepare(off);w=engine.start(clean)
                    self.assertNotIn('portable_guild_jobs',w)
                    self.assertNotIn('home_jobs',engine.observe(clean,w,'a',0)['guild_placements'])
                    prefix=json.loads(json.dumps(replay['turns'][:24]))
                    w=engine.resume(cfg,prefix)
                    for row in replay['turns'][24:]:
                        rebuilt=engine.record(cfg,w,row['decisions'],row['turn']-1)
                        self.assertEqual(rebuilt,row)
                        w=rebuilt['after']
