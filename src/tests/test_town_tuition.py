"""Intertown opportunity funded solely with verified paid receipts and conserved savings."""
import json
from copy import deepcopy
import unittest
import engine
from orders import interpret, model_grammar, OrderTargetError
from town_tuition_fixture import run, CASES, SEEDS, TOWN, SOURCE, FAMILY, LEARNER, EARNER, TARGET


def at(r,n):return r['turns'][n-1]


def events(r,kind):
    return [(t['turn'],e) for t in r['turns'] for e in t['events'] if e['kind']==kind and e['seat']=='c']


class TownTuitionTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.runs={seed:{k:run(seed,k) for k in CASES} for seed in SEEDS}

    def test_real_wage_and_owned_town_gate_a_private_model_order(self):
        for seed,cases in self.runs.items():
            r=cases['funded'];weak=cases['insufficient_earnings'];no_town=cases['no_town']
            with self.subTest(seed=seed):
                n,receipt=events(r,'colony_founded')[0]
                self.assertEqual((n,receipt['settlement'],receipt['relocated']),(33,TOWN,3))
                self.assertNotIn(TARGET,at(r,33)['observations']['c']['targets']['fund_town_tuition'])
                rec=at(r,34);o=rec['observations']['c'];action=rec['decisions']['c']['action']
                self.assertEqual(interpret(action,o)['target'],TARGET)
                rule=next(x for x in model_grammar(o,engine.allowed_orders(o)).splitlines() if 'fund_town_tuition' in x)
                self.assertTrue(rule.endswith('work-1'))
                for s in 'abd':
                    private=rec['observations'][s]
                    self.assertFalse(private['town_tuition']['earned'])
                    with self.assertRaises(OrderTargetError):interpret(action,private)
                for q,wages in ((r,[1,2]),(weak,[1,1]),(no_town,[1,2])):
                    prior=at(q,34)['before']['town_tuition']['c']
                    self.assertEqual(prior['earnings'][EARNER]['credited'],sum(wages))
                    pay=events(q,'guild_payroll_paid')
                    self.assertEqual([p['savings_delta'] for _,p in pay],wages)
                    for n,p in pay:
                        fact=prior['receipts'][p['production_receipt']]
                        self.assertEqual((fact['turn'],fact['credits'],fact['resident']),(n,p['savings_delta'],LEARNER))
                    self.assertEqual(TARGET in at(q,34)['observations']['c']['targets']['fund_town_tuition'],q is r)
                self.assertEqual(at(weak,34)['before']['mobility']['c']['accounts'][SOURCE]['savings'],5)
                self.assertFalse(events(weak,'town_tuition_funded'))
                self.assertFalse(events(no_town,'town_tuition_funded'))
                self.assertNotIn(TARGET,at(r,35)['observations']['c']['targets']['fund_town_tuition'])

    def test_actual_savings_and_later_apprenticeship_wages_conserve_credit(self):
        for seed,cases in self.runs.items():
            r=cases['funded'];held=cases['held'];unspent=cases['not_spent']
            with self.subTest(seed=seed):
                self.assertEqual(r['turns'][:33],held['turns'][:33])
                self.assertEqual(r['turns'][:34],unspent['turns'][:34])
                row=at(r,34);old,new=(row[k]['mobility']['c'] for k in ('before','after'))
                self.assertEqual([old['accounts'][k]['savings'] for k in (SOURCE,FAMILY)],[6,1])
                self.assertEqual([new['accounts'][k]['savings'] for k in (SOURCE,FAMILY)],[4,3])
                self.assertEqual(old['treasury'],new['treasury'])
                (n,grant),=events(r,'town_tuition_funded')
                self.assertEqual((n,grant['source_savings_delta'],grant['recipient_savings_delta'],grant['private_to']),
                                 (34,-2,2,['c']))
                self.assertEqual(row['after']['town_tuition']['c']['earnings'][EARNER]['pledged'],2)
                self.assertIn(FAMILY+'@craftworker',at(r,35)['observations']['c']['targets']['apprentice'])
                self.assertNotIn(FAMILY+'@craftworker',at(held,35)['observations']['c']['targets']['apprentice'])
                self.assertEqual([n for n,_ in events(r,'apprenticeship_completed')],[37])
                self.assertEqual([(n,p['cohort'],p['savings_delta']) for n,p in events(r,'cohort_wage_paid')],
                                 [(38,FAMILY,2),(39,FAMILY,2),(40,FAMILY,2)])
                for key,q in cases.items():
                    w=at(q,40)['after']['mobility']['c']; a=w['accounts']
                    self.assertEqual(w['treasury']+w['cooperative']['escrow']+sum(p['savings'] for p in a.values()),28)
                    self.assertEqual(a[FAMILY]['wages'],6 if key=='funded' else 0)
                    self.assertEqual(a[FAMILY]['savings'],7 if key=='funded' else 3 if key=='not_spent' else 1)
                    self.assertEqual(a[FAMILY]['credentials'],['craftworker'] if key=='funded' else [])

    def test_exact_json_restart_and_unfunded_effort_control(self):
        for seed,cases in self.runs.items():
            r=cases['funded'];row=at(r,34);cfg=engine.prepare(r['scenario'])
            with self.subTest(seed=seed):
                d=deepcopy(row['decisions']);a=d['c']['action'];a['wood']+=a['effort'];a['effort']=0
                no=engine.record(cfg,row['before'],d,33)
                rejected,=[x for x in no['events'] if x['kind']=='town_tuition_deferred']
                self.assertEqual((rejected['reason'],rejected['deltas']),('unassigned_work',{}))
                self.assertFalse(no['after']['town_tuition']['c']['grants'])
                for q in cases.values():
                    c=engine.prepare(q['scenario'])
                    for cut in (33,36):
                        w=engine.resume(c,json.loads(json.dumps(q['turns'][:cut])))
                        for old in q['turns'][cut:]:
                            new=engine.record(c,w,old['decisions'],old['turn']-1)
                            self.assertEqual(new,old);w=new['after']
