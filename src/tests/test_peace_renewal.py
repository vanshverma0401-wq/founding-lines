from copy import deepcopy
from unittest import TestCase
import engine
import peace_renewal
import politics
from peace_renewal_fixture import fixture,PARENT,RENEWAL


class PeaceRenewalTest(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.replays={k:fixture(k,15) for k in ('accepted','refused','expired','withdrawn','second')}

    def row(self,t,branch='accepted'):
        return self.replays[branch]['turns'][t-1]

    def events(self,t,kind,branch='accepted'):
        return [e for e in self.row(t,branch)['events'] if e['kind']==kind]

    def term(self,t,branch='accepted',key=RENEWAL):
        return self.row(t,branch)['after']['politics']['peace_renewals'][key]

    def test_dates_gap_and_no_overnight_fictional_claim(self):
        self.assertEqual(self.term(15)['status'],'scheduled')
        self.assertEqual((self.term(15)['starts'],self.term(15)['until']),(16,21))
        self.assertEqual(self.row(15)['after']['politics']['terms'][PARENT]['until'],15)
        self.assertEqual(self.row(16)['after']['politics']['terms'][PARENT]['status'],'completed')
        self.assertTrue(self.events(16,'peace_renewal_active'))
        self.assertNotIn('c',self.row(16)['observations']['a']['targets']['declare_rivalry'])
        self.assertFalse(self.events(17,'contested'))
        self.assertIn('c',self.row(16,'refused')['observations']['a']['targets']['declare_rivalry'])
        self.assertTrue(self.events(16,'board_rivalry_declared','refused'))
        self.assertTrue(self.events(17,'contested','refused'))
        self.assertNotEqual(self.row(17)['after']['ownership']['t-06-07'],self.row(17,'refused')['after']['ownership']['t-06-07'])
        self.assertTrue(self.events(22,'peace_renewal_completed'))
        self.assertIn('c',self.row(22)['observations']['a']['targets']['declare_rivalry'])

    def test_private_independent_consent_and_terminal_refusal(self):
        for key in ('a','d'):
            self.assertNotIn(RENEWAL,self.row(15)['observations'][key]['targets']['accept_peace_renewal'])
        outsider=self.row(15)['observations']['d']
        self.assertEqual(outsider['peace_renewal']['register'],{})
        [defer]=self.events(15,'peace_renewal_deferred')
        self.assertEqual(defer['private_to'],['d']);self.assertNotIn('renewal',defer)
        self.assertIn(RENEWAL,self.row(15)['observations']['c']['targets']['accept_peace_renewal'])
        [accept]=self.events(15,'peace_renewal_accepted')
        self.assertEqual(accept['private_to'],['a','c'])
        self.assertEqual(accept['deltas'],{})
        for branch,state in [('refused','refused'),('expired','expired'),('withdrawn','withdrawn')]:
            self.assertEqual(self.term(15,branch)['status'],state)
            self.assertFalse(self.events(16,'peace_renewal_active',branch))
            self.assertTrue(self.events(16,'board_rivalry_declared',branch))

    def test_repeated_renewal_requires_new_consent_and_ends_by_itself(self):
        q=self.term(21,'second','renew-020-c')
        self.assertEqual((q['parent'],q['from'],q['to'],q['starts'],q['until']), (RENEWAL,'c','a',22,24))
        self.assertNotIn('c',self.row(22,'second')['observations']['a']['targets']['declare_rivalry'])
        self.assertEqual(self.term(22,'second')['status'],'completed')
        self.assertEqual(self.term(22,'second','renew-020-c')['status'],'active')
        self.assertEqual(self.term(25,'second','renew-020-c')['status'],'completed')
        self.assertFalse(politics.rival(self.row(25,'second')['after'],'a','c'))

    def test_scheduled_authority_loss_does_not_grant_successor_membership(self):
        w=deepcopy(self.row(15)['after'])
        p=w['politics'];p['charters']['c'].update(status='retired',controller='d')
        events=[]
        peace_renewal.close_retired(p,15,lambda *x,**y:events.append((x,y)))
        self.assertEqual(p['peace_renewals'][RENEWAL]['status'],'retired')
        self.assertEqual(events[0][1]['private_to'],['a','c'])
        self.assertNotIn(('a','c'),politics.blocking(w,16))
        self.assertNotIn(('a','d'),politics.blocking(w,16))
        o=engine.observe(engine.prepare(self.replays['accepted']['scenario']),w,'d',15)
        self.assertEqual(o['peace_renewal']['register'],{})

    def test_exact_interrupt_during_consent_or_boundary(self):
        for t in (14,15,16):
            built=fixture('accepted',t)
            self.assertEqual(built['replay_sha256'],self.replays['accepted']['replay_sha256'])
            self.assertEqual(engine.digest(engine.resume(engine.prepare(built['scenario']),built['turns'][:t])),
                             self.row(t)['checkpoint_sha256'])
        bad=deepcopy(self.replays['accepted']['scenario']);bad.pop('politics')
        with self.assertRaisesRegex(ValueError,'requires politics'):engine.prepare(bad)
