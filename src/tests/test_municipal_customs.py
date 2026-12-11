from copy import deepcopy
from unittest import TestCase
import engine
import municipal_customs as module
import town_services
from municipal_customs_fixture import FIRST,fixture


class CustomsToWorks(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.linked=fixture(resume_at=28)
        cls.general=fixture(earmark=False)

    def row(self,n,r=None):
        return (r or self.linked)['turns'][n-1]

    def events(self,n,kind,r=None):
        return [e for e in self.row(n,r)['events'] if e['kind']==kind]

    def test_dispatch_cancel_and_delayed_travel_do_not_credit_works(self):
        self.assertTrue(self.events(13,'cargo_dispatched'))
        self.assertTrue(self.events(14,'cargo_failed'))
        self.assertTrue(self.events(19,'cargo_progress'))
        self.assertTrue(self.events(29,'cargo_progress'))
        for i in range(1,31):
            a=self.row(i)['after']
            self.assertEqual(a['municipal_customs']['allocations'],{})
            self.assertEqual(a['revenue']['local']['a']['treasury']['timber'],0)
            self.assertNotIn(FIRST,a['town_services'])
        self.assertTrue(self.events(28,'town_works_deferred'))

    def test_once_only_collection_town_construction_and_matched_omission(self):
        [allocation]=self.events(31,'timber_customs_earmarked')
        [tax]=self.events(31,'customs_assessed')
        self.assertEqual(allocation['assessment'],tax['assessment'])
        self.assertEqual(tax['deltas'],{'timber':-4,'public_timber':4})
        self.assertEqual(allocation['deltas'],{'public_timber':-4,'town_budget':4})
        self.assertEqual(allocation['private_to'],['a'])
        self.assertEqual(self.row(31,self.general)['after']['revenue']['local']['a']['treasury']['timber'],4)
        self.assertEqual(self.row(31)['after']['revenue']['local']['a']['treasury']['timber'],0)
        self.assertEqual(self.row(31,self.general)['after']['seats']['a']['timber'],self.row(31)['after']['seats']['a']['timber'])
        self.assertEqual(self.row(32)['after']['town_services'][FIRST]['project']['reserved'],4)
        [opened]=self.events(34,'town_shelter_opened')
        self.assertEqual(opened['deltas'],{'shelter':2})
        self.assertFalse(self.events(34,'town_shelter_opened',self.general))
        self.assertEqual(self.row(34)['after']['seats']['a']['shelter']-
                         self.row(34,self.general)['after']['seats']['a']['shelter'],2)

    def test_denied_outsider_and_future_dated_and_replayed(self):
        own=self.row(11)['after']['municipal_customs']['policy']['a']
        self.assertIsNone(own['town'])
        self.assertEqual(own['pending'],{'town':FIRST,'turn':12})
        [refused]=self.events(11,'customs_earmark_deferred')
        self.assertEqual(refused['private_to'],['c'])
        self.assertNotIn('town',refused)
        outsider=self.row(32)['observations']['c']
        self.assertNotIn(FIRST,outsider['targets']['set_town_customs'])
        self.assertEqual(outsider['municipal_customs']['allocations'],{})
        self.assertEqual(self.linked['replay_sha256'],fixture()['replay_sha256'])
        c=engine.prepare(self.linked['scenario'])
        for n in (14,28,31,34):
            self.assertEqual(engine.digest(engine.resume(c,self.linked['turns'][:n])),self.row(n)['checkpoint_sha256'])

    def test_capacity_and_duplicate_and_stale_authority_never_credit_again(self):
        # Settled-tax before the allocation step from the matched real game.
        matched=deepcopy(self.row(31,self.general)['after'])
        matched['municipal_customs']['policy']['a']['town']=FIRST
        matched['town_services'][FIRST]={**town_services._empty('a'),'cash':10,'contributed':10}
        before=deepcopy(matched)
        w=deepcopy(matched)
        rows=[]
        def ev(kind,seat,txt,**row):rows.append(row)
        module.advance(before,w,{}, {},30,ev)
        module.advance(before,w,{}, {},30,ev)
        self.assertEqual(w['town_services'][FIRST]['cash'],12)
        self.assertEqual(w['revenue']['local']['a']['treasury']['timber'],2)
        self.assertEqual(len(rows),1)

        lost=deepcopy(matched)
        lost['ownership'][lost['revenue']['local']['a']['authority']]='c'
        module.advance(before,lost,{}, {},30,ev)
        self.assertEqual(lost['town_services'][FIRST]['cash'],10)
        self.assertEqual(lost['revenue']['local']['a']['treasury']['timber'],4)
        self.assertEqual(lost['municipal_customs']['allocations'],{})

    def test_missing_prerequisites_fail_closed(self):
        for name in ('town_services','revenue','civic'):
            data=deepcopy(self.linked['scenario']);del data[name]
            if name=='civic':data.pop('route_disruptions',None)
            with self.assertRaisesRegex(ValueError,'municipal_customs'):engine.prepare(data)
