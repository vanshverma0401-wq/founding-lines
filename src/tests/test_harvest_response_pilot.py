import json
import unittest

from harvest_response_pilot import inputs,register,resolve


class HarvestResponsePilot(unittest.TestCase):
    def test_preregister_only_primary_matched_and_leave_holdout(self):
        r=register({})
        self.assertNotEqual(r['seed'],r['held_out_unrun'])
        x,y=r['scored_conditions']
        self.assertNotEqual(x['observation_sha256'],y['observation_sha256'])
        self.assertEqual(x['grammar_sha256'],y['grammar_sha256'])
        self.assertEqual(x['legal_menu_sha256'],y['legal_menu_sha256'])

    def test_actual_output_can_resolve_harvest_without_removing_other_options(self):
        low=inputs()[0];o=low[2]
        for order,target in (('harvest',o['targets']['harvest'][0]),('none','')):
            a,r,events=resolve(json.dumps(dict(order=order,target=target,farm=5,wood=6,effort=1,priority='',statement='')),low)
            self.assertEqual(a['order'],order)
            self.assertEqual(events[0]['unserved_meals'],0 if order=='harvest' else 2)
            self.assertTrue(r['replay_sha256'])
