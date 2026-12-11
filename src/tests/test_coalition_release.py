from unittest import TestCase

from coalition_release_fixture import fixture
import engine
import politics

PROJECT='accord-007-abc'
CLAIM='t-06-06'
MIGRATION='move-a-c-020'


class CoalitionReleaseEvidence(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.main=fixture()
        cls.partial=fixture('unratified')
        cls.withdrawn=fixture('withdrawn')

    def t(self,n,out=None):
        return (out or self.main)['turns'][n-1]

    def ev(self,n,kind,out=None):
        return [e for e in self.t(n,out)['events'] if e['kind']==kind]

    def project(self,n,out=None):
        return self.t(n,out)['after']['accords']['projects'][PROJECT]

    def test_all_seats_must_ratify_then_actual_dues_and_aid_settle(self):
        self.assertEqual(self.project(7)['ratified'],['a'])
        self.assertEqual(self.project(8)['ratified'],list('abc'))
        self.assertEqual(self.project(9)['built_turn'],9)
        self.assertEqual(self.project(9)['paid'],6)
        self.assertEqual(self.project(9)['pool'],0)
        self.assertEqual(self.project(10,self.partial)['status'],'expired')
        self.assertEqual(self.project(9,self.partial)['paid'],0)
        self.assertEqual(self.ev(10,'accord_expired',self.partial)[0]['private_to'],list('abc'))
        def food(out):return next(e['food'] for e in self.ev(10,'production',out) if e['seat']=='b')
        self.assertEqual(food(self.main)-food(self.partial),1)
        self.assertEqual(self.project(12)['pool'],2)
        release=self.ev(13,'accord_relief_granted')
        self.assertEqual(len(release),1)
        self.assertEqual((release[0]['seat'],release[0]['deltas'],release[0]['pool_delta']),('a',{'food':2},-2))
        self.assertEqual(self.project(13)['pool'],0)

    def test_membership_stays_private_and_actual_unpaid_attempt_never_funds_pool(self):
        for n in (8,13,19,30):
            outside=self.t(n)['observations']['d']
            self.assertEqual(outside['accords']['projects'],{})
            self.assertEqual(outside['accords']['petitions'],{})
            self.assertNotIn('petition-012-a',outside['targets']['review_petition'])
        self.assertTrue(any(x['seat']=='d' for x in self.ev(13,'order_deferred')))
        self.assertIn(PROJECT,self.t(19)['observations']['b']['targets']['pooled_contribution'])
        self.assertTrue(any(x['seat']=='b' and 'insufficient' in x['reason'] for x in self.ev(19,'order_deferred')))
        self.assertEqual(self.project(18)['paid'],self.project(19)['paid'])
        self.assertEqual(self.project(30)['members'],list('abc'))
        self.assertEqual(self.project(30)['pool'],4)
        self.assertEqual(self.project(30)['paid'],12)

    def test_transfer_separates_control_from_administration_and_peace_changes_legal_menu(self):
        before=self.t(12)['after']['recovery']['sites'][CLAIM]
        self.assertEqual((before['owner'],before['administration'],before['delegates_location']),('a','a',CLAIM))
        after=self.t(13)['after']['recovery']['sites'][CLAIM]
        self.assertEqual((after['owner'],after['administration'],after['status']),('c',None,'suspended'))
        retreat=self.ev(13,'civilian_delegation_relocated')
        self.assertEqual(len(retreat),1)
        self.assertEqual((retreat[0]['people'],retreat[0]['target_tile']), (2,'t-06-04'))
        self.assertEqual(retreat[0]['deltas'],{})
        self.assertEqual(self.t(14)['after']['recovery']['sites'][CLAIM]['status'],'restoring')
        self.assertEqual(self.t(16)['after']['recovery']['sites'][CLAIM]['administration'],'c')
        self.assertEqual(self.t(16)['after']['recovery']['pacts']['pact-ac']['confirmed'],['a','c'])
        self.assertTrue(politics.blocking(self.t(15)['after'],16))
        self.assertEqual(politics.blocking(self.t(19)['after'],19),set())
        for n in (19,25,30):
            p=self.t(n)['after']; self.assertEqual(p['recovery']['sites'][CLAIM]['status'],'reopened')
            self.assertEqual(p['ownership'][CLAIM],'c')
            self.assertTrue(any(q['parties']==['a','c'] for q in p['treaties']))
            self.assertNotIn('c',self.t(n)['observations']['a']['targets']['declare_rivalry'])
        self.assertNotIn('group-c-001@t-06-07', self.t(19)['observations']['c']['targets']['contest'])

    def test_household_move_requires_bilateral_permission_after_real_housing_gains(self):
        self.assertEqual(self.t(21)['observations']['c']['targets']['accept_migration'],[])
        self.assertEqual(self.ev(21,'council_program_delivered')[0]['deltas']['shelter'],2)
        consent=self.t(22)['observations']['c']['targets']['accept_migration']
        self.assertIn(MIGRATION+'@c-hearth',consent)
        self.assertNotIn(MIGRATION,self.t(22)['observations']['b']['migration']['requests'])
        self.assertEqual(self.t(22)['after']['migration']['requests'][MIGRATION]['status'],'scheduled')
        arrived=self.ev(23,'migration_arrived')[0]
        left=self.ev(23,'migration_departed')[0]
        self.assertEqual(arrived['resident'],left['resident'])
        self.assertEqual(arrived['deltas']['population']+left['deltas']['population'],0)
        self.assertEqual(arrived['private_to'],['a','c'])
        person=arrived['resident']; world=self.t(30)['after']
        self.assertIn(person,world['generations']['c']['residents'])
        self.assertNotIn(person,world['generations']['a']['residents'])
        q=self.t(23,self.withdrawn)['after']['migration']['requests'][MIGRATION]
        self.assertEqual((q['status'],q['timber_escrow']),('cancelled',0))
        self.assertFalse(self.ev(23,'migration_arrived',self.withdrawn))

    def test_prefix_roundtrip_and_cross_mechanic_outcomes_recompute(self):
        c=engine.prepare(self.main['scenario'])
        for n in (8,13,16,22,30):
            state=engine.resume(c,self.main['turns'][:n])
            self.assertEqual(engine.digest(state),self.t(n)['checkpoint_sha256'])
