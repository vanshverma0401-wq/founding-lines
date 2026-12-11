"""P09 whole-run privacy: brings the standalone politics release audit into unittest.

tests/release_acceptance_politics.py is a script and is not discovered. These tests run
it, keep its stored replay tied to the current fixture, and search every outsider
observation and prompt for the private agreement IDs.
"""
import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

import engine
from politics_fixture import fixture

ROOT = Path(__file__).resolve().parents[1]
STORED = ROOT / 'replays' / 'scripted-politics.json'
PARTIES = {'a', 'c'}


class PoliticsReleaseAudit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.r = fixture()
        cls.ids = sorted({e['agreement'] for t in cls.r['turns'] for e in t['events'] if 'agreement' in e})

    def test_stored_replay_is_the_current_fixture(self):
        self.assertEqual(json.loads(STORED.read_text())['replay_sha256'], self.r['replay_sha256'])

    def test_standalone_audit_script_passes(self):
        env = dict(os.environ, PYTHONPATH=os.pathsep.join([str(ROOT), str(ROOT.parent)] +
                                                          ([os.environ['PYTHONPATH']] if os.environ.get('PYTHONPATH') else [])))
        done = subprocess.run([sys.executable, str(ROOT / 'tests' / 'release_acceptance_politics.py'), str(STORED)],
                              cwd=ROOT, env=env, capture_output=True, text=True, timeout=300)
        self.assertEqual(done.returncode, 0, done.stderr[-2000:])
        report = json.loads(done.stdout)
        self.assertEqual(report['replay_sha256'], self.r['replay_sha256'])
        self.assertEqual((report['retired_turn'], report['inactive_seat_requested_turns']), (18, 0))

    def test_no_seat_sees_terms_or_rivalries_it_is_not_party_to(self):
        terms = relations = 0
        for t in self.r['turns']:
            n = t['turn']
            for s, o in t['observations'].items():
                for pact in o['politics']['terms'].values():
                    self.assertIn(s, (pact['from'], pact['to']), n)
                    self.assertLess(pact['offered_turn'], n)
                    self.assertTrue(all(h['turn'] < n for h in pact['history']), n)
                    terms += 1
                for pair in o['politics']['relations'].values():
                    self.assertIn(s, pair['parties'], n)
                    self.assertLess(pair['opened_turn'], n)
                    relations += 1
            for e in t['events']:
                if 'agreement' in e:
                    self.assertEqual(set(e['private_to']), PARTIES, n)
        self.assertGreater(terms, 0)
        self.assertGreater(relations, 0)

    def test_outsiders_never_see_an_agreement_id_anywhere(self):
        self.assertEqual(len(self.ids), 4)
        party_sightings = 0
        for t in self.r['turns']:
            for s, o in t['observations'].items():
                text = json.dumps(o, sort_keys=True) + engine.prompt(o)
                hits = [i for i in self.ids if i in text]
                if s in PARTIES:
                    party_sightings += bool(hits)
                else:
                    self.assertEqual(hits, [], (t['turn'], s))
        self.assertGreater(party_sightings, 0)


if __name__ == '__main__':
    unittest.main()
