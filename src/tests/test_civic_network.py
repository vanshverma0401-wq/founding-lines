from copy import deepcopy
import unittest

import civic_network_fixture as f
import engine as e


def ev(t,k):
    return [q for q in t['events'] if q['kind']==k and q['seat']=='a']


class CivicNetworkIntegration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.replays={key:f.run(key) for key in f.OPTIONS}
        cls.a=cls.replays['reading']['turns'];cls.b=cls.replays['provisions']['turns']

    def test_same_prefix_changes_real_options_at_networked_threshold(self):
        self.assertEqual(self.a[:21],self.b[:21])
        self.assertEqual(self.a[20]['observations']['a']['targets']['charter_network_site'],[])
        targets=self.a[21]['observations']['a']['targets']['charter_network_site']
        self.assertEqual(targets,[f.OUTPOST+'@provisions_club',f.OUTPOST+'@reading_room'])
        self.assertEqual(self.a[21]['observations']['b']['targets']['charter_network_site'],[])
        self.assertEqual(self.a[22]['after']['civic_network']['charters'][f.OUTPOST]['kind'],'reading_room')
        self.assertEqual(self.b[22]['after']['civic_network']['charters'][f.OUTPOST]['kind'],'provisions_club')
        self.assertEqual(self.a[23]['observations']['a']['targets']['charter_network_site'],[])
        self.assertEqual(ev(self.a[22],'network_service_chartered')[0]['deltas'],{'timber':-3})

    def test_lesson_reaches_existing_town_once_and_remains_private(self):
        r=self.a[23]; o=r['observations']['a']
        key=f.OUTPOST+'@practice-a-hearth'
        self.assertEqual(o['targets']['teach_local_archive'],[key])
        receipt=r['after']['civic_network']['lessons'][key]
        self.assertEqual((receipt['education_points'],receipt['attendees']),(2,2))
        self.assertEqual(receipt['site'],f.OUTPOST)
        self.assertEqual(receipt['source']['origin_cohort'],'a-hearth')
        self.assertEqual(ev(r,'network_archive_taught')[0]['private_to'],['a'])
        self.assertEqual(r['after']['culture']['local']['a']['education_points'],2)
        self.assertEqual(self.a[-1]['after']['culture']['local']['a']['education_points'],2)
        self.assertTrue(ev(self.a[24],'network_service_deferred'))
        self.assertEqual(self.a[24]['observations']['b']['civic_network']['lessons'],{})

    def test_relief_is_finite_and_upkeep_changes_observed_authorization(self):
        r=self.b[23]
        self.assertEqual(r['observations']['a']['targets']['deposit_local_relief'],[f.OUTPOST])
        self.assertEqual(r['observations']['a']['targets']['teach_local_archive'],[])
        receipt=ev(r,'public_contribution')[0]
        self.assertEqual(receipt['deltas'],{'food':-3,'public_food':3})
        self.assertEqual(ev(r,'household_reserve_release')[0]['deltas'],{'public_food':-3})
        self.assertEqual(r['after']['civic']['reserves']['a']['food'],0)
        self.assertEqual(r['after']['civic_network']['transfers'][0]['site'],f.OUTPOST)
        r=self.b[28]
        self.assertEqual(r['observations']['a']['targets']['deposit_local_relief'],[])
        self.assertTrue(ev(r,'network_service_lapsed'))
        self.assertTrue(ev(r,'network_service_deferred'))
        self.assertFalse(ev(r,'public_contribution'))
        self.assertTrue(ev(self.b[29],'network_service_maintained')[0]['resumed'])
        self.assertTrue(ev(self.b[30],'public_contribution'))

    def test_depopulated_site_loses_permission_without_erasing_prior_lesson(self):
        r=self.a[24]
        cfg=e.prepare(self.replays['reading']['scenario'])
        prior=deepcopy(r['before']);prior['settlement_development']['colonies'][f.OUTPOST]['population']=0
        o=e.observe(cfg,prior,'a',prior['turn'])
        self.assertEqual(o['targets']['teach_local_archive'],[])
        self.assertEqual(o['targets']['maintain_network_site'],[])
        self.assertIn(f.OUTPOST+'@practice-a-hearth',o['civic_network']['lessons'])

    def test_replay_integrity_and_optional_flag_invalid_prerequisites(self):
        for r in self.replays.values():
            self.assertTrue(e.verify(r));c=e.prepare(r['scenario'])
            self.assertEqual(e.resume(c,r['turns'][:23]),r['turns'][22]['after'])
            cfg={**r['scenario'],'culture':False,'heritage':False}
            with self.assertRaisesRegex(ValueError,'civic_network'):e.prepare(cfg)
