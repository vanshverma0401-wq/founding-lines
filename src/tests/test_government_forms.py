from copy import deepcopy
import json
from unittest import TestCase

import engine
import government_forms
import institutions
import jurisdiction
from government_forms_fixture import fixture


class GovernmentFormsTest(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.main=fixture()
        cls.withdrawn=fixture(withdrawn=True)

    def test_explicit_ratification_delay_policy_and_ward_eligibility(self):
        rows=self.main['turns'];comp=self.withdrawn['turns']
        vote=next(e for e in rows[6]['events'] if e['kind']=='government_form_vote' and e['seat']=='a')
        self.assertTrue(vote['ballot']['passed'])
        self.assertEqual(rows[6]['after']['government_forms']['a']['current'],'resident_weighted')
        self.assertEqual(rows[7]['after']['government_forms']['a']['current'],'equal_wards')
        a=rows[18]['after']['land_governance']['a']['election'];b=comp[18]['after']['land_governance']['a']['election']
        self.assertEqual(a['population'],b['population'])
        self.assertEqual((a['totals'],b['totals']),({'a-hearth':1,'a-river':1},{'a-hearth':8,'a-river':6}))
        self.assertIsNone(a['delegate'])
        self.assertEqual(b['delegate'],'a-hearth')
        self.assertNotIn('t-06-05@commons',rows[19]['observations']['a']['targets']['register_title'])
        self.assertIn('t-06-05@commons',comp[19]['observations']['a']['targets']['register_title'])
        self.assertIn('field-t-06-05',rows[20]['after']['fields'])
        self.assertNotIn('field-t-06-05',comp[20]['after']['fields'])

    def test_subject_only_consent_fog_and_unauthorized_nominal_choice(self):
        rows=self.main['turns']
        unseen=rows[5]['observations']['b']['government_forms']
        self.assertIsNone(unseen['amendment'])
        self.assertEqual(unseen['history'],[])
        policies=[x for row in rows for x in row['events'] if x['kind'].startswith('government_form')]
        self.assertTrue(all(x['private_to']==[x['seat']] for x in policies))
        e=[x for x in rows[9]['events'] if x['kind']=='government_form_deferred']
        self.assertEqual([x['seat'] for x in e],['c'])
        self.assertEqual(rows[9]['after']['government_forms']['c']['current'],'resident_weighted')
        self.assertEqual(self.withdrawn['turns'][5]['after']['government_forms']['a']['history'][0]['status'],'withdrawn')

    def paired_ballot(self,form):
        w={'seats':{'a':{'timber':8,'population':14,'shelter':14}},
           'society':{'a':{'cohorts':{'a-hearth':{'population':8,'shelter':8,'strain':4},
                                     'a-river':{'population':6,'shelter':6,'strain':2}}}}}
        institutions.initialize(w);jurisdiction.initialize(w);government_forms.initialize(w)
        w['government_forms']['a']['current']=form
        w['institutions']['a']['active']={'id':'local-policy','program':'highest_need','status':'pending','votes_at':5}
        evs=[]
        institutions._due(w,'a',5,lambda kind,seat,text,**kw:evs.append((kind,kw)))
        return w,evs[0][1]

    def test_council_outcome_changes_with_same_groups_and_policy(self):
        _,prior=self.paired_ballot('resident_weighted')
        w,equal=self.paired_ballot('equal_wards')
        self.assertTrue(prior['passed'])
        self.assertEqual((prior['supporting_weight'],prior['vote_total_weight']),(8,14))
        self.assertFalse(equal['passed'])
        self.assertEqual((equal['supporting_weight'],equal['vote_total_weight']),(1,2))
        self.assertEqual(w['institutions']['a']['history'][0]['status'],'rejected')

    def test_weight_reduction_without_trust_is_real_failed_consent(self):
        w,_=self.paired_ballot('resident_weighted')
        p={'form':'equal_wards'}
        ballot=government_forms._decide(w,'a',p,5)
        self.assertFalse(ballot['passed'])
        self.assertEqual(ballot['supporting_weight'],6)
        w['institutions']['a']['trust']['a-hearth']=2
        ballot=government_forms._decide(w,'a',p,5)
        self.assertTrue(ballot['passed'])
        self.assertEqual([v['reason'] for v in ballot['votes'] if v['cohort']=='a-hearth'],['earned_civic_trust'])

    def test_legacy_replays_verify_byte_state_and_authored_restore(self):
        for name in ('scripted-jurisdiction.json','scripted-institutions.json'):
            p=engine.ROOT/'replays'/name
            self.assertTrue(p.is_file())
            self.assertTrue(engine.verify(json.loads(p.read_text())))
        conf=engine.prepare(self.main['scenario'])
        rows=self.main['turns']
        for n in (7,8,19,22):
            self.assertEqual(engine.digest(engine.resume(conf,rows[:n])),rows[n-1]['checkpoint_sha256'])
