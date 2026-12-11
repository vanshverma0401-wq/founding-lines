from copy import deepcopy
from unittest import TestCase
import engine
from town_services_fixture import FIRST,SECOND,fixture
import town_services as module


class TownWorks(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.before=fixture(repair=False)
        cls.after=fixture(resume_at=16)

    def row(self,t,replay=None):
        return (replay or self.after)['turns'][t-1]

    def town(self,t,key=FIRST,replay=None):
        return self.row(t,replay)['after']['town_services'][key]

    def events(self,t,key,replay=None):
        return [e for e in self.row(t,replay)['events'] if e['kind']==key]

    def test_two_actual_towns_and_cancelled_reservation_total(self):
        self.assertEqual(self.events(4,'colony_founded')[0]['settlement'],FIRST)
        self.assertEqual(self.events(8,'colony_founded')[0]['settlement'],SECOND)
        self.assertEqual((self.town(10)['cash'],self.town(10,SECOND)['cash']),(4,4))
        self.assertEqual(self.town(11)['project']['reserved'],4)
        self.assertEqual((self.town(12)['spent'],self.town(12)['project']['reserved']),(2,2))
        [cancel]=self.events(13,'town_shelter_cancelled')
        self.assertEqual(cancel['deltas'],{'town_budget':2,'shelter_escrow':-2})
        self.assertEqual(cancel['sunk'],2)
        self.assertIsNone(self.town(13)['project'])
        self.assertEqual(self.town(13,SECOND),self.town(10,SECOND))
        [denied]=self.events(14,'town_works_deferred')
        self.assertIn('its own budget',denied['reason'])
        self.assertEqual(self.town(14),self.town(13))
        self.assertEqual(self.town(14,SECOND)['cash'],4)

    def test_real_capacity_loss_and_repair_in_matched_state(self):
        self.assertEqual(self.row(19)['after'],self.row(19,self.before)['after'])
        for t,delta in [(18,2),(19,-2),(20,2)]:
            before=self.row(t-1)['after'];after=self.row(t)['after']
            self.assertEqual(after['seats']['a']['shelter']-before['seats']['a']['shelter'],delta)
            self.assertEqual(after['society']['a']['cohorts']['a-hearth']['shelter']
                            -before['society']['a']['cohorts']['a-hearth']['shelter'],delta)
            self.assertEqual(after['settlement_development']['colonies'][FIRST]['shelter']
                            -before['settlement_development']['colonies'][FIRST]['shelter'],delta)
        self.assertEqual(self.town(20)['wing']['status'],'online')
        self.assertEqual(self.town(20,replay=self.before)['wing']['status'],'faulted')
        self.assertEqual(self.town(20,SECOND),self.town(20,SECOND,self.before))
        self.assertEqual(self.events(20,'town_shelter_repaired')[0]['deltas'],{'town_budget':-2,'town_spent':2,'shelter':2})
        self.assertEqual(self.town(23,SECOND)['wing']['status'],'online')

    def test_rules_are_owned_present_only_and_model_selectable(self):
        self.assertFalse(self.row(18)['observations']['a']['town_services']['fault_now'])
        self.assertTrue(self.row(19)['observations']['a']['town_services']['fault_now'])
        self.assertNotIn(FIRST,self.row(19)['observations']['a']['targets']['repair_shelter_wing'])
        self.assertIn(FIRST,self.row(20)['observations']['a']['targets']['repair_shelter_wing'])
        observed=self.row(20)['observations']['c']
        self.assertEqual(observed['town_services']['towns'],{})
        self.assertNotIn(FIRST,observed['targets']['repair_shelter_wing'])
        denied=next(e for e in self.events(20,'town_works_deferred') if e['seat']=='c')
        self.assertEqual(denied['private_to'],['c'])
        self.assertNotIn('settlement',denied)
        choices=engine.allowed_orders(self.row(20)['observations']['a'])
        self.assertTrue(all(k in choices for k in module.ORDERS))
        self.assertIn(module.PROMPT,engine.prompt(self.row(20)['observations']['a']))

    def test_reconciles_each_local_ledger_and_restores_identically(self):
        for row in self.after['turns']:
            for place,state in row['after']['town_services'].items():
                events=[e for prior in self.after['turns'][:row['turn']] for e in prior['events']
                        if e.get('settlement')==place and e['kind'].startswith('town_')]
                keys={'town_budget':'cash','town_spent':'spent'}
                for key,field in keys.items():
                    self.assertEqual(sum(e['deltas'].get(key,0) for e in events),state[field])
                self.assertEqual(sum(e['deltas'].get('shelter_escrow',0) for e in events),
                                 (state['project'] or {}).get('reserved',0))
                self.assertEqual(sum(-e['deltas'].get('timber',0) for e in events),state['contributed'])
        self.assertEqual(fixture()['replay_sha256'],self.after['replay_sha256'])
        c=engine.prepare(self.after['scenario'])
        for i in (12,13,16,19,20):
            self.assertEqual(engine.digest(engine.resume(c,self.after['turns'][:i])),self.row(i)['checkpoint_sha256'])
        bad=deepcopy(self.after['scenario']);bad.pop('colonies')
        with self.assertRaisesRegex(ValueError,'requires inhabited colony'):engine.prepare(bad)
        bad=deepcopy(self.after['scenario']);bad['town_services']['fault_turns']=[True]
        with self.assertRaisesRegex(ValueError,'in-range'):engine.prepare(bad)
