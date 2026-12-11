"""Institutional transfer that survives actual age transitions."""
from copy import deepcopy
import json
import unittest

import engine
import generations
from orders import interpret, model_grammar, OrderTargetError
from archive_succession_fixture import run, ARCHIVE, COURSE, SUCCESSOR, LEARNER, PERSON, MENTORSHIP, SEEDS, CASES


def at(replay,n):return replay['turns'][n-1]


def events(replay,kind):
    return [(t['turn'],ev) for t in replay['turns'] for ev in t['events'] if ev['kind']=='archive_succession_'+kind]


class ArchiveSuccessionTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.runs={s:{k:run(s,k) for k in CASES} for s in SEEDS}

    def test_actual_turnover_gates_private_new_opportunity(self):
        for seed,cases in self.runs.items():
            r=cases['completed'];no=cases['unrecorded']
            with self.subTest(seed=seed):
                a=at(r,20)['observations']['c'];b=at(r,29)['observations']['c']
                self.assertIn(LEARNER,a['targets']['preserve_occupation'])
                self.assertFalse(at(r,19)['observations']['c']['targets']['enroll_archive_successor'])
                self.assertFalse(at(r,26)['observations']['c']['targets']['enroll_archive_successor'])
                baseline=at(r,28)['after'];self.assertEqual(baseline['generations']['c']['era'],'scholastic')
                prior=baseline['generations']['c']['residents'][LEARNER]
                apprentice=baseline['generations']['c']['residents'][SUCCESSOR]
                self.assertEqual((generations.age_group(prior,28),prior['occupation']),('elder','artisan'))
                self.assertGreater(apprentice['entered_turn'],0)
                self.assertNotIn(PERSON,baseline['generations']['c']['residents'])
                key=ARCHIVE+'@'+SUCCESSOR
                self.assertIn(key,b['targets']['enroll_archive_successor'])
                self.assertNotIn(key,at(no,29)['observations']['c']['targets']['enroll_archive_successor'])
                action=at(r,29)['decisions']['c']['action']
                self.assertEqual(interpret(action,b)['target'],key)
                for seat in 'abd':
                    o=at(r,29)['observations'][seat]
                    self.assertFalse(o['archive_succession']['records'])
                    with self.assertRaises(OrderTargetError):interpret(action,o)
                line=next(x for x in model_grammar(b,engine.allowed_orders(b)).splitlines() if key in x)
                self.assertTrue(line.endswith('work-1'))
                self.assertFalse(at(r,30)['observations']['c']['targets']['enroll_occupation'].count(SUCCESSOR+'@artisan'))

    def test_real_paid_retention_and_controls(self):
        for seed,cases in self.runs.items():
            yes,denied,late,no=[cases[k] for k in CASES]
            with self.subTest(seed=seed):
                self.assertEqual(yes['turns'][:30],denied['turns'][:30])
                self.assertEqual(yes['turns'][:30],late['turns'][:30])
                self.assertEqual(yes['turns'][:19],no['turns'][:19])
                for k,r in cases.items():
                    w=at(r,36)['after'];p=w['generations']['c']['residents'][SUCCESSOR]
                    self.assertEqual(p['cohort'],'c-river')
                    self.assertEqual(w['heritage']['c']['groups']['c-river']['identity'],'heritage-c-river')
                    pay={kind:[(n,e['deltas']) for n,e in events(r,kind)] for kind in ('preserved','enrolled')}
                    self.assertEqual(pay,{'preserved':[],'enrolled':[]} if k=='unrecorded' else
                                         {'preserved':[(20,{'timber':-3})],'enrolled':[(29,{'timber':-2})]})
                    if k!='unrecorded':
                        record=w['archive_succession']['c']['records'][ARCHIVE]
                        self.assertEqual((record['identity'],record['language'],record['source_mentor'],record['source_course']),
                                         ('heritage-c-hearth','Seed Speech',PERSON,MENTORSHIP))
                    self.assertEqual(p['occupation'],'artisan' if k=='completed' else None)
                    self.assertIsNone(w['archive_succession']['c']['course'])
                    actual=next(e['timber'] for e in at(r,36)['events'] if e['seat']=='c' and e['kind']=='production')
                    wood=at(r,36)['decisions']['c']['action']['wood']
                    self.assertEqual(actual,wood+(1 if k=='completed' else 0))
                    self.assertEqual(at(r,36)['decisions']['c']['action'],at(yes,36)['decisions']['c']['action'])
                self.assertEqual([n for n,_ in events(yes,'completed')],[31])
                self.assertEqual([n for n,_ in events(denied,'cancelled')],[31])
                self.assertEqual([n for n,_ in events(late,'expired')],[33])
                self.assertEqual([n for n,_ in events(late,'deferred')],[34])
                self.assertNotIn(ARCHIVE+'@'+SUCCESSOR,at(yes,34)['observations']['c']['targets']['enroll_archive_successor'])
                self.assertIn(ARCHIVE+'@'+SUCCESSOR,at(late,34)['observations']['c']['targets']['enroll_archive_successor'])

    def test_age_interruption_and_exact_regeneration(self):
        for seed,cases in self.runs.items():
            r=cases['completed'];cfg=engine.prepare(r['scenario'])
            with self.subTest(seed=seed):
                row=at(r,29);dec=deepcopy(row['decisions']);p='resident-c-0015'
                target=ARCHIVE+'@'+p
                self.assertIn(target,row['observations']['c']['targets']['enroll_archive_successor'])
                dec['c']['action']['target']=target
                branch=engine.record(cfg,row['before'],dec,28)
                row=engine.record(cfg,branch['after'],at(r,30)['decisions'],29)
                ((which,claim),)=events({'turns':[row]},'interrupted')
                self.assertEqual((which,claim['learner'],claim['deltas']),(30,p,{}))
                for replay in cases.values():
                    for cut in (27,30):
                        state=engine.resume(cfg,json.loads(json.dumps(replay['turns'][:cut])))
                        for orig in replay['turns'][cut:]:
                            new=engine.record(cfg,state,orig['decisions'],orig['turn']-1)
                            self.assertEqual(new,orig);state=new['after']
