"""Local read-only map projection of committed Studio clock rounds."""
from host_policy import studio_host_allowed
from argparse import ArgumentParser
from hashlib import sha256
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import json
from pathlib import Path
import re
from urllib.parse import urlsplit,parse_qs
from threading import Lock
import engine
from replay_archive import encode,public_projection

def read(path,limit=128*1024*1024):
    if path.is_symlink() or path.stat().st_size>limit:raise ValueError('Unexpected observer file')
    return json.loads(path.read_bytes())

class TimedObserver:
    def __init__(self,folder,scenario):
        self.folder=Path(folder)
        self.scenario=Path(scenario)
        self.lock=Lock()
        self.tags=[]
    def frame(self,n=None):
        with self.lock:
            j=read(self.folder/'journal.json')
            s=engine.load_config(self.scenario)
            g=j['guard']
            if g.get('scenario_sha256')!=engine.digest(engine.scenario_state(s)):
                raise ValueError('Timed observer scenario pin differs')
            commits=[w for w in j['windows'] if w['status']=='committed']
            tags=[x['checkpoint_sha256'] for x in commits]
            if self.tags!=tags[:len(self.tags)]:raise ValueError('Committed timeline moved backwards')
            if n is None:n=len(commits)
            if type(n) is not int or not 0<=n<=len(commits):raise ValueError('Round is not committed')
            if n==0:
                state=engine.start(s)
                r={'tiles':s['tiles'],'initial':state,'turns':[]}
            else:
                row=read(self.folder/'turns'/f'{n:03d}.json')
                w=commits[n-1]
                if w['turn']!=n or row['turn']!=n or engine.digest(row['after'])!=row['checkpoint_sha256'] or row['checkpoint_sha256']!=w['checkpoint_sha256']:
                    raise ValueError('Round is unpublished or differs from its checkpoint')
                r={'tiles':s['tiles'],'initial':row['after'],'turns':[row]}
            h,t=public_projection(r)
            out={'projection':'map-only, no pending turns or messages','viewed_round':n,'committed_rounds':len(commits),
                 'phase':j['status'],'tiles':h['tiles'],'state':h['initial'],'events':t[0]['events'] if t else [],
                 'season':t[0]['season'] if t else None}
            self.tags=tags
            return encode(out)

def handler(source):
    class Spectate(BaseHTTPRequestHandler):
        def do_GET(self):
            host=f'127.0.0.1:{self.server.server_port}'
            if self.headers.get('Host')!=host or self.headers.get('Origin') not in (None,f'http://{host}'):
                return self.send_error(403)
            url=urlsplit(self.path)
            if url.path!='/committed-frame.json':return self.send_error(404)
            try:
                q=parse_qs(url.query)
                if set(q)-{'round'} or any(len(v)!=1 or not re.fullmatch('[0-9]{1,5}',v[0]) for v in q.values()):raise ValueError()
                raw=source.frame(int(q['round'][0]) if 'round' in q else None)
            except (ValueError,KeyError,TypeError,OSError):return self.send_error(503,'Committed map frame not available')
            tag='"'+sha256(raw).hexdigest()+'"'
            if self.headers.get('If-None-Match')==tag:
                self.send_response(304);self.send_header('ETag',tag);self.end_headers();return
            self.send_response(200);self.send_header('ETag',tag)
            self.send_header('Cache-Control','private, no-store')
            self.send_header('X-Content-Type-Options','nosniff')
            self.send_header('Content-Type','application/json')
            self.send_header('Content-Length',str(len(raw)));self.end_headers();self.wfile.write(raw)
        def do_POST(self):return self.send_error(405)
        def log_message(self,*args):pass
    return Spectate

if __name__=='__main__':
    import socket
    p=ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path);p.add_argument('scenario',type=Path);p.add_argument('--port',type=int,default=8881)
    args=p.parse_args()
    if not studio_host_allowed():p.error('Run on Mac Studio')
    with ThreadingHTTPServer(('127.0.0.1',args.port),handler(TimedObserver(args.folder,args.scenario))) as server:
        print(f'Studio loopback only: http://127.0.0.1:{server.server_port}/committed-frame.json',flush=True)
        server.serve_forever()
