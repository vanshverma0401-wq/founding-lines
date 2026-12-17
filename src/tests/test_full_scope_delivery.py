"""Gate checks without pretending a mock replay is verified gameplay."""
import json
from pathlib import Path
import tempfile
from unittest import TestCase
from unittest.mock import patch
from build_full_scope_delivery import collect, DURATIONS

def sealed():
    steps=['full-suite','founding-fairness','smoke','smoke-audit','study-comparison']
    steps.extend(f'{prefix}-{n}' for prefix in ('run','audit') for n in DURATIONS)
    return {'host':'reference-host.local','phase':'sealed','commit':'test-pin',
            'steps':[{'step':label,'exit':0} for label in steps]}

class DeliveryGate(TestCase):
    def test_refuses_active_queue(self):
        with tempfile.TemporaryDirectory() as t, patch('build_full_scope_delivery.socket.gethostname',return_value='reference-host.local'):
            p = Path(t)
            (p/'status.json').write_text(json.dumps({'phase':'run-90'}))
            with self.assertRaisesRegex(ValueError,'No sealed queue'):
                collect(p,p/'test.zip')
            self.assertFalse((p/'test.zip').exists())

    def test_refuses_mismatched_clock_before_writing_zip(self):
        with tempfile.TemporaryDirectory() as t, patch('build_full_scope_delivery.socket.gethostname',return_value='reference-host.local'):
            p = Path(t)
            (p/'status.json').write_text(json.dumps(sealed()))
            (p/'preset-30').mkdir()
            (p/'preset-30'/'replay.json').write_text(json.dumps({'replay_sha256':'correct'}))
            (p/'audit-30.log').write_text(json.dumps({'replay_sha256':'wrong'}))
            with self.assertRaisesRegex(ValueError,'does not match'):
                collect(p,p/'test.zip')
            self.assertFalse((p/'test.zip').exists())

    def test_refuses_a_claimed_seal_with_missing_stages(self):
        with tempfile.TemporaryDirectory() as t, patch('build_full_scope_delivery.socket.gethostname',return_value='reference-host.local'):
            p=Path(t)
            state=sealed()
            state['steps']=[r for r in state['steps'] if r['step']!='audit-90']
            (p/'status.json').write_text(json.dumps(state))
            with self.assertRaisesRegex(ValueError,'missing successful Studio stages'):
                collect(p,p/'test.zip')
            self.assertFalse((p/'test.zip').exists())
