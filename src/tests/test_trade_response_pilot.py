import json
import unittest
from trade_response_pilot import registration, resolve
from trade_value_fixture import candidates, OFFER
from barter_collateral_fixture import choose


class TradeResponsePilot(unittest.TestCase):
    def test_registered_pairs_keep_all_actions_including_refusal(self):
        p=registration({'weight':'test'})
        self.assertEqual(p['generation_cap'],4)
        self.assertEqual(len({s['seed'] for s in p['sessions']}),1)
        for row in p['cases']:
            self.assertIn(OFFER,row['other_targets']['accept'])
            self.assertIn(OFFER,row['other_targets']['decline_barter'])
            self.assertEqual(row['seat'],'c')

    def test_actual_output_replay_can_accept_or_freely_decline(self):
        cases=candidates()
        for case in cases:
            for order in ('accept','decline_barter'):
                _,posted,_=case
                response=choose(posted['after'],'c',order,OFFER)['action']
                a,r,e=resolve(json.dumps(response),case)
                self.assertEqual(a['order'],order)
                self.assertTrue(r['replay_sha256'])
                self.assertEqual(sum(evt['kind']=='cargo_delivered' for evt in e),int(order=='accept'))
