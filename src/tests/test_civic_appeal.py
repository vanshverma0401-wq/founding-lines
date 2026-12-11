from copy import deepcopy
from unittest import TestCase
import engine
import civic_appeal
from civic_appeal_fixture import fixture,APPEAL,CASE,TILE


class CivicAppeal(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.replays={x:fixture(x,13) for x in ('remedy','declined','upheld','interrupted')}

    def row(self,n,x='remedy'):
        return self.replays[x]['turns'][n-1]

    def case(self,n,x='remedy'):
        return self.row(n,x)['after']['civic_appeal']['cases'][CASE]

    def events(self,n,kind,x='remedy'):
        return [e for e in self.row(n,x)['events'] if e['kind']==kind]

    def test_actual_denied_title_can_receive_a_bound_material_remedy(self):
        self.assertEqual(self.row(11)['after']['land_governance']['a']['appeals'][APPEAL]['status'],'denied')
        self.assertEqual(self.case(16)['decision'],'mixed')
        old=self.row(15)['after']['land_governance']['a']['titles'][TILE]
        fresh=self.row(16)['after']['land_governance']['a']['titles'][TILE]
        self.assertEqual(old['revision'],fresh['revision'])
        self.assertEqual((old['use'],fresh['use']),('commons','mixed'))
        self.assertEqual(self.row(16)['after']['ownership'][TILE],'a')
        self.assertIn(TILE,self.row(17)['observations']['a']['targets']['plant'])
        self.assertTrue(self.events(17,'field_planted'))
        for branch in ('upheld','declined','interrupted'):
            self.assertFalse(self.events(17,'field_planted',branch))

    def test_term_rollover_invalidates_real_signatures_and_requires_both_again(self):
        self.assertEqual(self.case(13)['signatures'],{'a':{'term':2,'delegate':'a-river'},
                                                    'c':{'term':2,'delegate':'c-river'}})
        self.assertEqual((self.case(14)['status'],self.case(14)['signatures']),('paused',{}))
        self.assertIsNone(self.case(14)['authorized'])
        self.assertTrue(self.events(14,'civic_review_deferred'))
        self.assertEqual(self.case(15)['signatures'],{'a':{'term':3,'delegate':'a-hearth'},
                                                    'c':{'term':3,'delegate':'c-hearth'}})
        self.assertEqual(self.case(15)['status'],'authorized')
        self.assertEqual(self.case(21,'interrupted')['status'],'expired')
        self.assertEqual(self.case(13,'declined')['status'],'declined')
        self.assertEqual(self.case(16,'upheld')['decision'],'uphold')

    def test_docket_privacy_and_reviewer_readiness(self):
        r=lambda n,s:self.row(n)['observations'][s]['civic_appeal']['docket']
        self.assertNotIn('evidence',r(13,'c')[CASE])
        self.assertEqual(r(14,'c')[CASE]['evidence']['tile'],TILE)
        self.assertNotIn('evidence',r(15,'c')[CASE])
        self.assertEqual(r(16,'c')[CASE]['evidence']['local_decision']['status'],'denied')
        for n in (13,14,15,16,17):
            self.assertEqual(r(n,'d'),{})
        [deny]=self.events(13,'civic_review_deferred')
        self.assertEqual(deny['private_to'],['d']);self.assertNotIn('case',deny)
        [remedy]=self.events(16,'civic_review_resolved')
        self.assertEqual(remedy['private_to'],['a','c'])

    def test_ownership_change_closes_exact_title_without_issuing_remedy(self):
        row=self.row(15);w=deepcopy(row['after']);o=deepcopy(w)
        o['ownership'][TILE]='d'
        c=engine.prepare(self.replays['remedy']['scenario'])
        obs={s:engine.observe(c,w,s,15) for s in 'abcd'}
        evt=[]
        civic_appeal.advance(w,o,{'c':{'order':'decide_civic_review','target':CASE+'@mixed'}},
                             obs,15,lambda *x,**d:evt.append((x,d)))
        self.assertEqual(o['civic_appeal']['cases'][CASE]['status'],'ended_jurisdiction')
        self.assertEqual(o['land_governance']['a']['titles'][TILE]['use'],'commons')
        self.assertNotIn('civic_review_resolved',[x[0][0] for x in evt])

    def test_exact_resume_open_authorized_paused_or_resolved(self):
        r=self.replays['remedy']; c=engine.prepare(r['scenario'])
        for t in (12,13,14,15,16):
            self.assertEqual(engine.digest(engine.resume(c,r['turns'][:t])),self.row(t)['checkpoint_sha256'])
            self.assertEqual(fixture('remedy',t)['replay_sha256'],r['replay_sha256'])
        d=deepcopy(r['scenario']);d.pop('diplomacy')
        with self.assertRaisesRegex(ValueError,'requires jurisdiction and diplomacy'):engine.prepare(d)
