import json
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

import audit_choice_notes
import engine

ROOT=Path(__file__).resolve().parents[1]


class AuditChoiceNotesTest(TestCase):
    def test_preserves_nongameplay_changes_and_does_not_grant_hidden_targets(self):
        cfg=engine.load_config(ROOT/'scenario-full-scope-candidate.json')
        obs=engine.observe(cfg,engine.start(cfg),'a',0)
        action=engine.fallback(obs)
        reply={**action,'priority':'p'*257}
        hidden={**reply,'order':'expand','target':'t-00-00-not-visible'}
        traces=[{'error':'Invalid priority field','output':json.dumps(x)} for x in (reply,hidden)]
        d={'action':action,'attempts':traces,'source':'model'}
        r={'replay_sha256':'authored test placeholder',
           'turns':[{'turn':1,'decisions':{'a':d},'observations':{'a':obs}}]}
        with patch('audit_choice_notes.engine.verify',return_value=True):
            audit=audit_choice_notes.evaluate(r)
        self.assertEqual(audit['distinct_decision_windows_with_note_rejection'],1)
        self.assertEqual(audit['first_rejections_recovered_with_same_gameplay'],1)
        self.assertEqual(audit['first_rejections_recovered_with_different_gameplay'],0)
        self.assertEqual(audit['rows'][0]['new_result'],'legal unchanged text')
        self.assertTrue(audit['rows'][1]['new_result'].startswith('still rejected:'))
        self.assertNotIn('ppppp',json.dumps(audit))
