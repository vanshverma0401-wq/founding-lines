import json
from pathlib import Path
import shutil
import tempfile
import unittest
import replay_archive as r

ROOT=Path(__file__).resolve().parents[1]
class ReplayArchive(unittest.TestCase):
    def test_exact_restore_and_seek(self):
        data=json.loads((ROOT/'replays/scripted-completion.json').read_text())
        with tempfile.TemporaryDirectory() as t:
            out=Path(t)/'original'; clone=Path(t)/'backup'
            manifest=r.write(data,out,batch=3)
            shutil.copytree(out,clone)
            self.assertEqual(manifest['canonical_digest'],r.digest(r.encode(data)))
            self.assertEqual(r.verify(clone),data)
            self.assertEqual(r.read_turn(clone,7),data['turns'][6])
            items=manifest['chunks']
            target=clone/items[-1]['file']
            target.write_bytes(target.read_bytes().replace(b'after',b'AFTER',1))
            self.assertEqual(r.read_turn(clone,1)['turn'],1)
            with self.assertRaises(ValueError):r.verify(clone)
    def test_public_excludes_nested_private_and_authored_text(self):
        data=json.loads((ROOT/'replays/scripted-completion.json').read_text())
        canary='AUTHORED-REPLAY-SECRET'
        data['title']=canary
        data['seats']['a']['name']=canary
        data['turns'][0]['decisions']['a']['attempts']=[{'input':canary}]
        data['turns'][0]['events'] += [
            {'kind':'field_tended','seat':'a','tile':'t-01-01','text':canary},
            {'kind':'cargo_delivered','seat':'a','tile':'t-01-01','private_to':['a','b'],'text':canary},
            {'kind':'freight_dispatched','seat':'a','tile':'t-01-01','privacy':'participants','participants':['a','c'],'text':canary},
            {'kind':'freight_delivered','seat':'c','tile':'t-01-02','participants':['a','c'],'text':canary},
            {'kind':'road_built','seat':'b','tile':'t-01-03','privacy':'public','visibility':'public'},
            {'kind':'private_message','seat':'a','tile':'t-01-01','text':canary}]
        with tempfile.TemporaryDirectory() as t:
            out=Path(t)/'public'
            r.write(data,out,public=True)
            projection=r.verify(out)
            self.assertNotIn(canary,r.encode(projection).decode())
            self.assertNotIn('cargo_delivered',{e['kind'] for e in projection['turns'][0]['events']})
            self.assertNotIn('observations',projection['turns'][0])
            self.assertNotIn('decisions',projection['turns'][0])
            kinds={e['kind'] for e in projection['turns'][0]['events']}
            self.assertNotIn('freight_dispatched',kinds)
            self.assertNotIn('freight_delivered',kinds)
            self.assertIn('road_built',kinds)
