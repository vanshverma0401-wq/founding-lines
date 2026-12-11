"""Recorded, counterfactual authored validation of late knowledge and site options."""
from copy import deepcopy
import unittest

import engine as e
import learning_release_fixture as f


def ev(row,kind,seat='a'):
    return [x for x in row['events'] if x['kind']==kind and x['seat']==seat]


class LearningReleaseTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.domestic=f.run('domestic');cls.diffusion=f.run('diffusion')
        cls.local=cls.domestic['turns'];cls.cross=cls.diffusion['turns']

    def test_equal_start_two_affordances_and_later_prerequisite_changes(self):
        self.assertEqual(self.domestic['scenario_sha256'],self.diffusion['scenario_sha256'])
        self.assertEqual(self.domestic['initial'],self.diffusion['initial'])
        o=self.local[0]['observations']['a'];self.assertEqual(o,self.cross[0]['observations']['a'])
        self.assertEqual(o['targets']['begin_study'],['soil_study'])
        self.assertIn('a-hearth',o['targets']['commission_art'])
        self.assertEqual(o['targets']['enroll_occupation'],[])
        self.assertTrue(ev(self.local[0],'society_deferred'))
        self.assertEqual(self.local[4]['observations']['a']['targets']['begin_study'],['learning_house'])
        self.assertEqual(self.cross[4]['observations']['a']['targets']['begin_study'],['soil_study'])
        self.assertEqual(self.local[8]['observations']['a']['society']['capabilities'],['learning_house','soil_study'])
        self.assertIn('resident-a-0001@grower',self.local[8]['observations']['a']['targets']['enroll_occupation'])
        self.assertEqual(self.cross[8]['observations']['a']['targets']['enroll_occupation'],[])
        self.assertEqual(ev(self.local[4],'production')[0]['food_from_study'],3)
        self.assertEqual(ev(self.cross[4],'production')[0]['food_from_study'],0)

    def test_contact_and_delayed_private_transfer_new_opportunities_without_identity_replacement(self):
        T=self.cross
        self.assertNotIn('a',T[0]['observations']['c']['contacts'])
        self.assertIn('a',T[3]['observations']['c']['contacts'])
        self.assertTrue(ev(T[3],'practice_dispatched','c'))
        self.assertNotIn(f.COPY,T[5]['observations']['a']['targets']['start_interpretation'])
        self.assertTrue(ev(T[5],'heritage_deferred'))
        self.assertTrue(ev(T[5],'practice_delivered','c'))
        self.assertEqual(T[6]['observations']['a']['targets']['start_interpretation'],[f.COPY])
        self.assertFalse(T[6]['observations']['b']['culture']['exchanges'])
        self.assertEqual(T[6]['observations']['b']['targets']['start_interpretation'],[])
        self.assertEqual(ev(T[6],'interpretation_queued')[0]['deltas'],{'timber':-3})
        self.assertFalse(T[7]['observations']['a']['targets']['read_interpretation'])
        self.assertEqual(T[9]['observations']['a']['targets']['read_interpretation'],[f.ARCHIVE])
        w=T[-1]['after'];s=w['heritage']['a']
        self.assertEqual(s['interpreted'][f.ARCHIVE]['source']['origin_seat'],'c')
        self.assertEqual(s['readings'][f.ARCHIVE]['academy_education'],2)
        self.assertEqual(w['culture']['local']['a']['education_points'],4)
        self.assertEqual(f.summarize(self.domestic)['preserved_languages'],f.summarize(self.diffusion)['preserved_languages'])
        self.assertFalse(T[37]['observations']['a']['targets']['read_interpretation'])
        self.assertTrue(ev(T[37],'heritage_deferred'))
        self.assertTrue(any(ev(row,'ceremonial_gathering_held') for row in T))
        self.assertFalse(s['calendars'])
        self.assertTrue(s['art'])

    def test_branch_effects_have_outputs_and_verified_era_but_do_not_claim_model_rank(self):
        D,C=self.local,self.cross
        trials=f.summarize(self.domestic)
        self.assertEqual(trials['graduate_turns'],[11,14,17]);self.assertEqual(trials['era_turns'],[11,21])
        by_place=D[21]['observations']['a']['generations']['by_location']
        self.assertIn(f.OUTPOST,by_place)
        self.assertEqual(sum(by_place[f.OUTPOST][k] for k in ('young','adult','elder')),3)
        self.assertEqual(D[16]['after']['generations']['a']['era'],'scholastic')
        self.assertEqual(D[20]['after']['generations']['a']['era'],'networked')
        late=D[44]['after']['generations']['a']['residents']
        self.assertNotIn('resident-a-0002',late)
        self.assertTrue(ev(D[44],'vital_lifespan_ended'))
        self.assertEqual(f.summarize(self.domestic)['graduations_still_recorded'],2)
        self.assertTrue(ev(D[31],'education_deferred'))
        bonus=lambda t:ev(C[t-1],'production')[0]
        self.assertEqual(bonus(11)['timber']-C[10]['decisions']['a']['action']['wood']-bonus(11)['timber_from_land'],0)
        self.assertEqual(bonus(12)['timber']-C[11]['decisions']['a']['action']['wood']-bonus(12)['timber_from_land'],1)
        self.assertTrue(all(x['source']=='scripted' for r in (D,C) for row in r for x in row['decisions'].values()))

    def test_aged_or_unmaintained_capability_does_not_pay_ongoing_bonus(self):
        D,C=self.local,self.cross
        wood_extra=lambda r:ev(r,'production')[0]['timber']-r['decisions']['a']['action']['wood']-ev(r,'production')[0]['timber_from_land']
        self.assertEqual(wood_extra(D[19]),1)
        self.assertEqual(wood_extra(D[21]),0) # artisan now elder, retained biography not production
        before=C[21]['before']['market']['workshops']['a']['fuel']
        self.assertGreaterEqual(before,2)
        actual=[ev(C[i-1],'goods_crafted')[0] for i in (18,22,26)]
        self.assertEqual([v['outputs']['tools'] for v in actual],[2,1,2])
        self.assertEqual([v['inputs']['fuel'] for v in actual],[2,1,2])
        self.assertEqual([v.get('specialized_at') for v in actual],['home-a',None,'home-a'])
        self.assertTrue(ev(C[21],'development_interrupted'))
        self.assertTrue(ev(C[22],'development_serviced'))

    def test_both_paths_restart_and_hold_fallback_foils(self):
        for r in (self.domestic,self.diffusion):
            rules=e.prepare(r['scenario'])
            self.assertEqual(e.resume(rules,r['turns'][:24]),r['turns'][23]['after'])
            self.assertTrue(e.verify(r))
            broken=deepcopy(r['turns'][:24])
            broken[-1]['after']['seats']['a']['timber']+=1
            with self.assertRaisesRegex(ValueError,'deterministic resolution'):
                e.resume(rules,broken)
