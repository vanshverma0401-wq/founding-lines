from copy import deepcopy
import unittest

import economics_fixture as f
import engine as e


class EconomicOpeningsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.replay=f.run()
        cls.turns=cls.replay['turns']

    def at(self,turn,kind=None,seat=None):
        return [v for v in self.turns[turn-1]['events'] if (kind is None or v['kind']==kind)
                and (seat is None or v['seat']==seat)]

    def test_standing_work_uses_one_chosen_worker_and_second_order_stays_real(self):
        t=self.turns[1]
        self.assertEqual(t['decisions']['a']['action']['order'],'reserve_meals')
        self.assertTrue(self.at(2,'reserve_policy','a'))
        sow=self.turns[0]['after']['fields']['field-'+f.FARM]
        self.assertTrue(sow['standing']);self.assertEqual(sow['progress'],0)
        p=self.at(2,'production','a')[0]
        self.assertEqual((p['farm'],p['direct_farm_workers'],p['food']),(6,5,15))
        self.assertEqual(t['after']['fields']['field-'+f.FARM]['progress'],1)
        w=[(v['seat'],v['food'],v['water']) for v in self.at(3,'field_harvested')]
        self.assertEqual(w,[('a',9,'stream'),('c',3,'dry')])
        self.assertFalse(self.turns[2]['after']['fields']['field-'+f.FARM]['standing'])
        self.assertFalse(any(v.get('standing') for t in self.turns[3:] for v in t['events']
                             if v.get('field')=='field-'+f.FARM))
        old=t['observations']['a']['economy']['fields']['field-'+f.FARM]
        self.assertEqual(old['earliest_standing_harvest_turn'],3)
        self.assertEqual(old['standing_farm_workers'],1)

    def test_no_farm_worker_stalls_and_cancel_releases_plot_to_manual_work(self):
        b='field-'+f.SUSPENDED
        self.assertEqual(self.turns[1]['after']['fields'][b]['progress'],0)
        self.assertEqual(self.turns[2]['after']['fields'][b]['progress'],0)
        self.assertTrue(self.at(3,'field_commitment_stopped','b'))
        self.assertFalse(self.turns[2]['after']['fields'][b]['standing'])
        self.assertIn(b,self.turns[3]['observations']['b']['targets']['tend'])
        self.assertEqual(self.at(6,'field_harvested','b')[0]['food'],8)

    def test_counter_is_addressed_and_route_knowledge_does_not_clear_fog(self):
        quoted=self.turns[2]['observations']['a']
        charter=quoted['economy']['public_charters']['c']
        self.assertIn('offer-002-c@4:2',quoted['targets']['counter_barter'])
        self.assertNotIn('offer-002-c@4:2',self.turns[2]['observations']['d']['targets']['counter_barter'])
        self.assertNotIn('t-06-07',quoted['tiles'])
        self.assertIn('t-06-07',charter['terrain'])
        self.assertEqual(charter['eta_turns'],14)
        self.assertEqual(quoted['economy']['offers']['offer-002-c']['counterparty_stock'],'not disclosed')
        self.assertEqual(self.at(3,'offer_posted')[0]['counter_of'],'offer-002-c')
        self.assertEqual(self.at(4,'cargo_dispatched')[0]['path_basis'],'public_land_chart')

    def test_interruption_and_success_book_named_goods_once(self):
        receipt=self.at(5,'cargo_failed')[0]
        self.assertEqual((receipt['food_returned'],receipt['timber_returned']),(4,2))
        done=self.at(21,'cargo_delivered')[0]
        self.assertEqual((done['food_delivered'],done['timber_delivered']),(6,3))
        cargo=self.turns[-1]['after']['civic']['cargo']
        self.assertEqual((cargo['offer-003-a']['status'],cargo['offer-006-a']['status']),('failed','delivered'))
        self.assertEqual(sum(v['kind']=='cargo_delivered' for row in self.turns for v in row['events']),1)

    def test_symmetric_chart_and_held_out_seed_receipts(self):
        other=f.run(seed=117994,interrupted=False)
        self.assertTrue(e.verify(other))
        self.assertEqual(e.resume(e.prepare(other['scenario']),other['turns'][:15]),other['turns'][14]['after'])
        first=other['turns'][0]['observations']
        self.assertEqual(first['a']['economy']['public_charters']['c']['edge_turns'],
                         first['b']['economy']['public_charters']['d']['edge_turns'])
        self.assertEqual(sum(v['kind']=='cargo_delivered' for t in other['turns'] for v in t['events']),2)
        self.assertFalse(any(v['kind']=='cargo_failed' for t in other['turns'] for v in t['events']))

    def test_regional_disruption_changes_contract_not_unaffected_region(self):
        control=f.run(interrupted=False)
        self.assertEqual(self.turns[3]['after'],control['turns'][3]['after'])
        treated=self.turns[-1]['after'];unbroken=control['turns'][-1]['after']
        for s in ('b','d'):
            self.assertEqual(treated['seats'][s],unbroken['seats'][s])
        self.assertEqual(treated['civic']['cargo']['offer-003-a']['status'],'failed')
        self.assertEqual(unbroken['civic']['cargo']['offer-003-a']['status'],'delivered')
        self.assertEqual(treated['civic']['cargo']['offer-006-a']['status'],'delivered')

    def test_reject_malformed_public_chart(self):
        c=f.make_scenario()
        c['economic_play']['public_land_charts'][0]['path'][1]='t-12-05'
        with self.assertRaisesRegex(ValueError,'adjacent land route'):e.prepare(c)
        c=f.make_scenario(); c['civic']=False; c.pop('route_disruptions');c.pop('contract_terms')
        with self.assertRaisesRegex(ValueError,'require civic cargo'):e.prepare(c)
