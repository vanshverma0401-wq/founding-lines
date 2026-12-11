"""Contract tests for neutral eligibility, unchanged input, and no fabricated choice."""
import json
from pathlib import Path
import unittest
from unittest.mock import patch

import feature_choice_pilot as pilot


class FeatureChoicePilot(unittest.TestCase):
    def test_case_choice_is_fixed_and_skips_single_opportunity(self):
        def t(turn, options):
            return {'turn':turn,'observations':{'d':{'targets':options}}}
        dual={'harvest':['x'],'accept':['y']}
        r={'turns':[t(1,{'harvest':['x']}),t(4,dual),t(5,dual),t(9,dual)]}
        self.assertEqual(pilot.choose_cases(r),[('d',4),('d',9)])
        with self.assertRaises(ValueError):
            pilot.choose_cases({'turns':r['turns'][:2]})

    def test_registration_counters_and_counterbalanced_order(self):
        r={'some':'data'}
        r['replay_sha256']=pilot.engine.digest(r)
        with patch.object(pilot,'choose_cases',return_value=[('d',4),('d',9)]), \
             patch.object(pilot,'observed_case',side_effect=lambda r,s,t:{'seat':s,'turn':t}):
            p=pilot.register(r,'filehash',{'source':'pin'})
        self.assertEqual(p['max_generation_calls'],4)
        self.assertEqual([(x['model'],x['case']) for x in p['sessions']],
                         [('llama3.2',0),('llama3.2',1),('qwen2.5',1),('qwen2.5',0)])
        self.assertEqual(p['sessions'][0]['seed'],p['sessions'][-1]['seed'])
        with self.assertRaises(ValueError):
            pilot.register(dict(r,some='tampered'),'filehash',{})

    def test_invalid_output_cannot_resolve_a_fallback(self):
        with patch.object(pilot,'probe_state',return_value=(None,None,None,None)), \
             patch.object(pilot.engine,'resolve') as resolve:
            with self.assertRaises(json.JSONDecodeError):
                pilot.resolve_choice({},'d',1,'invalid response')
            resolve.assert_not_called()


if __name__=='__main__':
    unittest.main()
