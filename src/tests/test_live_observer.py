import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from urllib.request import Request, urlopen
from urllib.error import HTTPError
import unittest
from http.server import ThreadingHTTPServer
import engine
from live_observer import CommittedReplay,handler


class LiveObserverTest(unittest.TestCase):
    def test_committed_only_etag_and_no_governor_commands(self):
        with TemporaryDirectory() as d:
            p=Path(d)
            sc=engine.scenario_state(engine.load_config())
            sc.update(turns=2,drought_turns=[])
            cfg=engine.prepare(sc)
            scenario=(p/'scenario.json');scenario.write_text(json.dumps(sc))
            jp=p/'run.checkpoint.json'
            pin={'machine':'reference-host.local','scenario_file_sha256':hashlib.sha256(scenario.read_bytes()).hexdigest(),
                 'assignments':{s:{'name':'Testing dummy, no generation'} for s in engine.SEATS}}
            # A valid zero-turn checkpoint can be viewed; a temp file must not be read.
            jp.write_text(json.dumps({'pins':pin,'records':[]}))
            (p/'run.checkpoint.json.tmp').write_text('invalid pending data')
            source=CommittedReplay(jp,scenario)
            with ThreadingHTTPServer(('127.0.0.1',0),handler(source)) as server:
                thread=Thread(target=server.serve_forever,daemon=True);thread.start()
                url=f'http://127.0.0.1:{server.server_port}/committed.json'
                try:
                    with urlopen(url,timeout=3) as f:
                        tag=f.headers['ETag'];r=json.load(f)
                    self.assertEqual(r['turns'],[])
                    self.assertFalse(r['complete'])
                    self.assertEqual(r['initial'],engine.start(cfg))
                    with self.assertRaises(HTTPError) as etag:
                        urlopen(Request(url,headers={'If-None-Match':tag}),timeout=3)
                    self.assertEqual(etag.exception.code,304)
                    with self.assertRaises(HTTPError) as write:
                        urlopen(Request(url,data=b'{}'),timeout=3)
                    self.assertEqual(write.exception.code,405)
                    jp.write_text(json.dumps({'pins':{**pin,'scenario_file_sha256':'bad'},'records':[]}))
                    with self.assertRaises(HTTPError) as err:urlopen(url,timeout=3)
                    self.assertEqual(err.exception.code,503)
                finally:
                    server.shutdown()
                    thread.join(3)
