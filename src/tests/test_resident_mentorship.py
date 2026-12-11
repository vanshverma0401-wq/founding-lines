"""Verified transmitted skill, source lineage, bounded attendance and scoped menus."""
from copy import deepcopy
import json
import unittest

import engine
from orders import interpret, model_grammar, OrderTargetError
from resident_mentorship_fixture import run, PERSON, LEARNER, MENTORSHIP, CASES, SEEDS, FIRST, RETURN
from resident_mentorship import ORDERS


def at(r,n):
    return r['turns'][n-1]


def events(r,kind):
    return [(t['turn'],e) for t in r['turns'] for e in t['events'] if e['kind']==kind]


class ResidentMentorshipTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.runs={seed:{k:run(seed,k) for k in CASES} for seed in SEEDS}

    def test_private_research_gate_and_model_visible_choices(self):
        for seed,cases in self.runs.items():
            r=cases['completed']
            with self.subTest(seed=seed):
                target=PERSON+'@'+LEARNER
                self.assertNotIn(target,at(r,15)['observations']['c']['targets']['begin_mentorship'])
                row=at(r,16); o=row['observations']['c']
                self.assertIn('learning_house',o['society']['capabilities'])
                self.assertEqual(o['resident_mentorship']['candidates'][target],
                                 {'occupation':'artisan','learner_cohort':'c-hearth'})
                action=row['decisions']['c']['action']
                self.assertEqual(interpret(action,o)['target'],target)
                self.assertIn('mentor',engine.prompt(o))
                lines=[line for line in model_grammar(o,engine.allowed_orders(o)).splitlines() if target in line]
                self.assertEqual(len(lines),1);self.assertTrue(lines[0].endswith('work-2'))
                for s in 'abd':
                    other=row['observations'][s]
                    self.assertNotIn(target,other['targets']['begin_mentorship'])
                    self.assertFalse(other['resident_mentorship']['history'])
                    with self.assertRaises(OrderTargetError):interpret(action,other)
                # The ordinary school would otherwise be able to bypass the active pupil reservation.
                self.assertNotIn(LEARNER+'@artisan',at(r,17)['observations']['c']['targets']['enroll_occupation'])
                self.assertIn(LEARNER+'@grower',o['targets']['enroll_occupation'])
                for kind in ('mentorship_started','mentorship_lesson','mentorship_completed'):
                    ((_,event),)=events(r,kind)
                    self.assertEqual(event['private_to'],['c'])

    def test_completion_transmits_real_skill_and_keeps_cultural_origin(self):
        for seed,cases in self.runs.items():
            finished,declined,interrupted=[cases[k] for k in CASES]
            with self.subTest(seed=seed):
                self.assertEqual(finished['turns'][:17],declined['turns'][:17])
                self.assertEqual(finished['turns'][:17],interrupted['turns'][:17])
                for key,r in cases.items():
                    start,=events(r,'mentorship_started')
                    self.assertEqual((start[0],start[1]['deltas']),(16,{'timber':-3}))
                    w=at(r,27)['after']
                    rec,=w['resident_mentorship']['c']['history']
                    self.assertEqual((rec['status'],rec['source_move'],rec['progress'],rec['finished_turn']),
                                     (key,FIRST,2 if key=='completed' else 1,25 if key=='interrupted' else 18))
                    self.assertIsNone(w['resident_mentorship']['c']['active'])
                    visitor=w['generations']['a']['residents'][PERSON]
                    pupil=w['generations']['c']['residents'][LEARNER]
                    self.assertEqual((visitor['occupation'],visitor['origin_heritage']['identity']),
                                     ('artisan','heritage-a-hearth'))
                    self.assertEqual((pupil['place'],pupil['cohort']),('home-c','c-hearth'))
                    self.assertEqual(w['heritage']['c']['groups']['c-hearth']['identity'],'heritage-c-hearth')
                    self.assertEqual(w['migration']['requests'][RETURN]['status'],'completed')
                    self.assertNotIn(PERSON,w['generations']['c']['residents'])
                    if key=='completed':
                        self.assertEqual((pupil['occupation'],pupil['occupation_provenance']['mentor']),
                                         ('artisan',PERSON))
                    else:self.assertIsNone(pupil['occupation'])
                    receipt=next(e for e in at(r,27)['events'] if e['kind']=='production' and e['seat']=='c')
                    raw=at(r,27)['decisions']['c']['action']['wood']
                    self.assertEqual(receipt['timber'],raw+(1 if key=='completed' else 0))
                self.assertEqual(at(finished,27)['decisions']['c']['action'],at(declined,27)['decisions']['c']['action'])
                ((n,ev),)=events(interrupted,'mentorship_deferred')
                self.assertEqual((n,ev['reason'],ev['deltas']),(26,'target_unavailable',{}))

    def test_exact_restart_and_legacy_isolation(self):
        for seed,cases in self.runs.items():
            for key,r in cases.items():
                with self.subTest(seed=seed,key=key):
                    cfg=engine.prepare(r['scenario'])
                    old=deepcopy(r['scenario']);old.pop('resident_mentorship')
                    base=engine.prepare(old);obs=engine.observe(base,engine.start(base),'c',0)
                    self.assertNotIn('resident_mentorship',obs)
                    self.assertTrue(set(ORDERS).isdisjoint(engine.allowed_orders(obs)))
                    for checkpoint in (17,24):
                        w=engine.resume(cfg,json.loads(json.dumps(r['turns'][:checkpoint])))
                        for row in r['turns'][checkpoint:]:
                            got=engine.record(cfg,w,row['decisions'],row['turn']-1)
                            self.assertEqual(got,row)
                            w=got['after']
