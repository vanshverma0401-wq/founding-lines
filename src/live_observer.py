"""Studio-local read-only replay endpoint. It never accepts governor orders."""
import argparse
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
from threading import Lock
import engine


class CommittedReplay:
    def __init__(self, journal, scenario):
        self.journal=Path(journal)
        self.scenario=Path(scenario)
        self.lock=Lock()
        self.last_version=None
        self.last_source=None
        self.body=None
        self.tag=None

    def snapshot(self):
        with self.lock:
            meta=self.journal.stat()
            stamp=(meta.st_ino,meta.st_size,meta.st_mtime_ns)
            if self.last_version==stamp:return self.body,self.tag
            # Runner writes a temporary file then renames it. Never inspect the temporary file.
            raw=json.loads(self.journal.read_bytes())
            cfg=engine.load_config(self.scenario)
            pins=raw['pins']
            if sha256(self.scenario.read_bytes()).hexdigest()!=pins['scenario_file_sha256']:
                raise ValueError('Scenario pin does not match')
            records=raw['records']
            engine.resume(cfg,records)
            # Do not silently rewind an already served timeline after an unplanned journal replacement.
            if self.last_source is not None:
                old=self.last_source
                if len(records)<len(old) or records[:len(old)]!=old:
                    raise ValueError('New journal does not extend the previous committed turns')
            labels={s:pins['assignments'][s]['name'] for s in engine.SEATS}
            replay=engine.make_replay(cfg,labels,records,'local-models',
                {'machine':pins['machine'],'observation':'committed-turns-only','assignments':pins['assignments']})
            engine.verify(replay)
            body=json.dumps(replay,ensure_ascii=True,separators=(',',':')).encode()
            self.last_version=stamp;self.last_source=records
            self.body=body;self.tag='"'+sha256(body).hexdigest()+'"'
            return self.body,self.tag


def handler(source):
    class Observer(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path!='/committed.json':
                self.send_error(404)
                return
            try:body,tag=source.snapshot()
            except (ValueError,KeyError,OSError,TypeError):
                self.send_error(503,'A compatible committed snapshot is not ready')
                return
            if self.headers.get('If-None-Match')==tag:
                self.send_response(304);self.send_header('ETag',tag);self.end_headers()
                return
            self.send_response(200);self.send_header('Content-Type','application/json; charset=utf-8')
            self.send_header('Cache-Control','private, no-cache')
            self.send_header('X-Content-Type-Options','nosniff')
            self.send_header('Content-Length',str(len(body)));self.send_header('ETag',tag)
            self.end_headers();self.wfile.write(body)

        def do_POST(self):
            self.send_error(405,'Read only')
    return Observer


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('journal',type=Path)
    p.add_argument('scenario',type=Path)
    p.add_argument('--port',type=int,default=8878)
    a=p.parse_args()
    source=CommittedReplay(a.journal,a.scenario)
    with ThreadingHTTPServer(('127.0.0.1',a.port),handler(source)) as server:
        print(f'Studio loopback only, no MacBook connection configured: 127.0.0.1:{server.server_port}/committed.json',flush=True)
        server.serve_forever()


if __name__=='__main__': main()
