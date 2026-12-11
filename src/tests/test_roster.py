import hashlib,json,tempfile
from pathlib import Path
from unittest import TestCase
import roster

class LocalRoster(TestCase):
    def test_no_fetch_and_strict_distinctness(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d); refs=[]
            for i in range(4):
                b=bytes([i]);k=f'fake-test-{i}';(p/(k+'.gguf')).write_bytes(b)
                refs.append(dict(local_id=k,snapshot=f'fake:test-{i}',label=k,sha256=hashlib.sha256(b).hexdigest()))
            cfg=p/'roster.json';cfg.write_text(json.dumps(refs))
            self.assertEqual(len(roster.load(cfg,p)),4)
            (p/'fake-test-2.gguf').write_bytes(b'wrong hash')
            with self.assertRaisesRegex(ValueError,'checksum'):roster.load(cfg,p)
            cfg.write_text(json.dumps([refs[0]]*4))
            with self.assertRaises(ValueError):roster.load(cfg,p)
            refs[0]['local_id']='../outside'
            cfg.write_text(json.dumps(refs))
            with self.assertRaisesRegex(ValueError,'Invalid local model'):roster.load(cfg,p)
