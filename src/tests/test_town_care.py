from copy import deepcopy
from unittest import TestCase
import engine
import town_care
from town_care_fixture import fixture,SITE,OTHER


class TownCareTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.r={x:fixture(x,17) for x in ('care','hold','empty','paused')}

    def row(self,t,k='care'):
        return self.r[k]['turns'][t-1]

    def local(self,t,k='care'):
        return self.row(t,k)['after']['town_care']['meal_windows']['a']['sites']

    def event(self,t,kind,k='care'):
        return [e for e in self.row(t,k)['events'] if e['seat']=='a' and e['kind']==kind]

    def test_paid_local_care_measures_exact_additional_cohort_access(self):
        for t in (18,19):
            paid,held=self.local(t),self.local(t,'hold')
            self.assertEqual(paid['home-a'],held['home-a'])
            self.assertEqual(paid[OTHER],held[OTHER])
            self.assertEqual(paid[SITE]['a-hearth']['ordinary'],1)
            self.assertEqual(paid[SITE]['a-hearth']['care_portions'],2)
            self.assertEqual((paid[SITE]['a-hearth']['missing'],held[SITE]['a-hearth']['missing']),(0,2))
            a=self.row(t)['after']['settlement_development']['colonies'][SITE]
            b=self.row(t,'hold')['after']['settlement_development']['colonies'][SITE]
            self.assertEqual((a['meals_served'],b['meals_served']),(3,1))
            self.assertEqual((a['stability'],b['stability']),(t-4,0))
            [meal]=self.event(t,'meals')
            [control]=self.event(t,'meals','hold')
            self.assertEqual((meal['food'],meal['public_food']),(control['food'],control['public_food']))
            self.assertEqual(meal['unfed'],control['unfed']-2)
            [e]=self.event(t,'town_care_portions')
            self.assertEqual((e['settlement'],e['cohort'],e['private_to']),(SITE,'a-hearth',['a']))

    def test_paid_lifecycle_no_current_need_empty_or_paused_pay_nothing(self):
        [policy]=self.event(16,'town_care_policy')
        self.assertEqual(policy['deltas'],{'timber':-1})
        self.assertFalse(self.event(17,'town_care_portions'))
        self.assertFalse(self.event(20,'town_care_portions'))
        for k in ('hold','empty','paused'):
            self.assertFalse(self.event(18,'town_care_portions',k))
        bins=self.row(19)['after']['town_pantry']['pantries'][SITE]
        self.assertEqual((bins['received'],bins['stock'],bins['care_consumed'],bins['dispatched']),(4,0,4,0))
        self.assertEqual(self.row(19,'paused')['after']['town_pantry']['pantries'][SITE]['stock'],4)

    def test_preserved_scope_and_duplicate_allocation_refusal(self):
        r=self.row(16);o=r['observations']['d']
        self.assertEqual(o['town_care']['services'],{})
        self.assertNotIn(SITE,o['targets']['open_town_care'])
        self.assertNotIn(SITE,o['town_care']['last_local_meals']['sites'])
        [denied]=[e for e in r['events'] if e['kind']=='town_care_deferred']
        self.assertEqual(denied['private_to'],['d']);self.assertNotIn('settlement',denied)
        w=deepcopy(self.row(18)['after'])
        with self.assertRaisesRegex(ValueError,'already apportioned'):
            town_care.allocate(w,'a',18,{}, {},lambda *a,**k:None)

    def test_exact_resume_and_flag_validation(self):
        r=self.r['care'];c=engine.prepare(r['scenario'])
        for i in (11,16,18,19,20):
            self.assertEqual(engine.digest(engine.resume(c,r['turns'][:i])),self.row(i)['checkpoint_sha256'])
            self.assertEqual(fixture('care',i)['replay_sha256'],r['replay_sha256'])
        d=deepcopy(r['scenario']);d.pop('town_pantry')
        with self.assertRaisesRegex(ValueError,'requires town_pantry'):engine.prepare(d)
