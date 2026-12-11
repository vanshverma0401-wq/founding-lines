from copy import deepcopy
from unittest import TestCase
import federation

KEY='fed-001-abc'
PET='fed-aid-004-a'


class FederationTests(TestCase):
    def setUp(self):
        self.w=federation.initialize({'seats':{s:{'food':30} for s in 'abcd'}})
        self.events=[]

    def observe(self,s,turn):
        return federation.observation(self.w,s,{'turn':turn,'own':self.w['seats'][s], 'harvest':3,
                 'contacts':{x:x for x in 'abcd' if x!=s},'targets':{}})

    def step(self,t,**ops):
        w=deepcopy(self.w)
        obs={s:self.observe(s,t) for s in self.w['seats']}
        active={s:{'order':q[0],'target':q[1]} for s,q in ops.items()}
        def ev(kind,seat,text,**d):self.events.append((kind,seat,d))
        def total(w):return sum(q['food'] for q in w['seats'].values())+sum(p['pool'] for p in w['federation']['charters'].values())
        federation.advance(w,self.w,active,obs,t-1,ev)
        self.assertEqual(total(w),total(self.w))

    @property
    def charter(self):
        return self.w['federation']['charters'][KEY]

    def formed(self):
        self.step(1,a=('invite_federation','b@c'))
        self.step(2,b=('ratify_federation',KEY),c=('ratify_federation',KEY))
        self.assertEqual(self.charter['next_due'],3)

    def test_explicit_no_blocks_entire_charter_even_with_other_consent(self):
        self.step(1,a=('invite_federation','b@c'))
        self.step(2,b=('ratify_federation',KEY),c=('refuse_federation',KEY))
        self.assertEqual(self.charter['status'],'refused')
        self.assertEqual(self.charter['pool'],0)
        self.assertNotIn(KEY,self.observe('d',3)['federation']['charters'])

    def test_four_person_proposal_is_valid_but_requires_all(self):
        self.assertIn('b@c@d',self.observe('a',1)['targets']['invite_federation'])
        self.step(1,a=('invite_federation','b@c@d'))
        key='fed-001-abcd'
        self.step(2,b=('ratify_federation',key),c=('ratify_federation',key))
        self.step(3);self.step(4)
        self.assertEqual(self.w['federation']['charters'][key]['status'],'expired')

    def test_breach_has_actual_menu_consequence_and_repayment_recovers_it(self):
        self.formed()
        self.step(3,a=('pay_federation',KEY),b=('pay_federation',KEY))
        self.assertEqual(self.charter['pool'],4)
        self.assertEqual(self.charter['membership']['c']['status'],'suspended')
        self.assertNotIn(KEY,self.observe('c',4)['targets']['petition_federation'])
        self.step(4,c=('settle_federation',KEY))
        self.assertEqual(self.charter['pool'],6)
        self.assertIn(KEY,self.observe('c',5)['targets']['petition_federation'])
        self.assertEqual(self.charter['membership']['c']['incidents'],
                         [{'turn':3,'status':'breached','food':0},{'turn':4,'status':'restored','food':2}])

    def test_independent_funded_relief_settles_once_and_outsider_never_sees_it(self):
        self.formed()
        self.step(3,**{s:('pay_federation',KEY) for s in 'abc'})
        self.step(4,a=('petition_federation',KEY))
        self.assertEqual(self.observe('d',5)['federation']['petitions'],{})
        self.assertNotIn(PET,self.observe('a',5)['targets']['approve_federation'])
        self.step(5,**{s:('pay_federation',KEY) for s in 'abc'},d=('approve_federation',PET))
        self.step(6,b=('approve_federation',PET),c=('approve_federation',PET))
        self.assertEqual(self.charter['pool'],9)
        self.assertEqual(self.w['federation']['petitions'][PET]['status'],'granted')
        self.step(7,**{s:('pay_federation',KEY) for s in 'abc'})
        self.assertEqual(len([q for q in self.events if q[0]=='federation_relief_paid']),1)
        self.assertEqual([q[2]['private_to'] for q in self.events if q[0]=='federation_relief_paid'],[['a','b','c']])

    def test_unaffordable_due_is_a_breach_not_a_negative_balance(self):
        self.formed()
        self.w['seats']['b']['food']=1
        self.step(3,**{s:('pay_federation',KEY) for s in 'abc'})
        self.assertEqual(self.w['seats']['b']['food'],1)
        self.assertEqual(self.charter['membership']['b']['arrears'],2)
        self.step(4,b=('settle_federation',KEY))
        self.assertEqual(self.charter['membership']['b']['status'],'suspended')
        self.assertEqual(self.w['seats']['b']['food'],1)


class FederationReplayTest(TestCase):
    def test_decisions_and_costs_survive_real_replay_and_refusal(self):
        import engine
        from federation_fixture import fixture, KEY, PET
        r=fixture();denied=fixture(refused=True)
        t=lambda n:r['turns'][n-1]
        d=lambda n:t(n)['after']['federation']['charters'][KEY]
        self.assertEqual(d(10)['ratified'],list('abcd'))
        self.assertEqual(d(11)['membership']['d']['arrears'],2)
        self.assertNotIn(KEY,t(12)['observations']['d']['targets']['petition_federation'])
        self.assertIn(KEY,t(13)['observations']['d']['targets']['petition_federation'])
        self.assertEqual(t(14)['after']['federation']['petitions'][PET]['approvals'],['b','d'])
        self.assertEqual(t(14)['after']['federation']['petitions'][PET]['status'],'granted')
        self.assertNotIn(KEY,t(17)['observations']['d']['federation']['charters'])
        self.assertEqual(d(18)['status'],'active')  # Two members remain.
        self.assertEqual(d(20)['status'],'wound_down')
        self.assertEqual(d(20)['pool'],0)
        self.assertEqual(denied['turns'][9]['after']['federation']['charters'][KEY]['status'],'refused')
        c=engine.prepare(r['scenario'])
        self.assertEqual(engine.digest(engine.resume(c,r['turns'][:14])),t(14)['checkpoint_sha256'])
