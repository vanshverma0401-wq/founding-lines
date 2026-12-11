import copy
import json
from pathlib import Path
import unittest
import tempfile
import engine
import timed_observer

ROOT=Path(__file__).resolve().parents[1]

class TimedObserver(unittest.TestCase):
    def test_only_committed_hash_checked_never_pending_or_notes(self):
        e=json.loads((ROOT/'replays/scripted-completion.json').read_text())
        secret='PRIVATE-TEST-CANARY'
        with tempfile.TemporaryDirectory() as t:
            root=Path(t); scenario=root/'scenario.json';scenario.write_text(json.dumps(e['scenario']))
            turns=root/'turns';turns.mkdir()
            row=copy.deepcopy(e['turns'][0]);row['events'].append({'kind':'field_tended','tile':'t-06-04','seat':'a','private_to':['a'],'text':secret})
            row['observations']['a']['canary']=secret
            engine.write(row,turns/'001.json')
            engine.write(e['turns'][1],turns/'002.json')
            j={'status':'active','guard':{'scenario_sha256':e['scenario_sha256']},'pending':{'secret':secret},'windows':[]}
            engine.write(j,root/'journal.json')
            ob=timed_observer.TimedObserver(root,scenario)
            self.assertEqual(json.loads(ob.frame())['viewed_round'],0)
            with self.assertRaises(ValueError):ob.frame(1)
            j['windows'].append({'status':'committed','turn':1,'checkpoint_sha256':row['checkpoint_sha256']})
            engine.write(j,root/'journal.json')
            b=ob.frame()
            self.assertNotIn(secret,b.decode())
            self.assertEqual(json.loads(b)['committed_rounds'],1)
            self.assertEqual(json.loads(ob.frame(0))['viewed_round'],0)
            with self.assertRaises(ValueError):ob.frame(2)
            j['windows']=[]
            engine.write(j,root/'journal.json')
            with self.assertRaisesRegex(ValueError,'backwards'):ob.frame()
