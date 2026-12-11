from copy import deepcopy
import unittest

import engine as e
import specialization_fixture as fixture


class SpecializationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.play=fixture.run()
        cls.rows=cls.play['turns']

    def find(self,i,k,s=None):
        return [event for event in self.rows[i-1]['events'] if event['kind']==k and
                (s is None or event['seat']==s)]

    def test_equal_start_unlocks_diverge_because_of_committed_prerequisites(self):
        first=self.rows[0]['observations']
        for key in ('a','b'):
            self.assertEqual(first[key]['targets']['begin_development'],[])
            check=next(iter(first[key]['development']['prerequisites'].values()))
            self.assertFalse(check['storeyard']['local_harvest'])
            self.assertFalse(check['toolworks']['fuel_in_stock'])
        self.assertEqual(self.rows[2]['observations']['b']['targets']['begin_development'],
                         ['home-b@toolworks'])
        self.assertEqual(self.rows[4]['observations']['a']['targets']['begin_development'],
                         ['home-a@storeyard'])
        self.assertEqual(self.rows[4]['observations']['c']['targets']['begin_development'],[])
        self.assertEqual(self.rows[4]['observations']['c']['development']['projects'],{})

    def test_cancel_refunds_only_recorded_half_timber_and_fuel_stays_paid(self):
        q=self.find(3,'development_queued','b')[0]
        self.assertEqual(q['deltas'],{'timber':-4,'fuel':-1})
        self.assertEqual(self.find(4,'development_cancelled','b')[0]['deltas'],{'timber':2})
        self.assertFalse(self.rows[3]['after']['development']['projects'])
        self.assertEqual(self.rows[3]['after']['market']['workshops']['b']['fuel'],0)
        self.assertEqual(len(self.find(6,'development_queued','b')),1)

    def test_specialized_timber_fuel_conversion_is_a_real_workshop_receipt(self):
        normal=self.find(2,'goods_crafted','b')[0]
        improved=self.find(10,'goods_crafted','b')[0]
        lapsed=self.find(14,'goods_crafted','b')[0]
        self.assertEqual(normal['inputs'],{'timber':1,'fuel':1})
        self.assertEqual(improved['inputs'],{'timber':1,'fuel':2})
        self.assertEqual(improved['outputs'],{'tools':2})
        self.assertEqual(improved['specialized_at'],'home-b')
        self.assertEqual(lapsed['outputs'],normal['outputs'])
        self.assertNotIn('specialized_at',lapsed)

    def test_deadline_affects_current_store_capacity_and_paid_recovery(self):
        capacity=lambda turn:self.rows[turn-1]['after']['seats']['a']['capacity']
        self.assertEqual([capacity(i) for i in (6,7,12,13,14)],[62,70,70,62,70])
        self.assertEqual(self.find(13,'development_interrupted','a')[0]['deltas'],{'capacity':-8})
        self.assertEqual(self.find(14,'development_serviced','a')[0]['deltas'],{'timber':-1,'capacity':8})
        home=next(t for t in self.rows[13]['after']['settlements'] if t['id']=='home-a')
        self.assertEqual(home['specialization_status'],'active')
        self.assertEqual(home['specialization'],'storeyard')

    def test_config_validation_and_replay_resume(self):
        x=deepcopy(self.play['scenario']);x['economic_play']['development_roles']='yes'
        with self.assertRaisesRegex(ValueError,'development_roles must be boolean'):e.prepare(x)
        c=e.prepare(self.play['scenario'])
        self.assertEqual(e.resume(c,self.rows[:8]),self.rows[7]['after'])
        self.assertTrue(e.verify(self.play))
