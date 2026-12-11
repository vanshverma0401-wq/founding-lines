"""Actual maturation, bounded payroll, and exact reversibility of the replays."""
import json
from copy import deepcopy
import unittest

import engine
import guild_placements
from orders import interpret, model_grammar, OrderTargetError
from guild_advancement_fixture import run, CASES, SEEDS, SITE, MENTORSHIP, LEARNER, PERSON, RETURN


def at(r,n):
    return r['turns'][n-1]


def events(r,kind):
    return [(t['turn'],e) for t in r['turns'] for e in t['events'] if e['kind']==kind]


class AdvancementTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.runs={seed:{case:run(seed,case) for case in CASES} for seed in SEEDS}

    def test_named_course_and_proved_paid_work_gate_the_promotion(self):
        for seed,runs in self.runs.items():
            r=runs['promoted']; no=runs['untrained']
            with self.subTest(seed=seed):
                self.assertEqual(r['turns'][:17],no['turns'][:17])
                self.assertIn(SITE+'@'+LEARNER,at(r,20)['observations']['c']['targets']['staff_toolworks'])
                self.assertNotIn(SITE+'@'+LEARNER,at(no,20)['observations']['c']['targets']['staff_toolworks'])
                self.assertNotIn(SITE,at(r,23)['observations']['c']['targets']['promote_toolworks'])
                rec=at(r,24);obs=rec['observations']['c'];action=rec['decisions']['c']['action']
                self.assertEqual(interpret(action,obs)['target'],SITE)
                self.assertIn(SITE,obs['targets']['promote_toolworks'])
                for s in 'abd':
                    with self.assertRaises(OrderTargetError):interpret(action,rec['observations'][s])
                rule=next(line for line in model_grammar(obs,engine.allowed_orders(obs)).splitlines()
                          if 'promote_toolworks' in line)
                self.assertTrue(rule.endswith('work-1'))
                self.assertNotIn(SITE,at(no,24)['observations']['c']['targets']['promote_toolworks'])
                self.assertEqual(len(events(no,'guild_placement_deferred')),2)
                ((n,promoted),)=events(r,'guild_placement_promoted')
                self.assertEqual((n,promoted['resident'],promoted['mentorship'],promoted['effective_turn'],
                                  promoted['deltas'],promoted['private_to']),(24,LEARNER,MENTORSHIP,25,{'timber':-1},['c']))
                start=at(r,24)['before']['guild_placements'][SITE]
                end=at(r,24)['after']['guild_placements'][SITE]
                self.assertEqual((start['started'],start['until'],start['payments']),
                                 (end['started'],end['until'],end['payments']))

    def test_same_real_output_differs_only_in_finite_money_and_no_receipt_no_pay(self):
        expected={'promoted':[(23,1,0),(26,2,1)],'ordinary':[(23,1,0),(26,1,0)],
                  'interrupted':[(23,1,0)],'untrained':[]}
        for seed,runs in self.runs.items():
            with self.subTest(seed=seed):
                self.assertEqual(runs['promoted']['turns'][:23],runs['ordinary']['turns'][:23])
                self.assertEqual(runs['promoted']['turns'][:24],runs['interrupted']['turns'][:24])
                for key,r in runs.items():
                    pay=events(r,'guild_payroll_paid')
                    self.assertEqual([(n,e['savings_delta'],e['advancement_bonus']) for n,e in pay],expected[key])
                    for n,wage in pay:
                        receipt=next(x for x in at(r,n)['events'] if x['id']==wage['production_receipt'])
                        self.assertEqual((wage['resident'],wage['cohort'],wage['savings_delta']+wage['treasury_delta'],
                                          receipt['specialized_at'],receipt['outputs']),
                                         (LEARNER,'c-hearth',0,SITE,{'tools':2}))
                    final=at(r,28)['after']; paid=sum(e['savings_delta'] for _,e in pay)
                    self.assertEqual((final['mobility']['c']['treasury'],final['mobility']['c']['accounts']['c-hearth']['savings']),
                                     (24-paid,3+paid))
                    self.assertEqual(final['migration']['requests'][RETURN]['status'],'completed')
                    self.assertIn(PERSON,final['generations']['a']['residents'])
                    outputs=[x['outputs'] for x in at(r,26)['events'] if x['kind']=='goods_crafted']
                    self.assertEqual(outputs,[] if key=='interrupted' else [{'tools':2}])
                    self.assertEqual([x['outputs'] for x in at(r,28)['events'] if x['kind']=='goods_crafted'],[{'tools':1}])
                    if key!='untrained':
                        p=final['guild_placements'][SITE]
                        self.assertEqual((p['status'],p['end_turn']),('ended',27))
                self.assertIn('promotion',at(runs['interrupted'],27)['after']['guild_placements'][SITE])

    def test_json_checkpoint_replays_before_and_after_paid_promotion(self):
        for seed,runs in self.runs.items():
            for key,r in runs.items():
                with self.subTest(seed=seed,key=key):
                    c=engine.prepare(r['scenario'])
                    off=deepcopy(r['scenario']);off.pop('guild_advancement')
                    c0=engine.prepare(off);o=engine.observe(c0,engine.start(c0),'c',0)
                    self.assertNotIn('promote_toolworks',engine.allowed_orders(o))
                    for cut in (23,24):
                        w=engine.resume(c,json.loads(json.dumps(r['turns'][:cut])))
                        for row in r['turns'][cut:]:
                            new=engine.record(c,w,row['decisions'],row['turn']-1)
                            self.assertEqual(new,row);w=new['after']

    def test_residual_credit_pays_base_first_not_unfunded_bonus_or_duplicate_receipt(self):
        r=self.runs[SEEDS[0]]['promoted']
        w=deepcopy(at(r,26)['before']); out=deepcopy(w)
        receipt=next(e for e in at(r,26)['events'] if e['kind']=='goods_crafted')
        for q in (0,1):
            trial=deepcopy(out);trial['mobility']['c']['treasury']=q;emitted=[]
            guild_placements.advance(w,trial,{}, {},25,[receipt,receipt],
                  lambda kind,seat,text,**kw:emitted.append((kind,seat,kw)))
            got=[e for kind,s,e in emitted if kind=='guild_payroll_paid']
            self.assertEqual(len(got),q)
            if q:self.assertEqual((got[0]['savings_delta'],got[0]['advancement_bonus']),(1,0))
            self.assertEqual(trial['mobility']['c']['treasury'],0)
