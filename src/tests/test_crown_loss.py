from copy import deepcopy
from unittest import TestCase
import engine
import politics
from crown_loss_fixture import fixture

KEY='group-c-003@crown-a'


class CrownGameEvidence(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.r=fixture()

    def t(self,n):
        return self.r['turns'][n-1]

    def test_control_can_move_without_negotiated_surrender_or_people_transfer(self):
        t=self.t(14)
        self.assertIn(KEY,t['observations']['c']['targets']['challenge_crown'])
        self.assertNotIn('a',t['observations']['d']['crowns']['sites'])
        self.assertTrue(all(t['decisions'][s]['action']['order']!='propose_surrender' for s in engine.SEATS))
        ev=next(x for x in t['events'] if x['kind']=='crown_control_transferred')
        self.assertEqual(ev['deltas'],{'timber':-2})
        self.assertEqual(ev['private_to'],['a','c'])
        self.assertEqual(t['after']['crowns']['sites']['a']['controller'],'c')
        self.assertEqual(t['after']['crowns']['sites']['a']['legal_charter'],'a')
        self.assertEqual(t['after']['ownership']['t-06-04'],'a')
        self.assertEqual(t['before']['generations']['a']['residents'],t['after']['generations']['a']['residents'])
        self.assertEqual(t['before']['seats']['a']['population'],t['after']['seats']['a']['population'])
        self.assertEqual(t['after']['politics']['charters']['a']['reason'],'board-control')
        self.assertEqual(self.t(15)['decisions']['a'],politics.inactive_decision(self.t(15)['observations']['a']))
        self.assertIn('granary',self.t(18)['after']['seats']['b']['projects'])

    def test_recorded_upkeep_and_no_actor_or_asset_change_during_recovery(self):
        states={n:self.t(n)['after']['crowns']['sites']['a'] for n in (14,15,17,19,23,24,26,28)}
        self.assertEqual(states[14]['status'],'suspended')
        self.assertEqual((states[15]['status'],states[15]['administration']),('restoring',None))
        self.assertEqual((states[17]['status'],states[17]['administration']),('serving','c'))
        self.assertEqual(states[19]['support_due'],21)
        self.assertEqual((states[23]['status'],states[23]['administration']),('suspended',None))
        self.assertEqual((states[26]['status'],states[26]['administration']),('serving','c'))
        support=[x for x in self.t(19)['events'] if x['kind']=='crown_service_supported']
        self.assertEqual([x['deltas'] for x in support],[{'food':-2}])
        self.assertFalse(politics.is_active(self.t(28)['after'],'a'))

    def test_new_same_turn_peace_blocks_snapshot_eligible_claim(self):
        result=fixture(protected=True)['turns'][13]
        self.assertIn(KEY,result['observations']['c']['targets']['challenge_crown'])
        self.assertTrue(any(e['kind']=='crown_deferred' and 'restraint' in e['reason'] for e in result['events']))
        self.assertEqual(result['after']['crowns']['sites']['a']['status'],'ordinary')
        self.assertTrue(politics.is_active(result['after'],'a'))

    def test_board_guard_can_refuse_claim_without_payment(self):
        result=fixture(defended=True)['turns'][13]
        self.assertIn(KEY,result['observations']['c']['targets']['challenge_crown'])
        x=next(e for e in result['events'] if e['kind']=='crown_claim_refused')
        self.assertLessEqual(x['board_score'],x['threshold'])
        self.assertEqual(x['deltas'],{})
        self.assertTrue(politics.is_active(result['after'],'a'))

    def test_option_is_explicit_and_restart_commits_board_outcome_exactly(self):
        c=engine.prepare(self.r['scenario'])
        for n in (13,14,19,28):
            resume=engine.resume(c,self.r['turns'][:n])
            self.assertEqual(engine.digest(resume),self.t(n)['checkpoint_sha256'])
        raw=deepcopy(self.r['scenario']);raw['politics']=False
        with self.assertRaisesRegex(ValueError,'crown loss requires'):
            engine.prepare(raw)
