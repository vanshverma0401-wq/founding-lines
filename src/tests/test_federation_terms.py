from copy import deepcopy
from unittest import TestCase
import civic
import engine
import federation
from federation_terms_fixture import fixture,CHARTER,PETITION


class FiniteFederationTerms(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.r={k:fixture(k,13) for k in ('meals','refused','no-votes','hold','early','default')}

    def row(self,n,k='meals'):
        return self.r[k]['turns'][n-1]

    def charter(self,n,k='meals'):
        return self.row(n,k)['after']['federation']['charters'][CHARTER]

    def ev(self,n,kind,k='meals'):
        return [e for e in self.row(n,k)['events'] if e['kind']==kind]

    def test_real_food_becomes_public_meals_not_unrestricted_stock(self):
        [grant]=self.ev(14,'federation_relief_paid')
        self.assertEqual(grant['private_to'],list('abc'))
        self.assertEqual(grant['deltas'],{'public_food':3,'federation_pool':-3})
        m=lambda k:next(e for e in self.ev(14,'meals',k) if e['seat']=='a')
        self.assertEqual((m('meals')['food'],m('meals')['public_food'],m('meals')['unfed']),(11,3,2))
        self.assertEqual((m('no-votes')['food'],m('no-votes')['public_food'],m('no-votes')['unfed']),(11,0,5))
        self.assertEqual(m('hold')['unfed'],5)
        self.assertEqual(self.row(14,'hold')['after']['civic']['reserves']['a']['food'],3)
        self.assertFalse(self.ev(14,'federation_relief_paid','no-votes'))
        self.assertFalse(self.ev(14,'federation_relief_paid','refused'))
        self.assertEqual(self.charter(10,'refused')['status'],'refused')

    def test_default_remedy_and_unpaid_remainder_never_accrue(self):
        self.assertEqual(self.charter(11)['membership']['c']['arrears'],2)
        self.assertIn(CHARTER,self.row(12)['observations']['c']['targets']['settle_federation'])
        self.assertTrue(self.ev(12,'federation_standing_restored'))
        self.assertIsNone(self.charter(16)['next_due'])
        self.assertEqual(self.charter(17,'default')['closed_arrears'],{'c':2})
        self.assertEqual(self.charter(17,'default')['final_refunds'],{'a':6,'b':6})
        self.assertEqual(self.charter(17,'default')['membership']['c']['arrears'],0)
        self.assertEqual(self.row(18,'default')['observations']['c']['targets']['settle_federation'],[])

    def test_finite_and_early_closure_refunds_once_with_private_leaver_receipts(self):
        for k,n,wanted in [('meals',17,'term_completed'),('early',16,'membership_closed')]:
            self.assertEqual(self.charter(n,k)['status'],wanted)
            self.assertEqual(self.charter(n,k)['pool'],0)
            self.assertEqual(self.charter(n,k)['final_refunds'],{'a':5,'b':5,'c':5})
            [closed]=self.ev(n,'federation_term_closed',k)
            self.assertEqual(closed['deltas'],{'federation_pool':-15,'private_food':15})
            self.assertFalse(self.ev(n+1,'federation_term_closed',k))
        self.assertEqual(self.ev(16,'federation_term_closed','early')[0]['private_to'],['a'])
        accounts=self.ev(16,'federation_term_account_closed','early')
        self.assertEqual({x['seat']:(x['private_to'],x['returned']) for x in accounts},
                         {s:([s],5) for s in 'abc'})
        self.assertNotIn(CHARTER,self.row(17,'early')['observations']['b']['federation']['charters'])

    def test_full_reserve_no_spend_and_unauthorized_observer(self):
        before=deepcopy(self.row(13)['after'])
        before['civic']['reserves']['a']['food']=civic.RULES['reserve_capacity']
        after=deepcopy(before)
        c=engine.prepare(self.r['meals']['scenario'])
        obs={s:engine.observe(c,before,s,13) for s in 'abcd'}
        self.assertNotIn(PETITION,obs['d']['federation']['petitions'])
        self.assertNotIn(PETITION,obs['d']['targets']['approve_federation'])
        events=[]
        federation.advance(before,after,{s:{'order':'approve_federation','target':PETITION} for s in 'bc'},
                           obs,13,lambda *a,**k:events.append((a,k)))
        self.assertEqual(after['federation']['charters'][CHARTER]['pool'],before['federation']['charters'][CHARTER]['pool'])
        self.assertEqual(after['civic']['reserves'],before['civic']['reserves'])
        self.assertEqual(after['federation']['petitions'][PETITION]['status'],'reserve_full')

    def test_exact_replay_restores_and_configuration_fails_closed(self):
        for k,n in [('meals',11),('meals',13),('meals',16),('early',15)]:
            r=self.r[k];c=engine.prepare(r['scenario'])
            self.assertEqual(engine.digest(engine.resume(c,r['turns'][:n])),self.row(n,k)['checkpoint_sha256'])
            self.assertEqual(fixture(k,n)['replay_sha256'],r['replay_sha256'])
        bad=deepcopy(self.r['meals']['scenario']);bad.pop('civic')
        with self.assertRaisesRegex(ValueError,'requires federation_continuity and civic reserves'):engine.prepare(bad)
