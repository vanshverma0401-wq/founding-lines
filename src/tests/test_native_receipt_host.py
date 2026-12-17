"""Launch eligibility and receipt verification agree on the machine name, without model inference."""
import copy
import json
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

import engine
import host_policy
from match_clock import S, Schedule
from timed_match import Runner, canonical_decision

STUDIO_ROOT = Path(__file__).resolve().parents[1]


class FakeClock:
    def __init__(self):
        self.mono = 100 * S; self.wall = 200 * S; self.boot = 'fake-studio-boot'
    def sample(self): return {'mono': self.mono, 'wall': self.wall, 'boot': self.boot}
    def advance(self, n): self.mono += int(n * S); self.wall += int(n * S)
    def wait(self, n): self.advance(n)


def reply(req):
    obs = req.observation
    action = {'farm': obs['own']['workers'], 'wood': 0, 'effort': 0, 'order': 'none', 'target': '',
              'priority': 'Voluntary hold', 'statement': 'Hold this season.'}
    return canonical_decision(req, json.dumps(action), provider='engine-test')


class NativeReceiptHost(unittest.TestCase):
    def setUp(self):
        env = patch.dict(os.environ); env.start(); self.addCleanup(env.stop)
        os.environ.pop(host_policy.HOST_VARIABLE, None)
        os.environ.pop(host_policy.ENVIRONMENT_VARIABLE, None)
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name) / 'receipt'

    def sealed_replay(self, hostname):
        """A synthetic three-window run whose receipt is relabelled as real-clock evidence from `hostname`."""
        clock = FakeClock()
        config = engine.load_config(STUDIO_ROOT / 'scenario-full-smoke.json')
        assign = {s: {'mode': 'fixture', 'provider': 'engine-test', 'model': s} for s in engine.SEATS}
        runner = Runner(self.folder, config, Schedule(32 * S, 10 * S, 2 * S, 'automatic'), assign,
                        {'fixture_version': 1}, {s: reply for s in assign}, clock, testing=True)
        for opened in range(3):
            for _ in range(200):
                runner.tick()
                if len(runner.records) == opened + 1: break
                time.sleep(.002)
            clock.advance(10)
        clock.advance(2); runner.tick()
        replay = copy.deepcopy(runner.export()); replay.pop('replay_sha256')
        replay['runtime']['timed'].update(evidence='studio-real-clock', host=hostname)
        replay['replay_sha256'] = engine.digest(replay)
        return replay

    def test_a_machine_allowed_to_launch_produces_receipts_that_verify(self):
        os.environ[host_policy.HOST_VARIABLE] = 'operator-studio.local'
        self.assertIsNone(host_policy.native_host_problem('operator-studio.local'))
        self.assertTrue(engine.verify(self.sealed_replay('operator-studio.local')))

    def test_archived_receipts_with_the_public_label_verify(self):
        self.assertTrue(engine.verify(self.sealed_replay(host_policy.PUBLIC_HOST_LABEL)))

    def test_without_configuration_launch_fails_early_and_unknown_hosts_do_not_verify(self):
        self.assertIn('outside the public release scope', host_policy.native_host_problem('operator-studio.local'))
        with self.assertRaisesRegex(ValueError, 'outside the public release scope'):
            host_policy.require_native_host('operator-studio.local')
        with self.assertRaisesRegex(ValueError, 'host provenance'):
            engine.verify(self.sealed_replay('operator-studio.local'))

    def test_another_machine_is_refused_at_launch_and_at_verification(self):
        os.environ[host_policy.HOST_VARIABLE] = 'operator-studio.local'
        self.assertIsNotNone(host_policy.native_host_problem('other-laptop.local'))
        with self.assertRaisesRegex(ValueError, 'host provenance'):
            engine.verify(self.sealed_replay('other-laptop.local'))

    def test_launch_eligibility_implies_receipt_trust(self):
        for configured in (None, 'operator-studio.local', host_policy.PUBLIC_HOST_LABEL):
            for current in ('operator-studio.local', 'other-laptop.local', host_policy.PUBLIC_HOST_LABEL):
                os.environ.pop(host_policy.HOST_VARIABLE, None)
                if configured: os.environ[host_policy.HOST_VARIABLE] = configured
                if host_policy.native_host_problem(current) is None:
                    self.assertTrue(host_policy.receipt_host_trusted(current), (configured, current))


if __name__ == '__main__':
    unittest.main()
