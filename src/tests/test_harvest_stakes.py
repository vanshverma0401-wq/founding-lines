import json
import unittest

import engine
from harvest_stakes_fixture import SEEDS, paired, changed, ROLE, decision
from orders import OrderTargetError


class HarvestStakes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pairs={tag:paired(seed) for tag,seed in SEEDS.items()}

    def test_observation_only_changes_private_opening_food(self):
        for tag,(runs,summary) in self.pairs.items():
            with self.subTest(tag=tag):
                a,b=[runs[arm]['wait']['turns'][-1] for arm in ('lean','buffered')]
                self.assertEqual(summary['changed_observation_paths'],[['own','food']])
                self.assertEqual(changed(a['before'],b['before']),[['seats',ROLE,'food']])
                self.assertEqual(a['before']['seats'][ROLE]['unfed_total'],0)
                self.assertEqual(a['observations'][ROLE]['targets'],b['observations'][ROLE]['targets'])
                for other in 'bcd':
                    self.assertEqual(a['observations'][other],b['observations'][other])
        primary=self.pairs['primary'][0]['lean']['wait']
        holdout=self.pairs['held_out'][0]['lean']['wait']
        self.assertNotEqual(primary['scenario_sha256'],holdout['scenario_sha256'])
        self.assertNotEqual(engine.digest(primary['tiles']),engine.digest(holdout['tiles']))

    def test_equal_labor_competing_choices_and_exact_outcomes(self):
        for tag,(runs,summary) in self.pairs.items():
            with self.subTest(tag=tag):
                for arm,choices in runs.items():
                    data=summary['state_branches'][arm]
                    self.assertEqual([data[k]['unserved_meals'] for k in ('harvest','scout','wait')],
                                     [0,2,2] if arm=='lean' else [0,0,0])
                    self.assertEqual(data['harvest']['harvest_food'],8)
                    self.assertGreater(data['harvest']['stored_food_after'],data['scout']['stored_food_after'])
                    self.assertEqual(data['harvest']['scouted_tiles'],0)
                    self.assertGreater(data['scout']['scouted_tiles'],0)
                    for replay in choices.values():
                        roundtrip=json.loads(json.dumps(replay,sort_keys=True))
                        engine.verify(roundtrip)
                        action=replay['turns'][-1]['decisions'][ROLE]['action']
                        self.assertEqual([action[k] for k in ('farm','wood','effort')],[5,6,1])

    def test_invalid_early_harvest_is_rejected_by_native_target_validator(self):
        replay=self.pairs['primary'][0]['lean']['harvest']; mature=replay['turns'][3]
        field=mature['observations'][ROLE]['targets']['harvest'][0]
        early=replay['turns'][2]['observations'][ROLE]
        with self.assertRaises(OrderTargetError):
            decision(early,5,6,'harvest',field)
