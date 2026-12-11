"""Bounded authored demography and dated consent tests."""
import json
import unittest

from a03_life_course_fixture import fixture, MIGRANT, RETURN, base
import engine
from completion_contract_audit import check_inventory


class LifeCourse(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases={(seed,c):fixture(seed,c) for seed in base.SEEDS for c in (False,True)}

    def test_life_stage_change_invalidates_existing_consent(self):
        for seed in base.SEEDS:
            normal,withdrawn=[self.cases[seed,c] for c in (False,True)]
            self.assertEqual(normal['turns'][:26],withdrawn['turns'][:26])
            for cancelled,r in ((False,normal),(True,withdrawn)):
                t8=r['turns'][7]; t25,t26,t27=r['turns'][24:27]; t51=r['turns'][50]
                p0=t8['before']['generations']['a']['residents'][MIGRANT]
                p1=t8['after']['generations']['c']['residents'][MIGRANT]
                self.assertEqual((p1['id'],p1['origin_seat'],p1['place']),(p0['id'],'a','home-c'))
                self.assertEqual(p1['migration_lineage'][0]['turn'],8)
                self.assertNotIn(MIGRANT,t8['after']['generations']['a']['residents'])
                self.assertIn(MIGRANT+'@a',t25['observations']['c']['targets']['propose_migration'])
                self.assertIn(RETURN+'@a-hearth',t26['observations']['a']['targets']['accept_migration'])
                self.assertNotIn(RETURN+'@b-hearth',t26['observations']['b']['targets']['accept_migration'])
                self.assertEqual(t26['after']['migration']['requests'][RETURN]['due_turn'],27)
                self.assertTrue(any(x['kind']=='migration_deferred' and x['seat']=='b' for x in t26['events']))
                detail='migration_cancelled' if cancelled else 'migration_failed'
                [end]=[x for x in t27['events'] if x['kind']==detail and x.get('request')==RETURN]
                self.assertEqual((end['private_to'],end['deltas']),(['a','c'],{'timber':1}))
                [aged]=[x for x in t27['events'] if x['kind']=='resident_aged' and x.get('resident')==MIGRANT]
                self.assertEqual((aged['seat'],aged['age_band']),('c','elder'))
                if not cancelled:
                    self.assertLess(t27['events'].index(aged),t27['events'].index(end))
                    self.assertIn('origin resident or consent conditions changed',end['text'])
                self.assertEqual(t27['after']['migration']['requests'][RETURN]['timber_escrow'],0)
                self.assertIn(MIGRANT,t27['after']['generations']['c']['residents'])
                self.assertNotIn(MIGRANT,t27['after']['generations']['a']['residents'])
                [lifespan]=[x for x in t51['events'] if x['kind']=='vital_lifespan_ended' and x.get('resident')==MIGRANT]
                self.assertEqual((lifespan['seat'],lifespan['deltas'],lifespan['private_to']),('c',{'population':-1},['c']))

    def test_census_balances_and_only_entitled_seats_receive_the_requests(self):
        for r in self.cases.values():
            c=engine.prepare(r['scenario'])
            births=set(); exited=set()
            for t in r['turns']:
                check_inventory(t,engine.SEATS,c['rules'])
                a=t['after']; total=set(); prior=set()
                for s in engine.SEATS:
                    people=set(a['generations'][s]['residents'])
                    pre=set(t['before']['generations'][s]['residents'])
                    self.assertFalse(total&people)
                    total|=people; prior|=pre
                    q=a['seats'][s]
                    self.assertEqual(len(people),q['population'])
                    self.assertEqual(q['population'],sum(g['population'] for g in a['society'][s]['cohorts'].values()))
                    self.assertEqual(q['open_lodging'],q['shelter']-q['population']-q['lodging_used'])
                    for move in t['observations'][s]['migration']['requests'].values():
                        self.assertIn(s,(move['source'],move['host']))
                for ev in t['events']:
                    pid=ev.get('resident')
                    if ev['kind']=='vital_birth':
                        self.assertNotIn(pid,births|prior);self.assertIn(pid,total);births.add(pid)
                    if ev['kind']=='vital_lifespan_ended':
                        self.assertIn(pid,prior);self.assertNotIn(pid,total|exited);exited.add(pid)
                    if ev['kind'] in ('migration_arrived','migration_departed'):
                        self.assertIn(pid,prior&total)
                self.assertNotIn(RETURN,t['observations']['b']['migration']['requests'])
                self.assertNotIn(RETURN,t['observations']['d']['migration']['requests'])
            self.assertGreater(len(births),0);self.assertGreater(len(exited),0)
            wet=a['migration']['summaries']
            self.assertEqual(sum(z['moved_in'] for z in wet.values()),sum(z['moved_out'] for z in wet.values()))
            self.assertEqual(sum(z['moved_in'] for z in wet.values()),1)

    def test_exact_json_restore_pending_authority_and_later_lifespan(self):
        for r in self.cases.values():
            c=engine.prepare(r['scenario'])
            for n in (7,26,50):
                w=json.loads(json.dumps(engine.resume(c,r['turns'][:n])))
                self.assertEqual(engine.digest(w),r['turns'][n-1]['checkpoint_sha256'])
                for old in r['turns'][n:]:
                    replay=engine.record(c,w,old['decisions'],old['turn']-1)
                    self.assertEqual(replay,old)
                    w=replay['after']
