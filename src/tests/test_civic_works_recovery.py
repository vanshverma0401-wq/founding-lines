"""Verified staged civilian recovery, escrow, visibility and dated resumption."""
from copy import deepcopy
import json
import unittest

import engine
from orders import interpret, model_grammar, OrderTargetError
from civic_works_recovery_fixture import run, CASES, SEEDS, SITE, KEY, OLD, NEW


def at(r,n):return r['turns'][n-1]


def events(r,kind):
    return [(t['turn'],e) for t in r['turns'] for e in t['events'] if e['kind']==kind]


class CivicWorksRecoveryTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.runs={seed:{k:run(seed,k) for k in CASES} for seed in SEEDS}

    def test_transfer_revokes_old_authority_without_inheriting_paid_work(self):
        for seed,cases in self.runs.items():
            for key,r in cases.items():
                with self.subTest(seed=seed,key=key):
                    shared=at(r,12)
                    self.assertEqual((shared['before']['ownership'][SITE],shared['after']['ownership'][SITE]),('a','c'))
                    site=shared['after']['recovery']['sites'][SITE]
                    self.assertEqual((site['owner'],site['administration'],site['status']),('c',None,'suspended'))
                    book=shared['before']['service_works']['active'][OLD]
                    self.assertEqual((book['escrow'],book['spent'],book['finished_steps']),(2,2,1))
                    end,=shared['after']['service_works']['history']
                    self.assertEqual((end['admin'],end['reason'],end['escrow'],end['refund'],end['spent']),
                                     ('a','charter_interrupted',0,2,2))
                    refunds=[e for _,e in events(r,'service_works_closed') if e['works']==OLD]
                    self.assertEqual(len(refunds),1)
                    self.assertEqual((refunds[0]['deltas'],refunds[0]['private_to']),
                                     ({'timber':2,'service_escrow':-2},['a']))
                    self.assertEqual(shared['before']['seats']['a']['shelter'],shared['after']['seats']['a']['shelter'])
                    self.assertIn(OLD,shared['observations']['a']['targets']['work_service_works'])
                    self.assertTrue(any(e['kind']=='service_works_deferred' and e['reason']=='commitment_closed_before_work'
                                        for e in shared['events']))
                    self.assertFalse(at(r,13)['observations']['c']['service_works']['recent_history'])

    def test_rebuilt_scope_and_named_legal_orders(self):
        for seed,cases in self.runs.items():
            r=cases['completed'];unratified=cases['one_sided']
            with self.subTest(seed=seed):
                self.assertEqual(at(r,13)['after']['recovery']['sites'][SITE]['status'],'restoring')
                (n,funded),=events(r,'civic_recovery_funded')
                self.assertEqual((n,funded['deltas']),(13,{'food':-3,'timber':-2}))
                self.assertEqual(at(r,15)['after']['recovery']['sites'][SITE]['administration'],'c')
                self.assertNotIn(KEY,at(r,15)['observations']['c']['targets']['book_service_works'])
                row=at(r,17);o=row['observations']['c']
                self.assertIn(KEY,o['targets']['book_service_works'])
                self.assertIn(KEY,o['targets']['deliver_service_grant'])
                self.assertNotIn(KEY,at(unratified,17)['observations']['c']['targets']['book_service_works'])
                self.assertEqual(interpret(row['decisions']['c']['action'],o)['target'],KEY)
                with self.assertRaises(OrderTargetError):interpret(row['decisions']['c']['action'],row['observations']['b'])
                line=next(x for x in model_grammar(o,engine.allowed_orders(o)).splitlines() if 'book_service_works' in x)
                self.assertTrue(line.endswith('work-1'))
                self.assertNotIn(KEY,at(r,18)['observations']['c']['targets']['deliver_service_grant'])
                self.assertIn(NEW,at(r,18)['observations']['a']['service_works']['active'])
                self.assertNotIn(NEW,at(r,18)['observations']['a']['targets']['work_service_works'])
                for s in 'bd':self.assertFalse(at(r,18)['observations'][s]['service_works']['active'])

    def test_actual_shelter_population_and_ledger_vs_withdrawal_and_old_grant(self):
        for seed,cases in self.runs.items():
            work,stop,instant,no=[cases[k] for k in CASES]
            with self.subTest(seed=seed):
                self.assertEqual(work['turns'][:18],stop['turns'][:18])
                self.assertEqual(work['turns'][:16],instant['turns'][:16])
                self.assertEqual(work['turns'][:13],no['turns'][:13])
                self.assertEqual(at(work,18)['after']['seats']['a']['shelter'],16)
                self.assertEqual(at(instant,17)['after']['seats']['a']['shelter'],17)
                for r,expected in ((work,(18,18)),(stop,(16,16)),(instant,(17,17)),(no,(16,16))):
                    w=at(r,23)['after'];a=w['seats']['a']
                    self.assertEqual((a['shelter'],a['population']),expected)
                    for t in r['turns']:
                        st=t['after']
                        for s in engine.SEATS:
                            self.assertEqual(len(st['generations'][s]['residents']),st['seats'][s]['population'])
                        if t['turn']<18:continue
                        for q in st['service_works']['history']:
                            self.assertEqual(q['spent']+q.get('refund',0),4)
                        for q in st['service_works']['active'].values():
                            self.assertEqual(q['spent']+q['escrow'],4)
                    self.assertFalse(w['service_works']['active'])
                (n,done),=events(work,'service_works_completed')
                self.assertEqual((n,done['shelter'],done['private_to']),(19,2,['a','c']))
                (n,credited),=events(work,'service_works_shelter_added')
                self.assertEqual((n,credited['seat'],credited['deltas']),(19,'a',{'shelter':2}))
                ((n,closed),)=[x for x in events(stop,'service_works_closed') if x[1]['works']==NEW]
                self.assertEqual((n,closed['reason'],closed['refund']),(19,'consent_or_access_ended',2))
                self.assertFalse(events(stop,'service_works_completed'))
                self.assertFalse(events(no,'service_pass_authorized'))
                self.assertEqual(at(work,19)['after']['seats']['a']['open_lodging'],1)

    def test_exact_json_resume_and_legacy_opt_out(self):
        for seed,cases in self.runs.items():
            r=cases['completed'];c=engine.prepare(r['scenario'])
            with self.subTest(seed=seed):
                old=deepcopy(r['scenario']);old.pop('service_works')
                opt=engine.prepare(old);o=engine.observe(opt,engine.start(opt),'a',0)
                self.assertNotIn('service_works',o)
                self.assertNotIn('book_service_works',engine.allowed_orders(o))
                for replay in cases.values():
                    for cut in (11,18):
                        w=engine.resume(c,json.loads(json.dumps(replay['turns'][:cut])))
                        for t in replay['turns'][cut:]:
                            row=engine.record(c,w,t['decisions'],t['turn']-1)
                            self.assertEqual(row,t);w=row['after']

    def test_sponsor_can_cancel_a_live_commitment_with_one_refund(self):
        for seed,cases in self.runs.items():
            r=cases['completed'];row=at(r,19);cfg=engine.prepare(r['scenario'])
            with self.subTest(seed=seed):
                choice=deepcopy(row['decisions'])
                choice['c']['action'].update(order='cancel_service_works',target=NEW)
                self.assertIn(NEW,row['observations']['c']['targets']['cancel_service_works'])
                self.assertNotIn(NEW,row['observations']['a']['targets']['cancel_service_works'])
                branch=engine.record(cfg,row['before'],choice,18)
                (ended,)= [e for e in branch['events'] if e['kind']=='service_works_closed']
                self.assertEqual((ended['reason'],ended['refund']),('administrator_cancelled',2))
                self.assertEqual(branch['after']['seats']['a']['shelter'],16)
                self.assertFalse(branch['after']['service_works']['active'])
