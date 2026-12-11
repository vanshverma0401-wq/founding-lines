"""Local-only Studio match settings and preflight page (does not call providers)."""
from host_policy import studio_host_allowed
import argparse
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import json
import fcntl
import os
from pathlib import Path
import socket
import subprocess
import sys
import time
import uuid
from threading import Lock
import match_setup
import studio_scenario
import studio_fork_panel
import studio_timed_lease
import timed_fork_runner

ROOT=Path(__file__).resolve().parent

class LocalLauncher:
    def __init__(self, output):
        self.output=Path(output)
        self.lock=Lock()
        self.proc=None
        self.folder=None
        self.kind=None
        self.forks=studio_fork_panel.StudioForkPanel(self.output.parent/'operator-timed-forks',self,ROOT)
    def assert_idle(self):
        if self.proc is not None and self.proc.poll() is None:
            raise ValueError('A Studio match is already running')

    def start_process(self,command,folder,kind,log_name):
        # All panel instances using this output root share one live function.
        # The child inherits the lock, so a panel restart cannot start a second
        # process while the original match is still active.
        gate=self.output.parent/'.studio-panel-runtime.lock'
        fd=os.open(gate,os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW,0o600)
        try:
            try:fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
            except BlockingIOError as error:
                raise ValueError('A Studio panel match is already running') from error
            with studio_timed_lease.acquire(ROOT.parent) as inference:
                log=folder/log_name
                logfile=os.open(log,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
                child_env={**os.environ,studio_timed_lease.HANDOFF_ENV:str(inference)}
                with os.fdopen(logfile,'wb') as stream:
                    self.proc=subprocess.Popen(command,cwd=ROOT,stdout=stream,stderr=subprocess.STDOUT,
                                               start_new_session=True,pass_fds=(fd,inference),env=child_env)
            self.folder=folder
            self.kind=kind
        finally:os.close(fd)
    def launch(self, raw):
        with self.lock:
            if not studio_host_allowed():raise ValueError('Launch only on Mac Studio')
            self.assert_idle()
            p=match_setup.preflight(raw,ROOT)
            d=p['setup']; roster=d['seats']
            if any(x['mode']=='hosted' for x in roster.values()):
                raise ValueError('Hosted seats are drafts. Use an installed or manual seat.')
            if not p['scenario_present'] or not (ROOT/d['scenario']).resolve().is_relative_to(ROOT):
                raise ValueError('Choose an available Studio scenario')
            if any(v=='local file missing' for v in p['seat_preflight'].values()):
                raise ValueError('An installed local snapshot is missing')
            manual=any(x['mode']=='manual' for x in roster.values())
            if any(x['mode']=='manual' and len(x['model'])>80 for x in roster.values()):
                raise ValueError('Manual model labels for the current runner are limited to 80 characters')
            import engine
            c=engine.load_config(ROOT/d['scenario'])
            cfg=engine.scenario_state(c)
            if 'lineage' in cfg:raise ValueError('Use the separate pinned local timed-child path for a fork')
            if cfg['turns']<p['windows_upper_bound']:
                raise ValueError('This scenario is too short for the selected duration and cadence')
            self.output.mkdir(parents=True,mode=0o700,exist_ok=True)
            folder=self.output/(time.strftime('%Y%m%dT%H%M%SZ',time.gmtime())+'-'+uuid.uuid4().hex[:8])
            folder.mkdir(mode=0o700)
            def save(name,value):
                f=folder/name
                with f.open('x') as fp:json.dump(value,fp,indent=2)
                f.chmod(0o600)
                return f
            save('scenario-at-launch.json',cfg)
            operator=save('operator-setup.json',d)
            cmd=[sys.executable,str(ROOT/'timed_match.py'),'--setup',str(operator),'--folder',str(folder/'match')]
            self.start_process(cmd,folder,'preset','runner.log')
            return self.status()
    def status(self):
        if self.proc is None:return {'status':'no match launched in this panel'}
        code=self.proc.poll()
        if self.kind=='timed-fork':
            return {'status':'Short timed child running in Scenario Studio' if code is None else 'Short timed child ended; open Scenario Studio for its receipt',
                    'run_kind':'timed-fork','process_exit':code}
        out={'status':'Studio process running; awaiting clock receipt' if code is None else ('ended' if code==0 else 'runner stopped before successful completion'),
             'run':self.folder.name,'process_exit':code}
        try:
            from timed_match import read_clock_status
            safe=read_clock_status(self.folder/'match',process_running=code is None)
            out['clock']={k:safe[k] for k in ('status','clock_policy','scheduled_windows','committed_rounds',
                          'duration_ns','active_elapsed_ns','paused_elapsed_ns','real_elapsed_ns',
                          'remaining_ns','settlement_season')}
        except (ImportError,OSError,ValueError,KeyError):
            pass
        return out


class SetupHandler(BaseHTTPRequestHandler):
    def reply(self,code,data,mime,download=None):
        self.send_response(code)
        self.send_header('Content-Type',mime)
        self.send_header('Content-Length',str(len(data)))
        self.send_header('Cache-Control','no-store')
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Referrer-Policy','no-referrer')
        if download:self.send_header('Content-Disposition',f'attachment; filename="{download}"')

        self.send_header('Content-Security-Policy',"default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; connect-src 'self'; base-uri 'none'; frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(data)
    def local(self):
        host=f'127.0.0.1:{self.server.server_port}'
        return self.headers.get('Host')==host and self.headers.get('Origin') in (None,f'http://{host}')
    def do_GET(self):
        if not self.local():return self.send_error(403)
        if self.path=='/api/status':
            runner=getattr(self.server,'launcher',None)
            data={'can_launch':bool(runner),'can_launch_short_fork':bool(runner),**(runner.status() if runner else {'status':'preflight only'})}
            return self.reply(200,json.dumps(data).encode(),'application/json')
        if self.path=='/scenario':
            return self.reply(200,(ROOT/'scenario-studio.html').read_bytes(),'text/html; charset=utf-8')
        if self.path=='/api/scenario/base':
            return self.reply(200,json.dumps(studio_scenario.starter(ROOT,studio_scenario.BASE_SCENARIOS[0])).encode(),'application/json')
        if self.path.split('?',1)[0]!='/':return self.send_error(404)
        self.reply(200,(ROOT/'new-match.html').read_bytes(),'text/html; charset=utf-8')
    def do_POST(self):
        if not self.local():return self.send_error(403)
        runner=getattr(self.server,'launcher',None)
        if self.path.startswith('/api/timed-fork/'):
            return self.fork_request(runner)
        scenario_actions={'/api/scenario/seed-droughts':studio_scenario.schedule_droughts, '/api/scenario/validate':studio_scenario.preview,'/api/scenario/fork':studio_scenario.fork,
                          '/api/scenario/base':lambda name: studio_scenario.starter(ROOT,name),
                          '/api/scenario/register':lambda draft:studio_scenario.register(ROOT,draft)}
        if self.path not in ('/api/preflight','/api/launch',*scenario_actions) or self.path=='/api/launch' and not runner:
            return self.send_error(404)
        if self.path in ('/api/launch','/api/scenario/register') and self.headers.get('Origin')!=f'http://127.0.0.1:{self.server.server_port}':
            return self.send_error(403)
        if self.headers.get_content_type()!='application/json':return self.send_error(415)
        try:
            n=int(self.headers.get('Content-Length','0'))
            limit=64*1024*1024 if self.path=='/api/scenario/fork' else 131072 if self.path in scenario_actions else 16384
            if not 0<n<=limit:return self.send_error(413)
            raw=json.loads(self.rfile.read(n))
            if self.path in scenario_actions:data=scenario_actions[self.path](raw)
            else:data=runner.launch(raw) if self.path=='/api/launch' else match_setup.preflight(raw,ROOT)
            code=200
        except (ValueError,TypeError,KeyError,OSError) as e:
            data={'error':str(e) if not isinstance(e, json.JSONDecodeError) else 'Malformed JSON setup'}
            code=400
        self.reply(code,json.dumps(data).encode(),'application/json')
    def fork_request(self,runner):
        actions={'/api/timed-fork/prepare','/api/timed-fork/status','/api/timed-fork/start',
                 '/api/timed-fork/resume','/api/timed-fork/artifact'}
        if self.path not in actions or not runner:return self.send_error(404)
        if self.headers.get('Origin')!=f'http://127.0.0.1:{self.server.server_port}':
            return self.send_error(403)
        prepare=self.path.endswith('/prepare')
        if self.headers.get_content_type()!=('application/octet-stream' if prepare else 'application/json'):
            return self.send_error(415)
        if self.headers.get('Transfer-Encoding') is not None or len(self.headers.get_all('Content-Length',[]))!=1:
            return self.send_error(400)
        try:
            size=int(self.headers['Content-Length'])
            if not 0<size<=(64*1024*1024 if prepare else 4096):
                return self.send_error(413)
            self.connection.settimeout(25)
            raw=self.rfile.read(size)
            if len(raw)!=size:raise ValueError('Incomplete fork request')
            if prepare:
                metadata=self.headers.get('X-Founding-Lines-Fork','')
                if not 1<=len(metadata)<=8192:raise ValueError('Missing or oversized fork metadata')
                from urllib.parse import unquote
                d=json.loads(unquote(metadata,errors='strict'),object_pairs_hook=timed_fork_runner._unique)
                result=runner.forks.prepare(raw,d)
            else:
                d=json.loads(raw,object_pairs_hook=timed_fork_runner._unique)
                if self.path.endswith('/artifact'):
                    blob,mime,name=runner.forks.artifact(d)
                    return self.reply(200,blob,mime,download=name)
                if self.path.endswith('/status'):
                    if type(d) is not dict or set(d)!={'run'}:raise ValueError('Provide only the opaque Studio fork ID')
                    result=runner.forks.status(d['run'])
                else:result=runner.forks.launch(d,resume=self.path.endswith('/resume'))
            return self.reply(200,json.dumps(result).encode(),'application/json')
        except (ValueError,TypeError,KeyError,OSError,RuntimeError) as error:
            detail=('Studio could not read or write the private fork evidence' if isinstance(error,OSError)
                    else 'Malformed fork request' if isinstance(error,json.JSONDecodeError) else str(error))
            return self.reply(400,json.dumps({'error':detail}).encode(),'application/json')
    def log_message(self,*args):
        pass

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--port',type=int,default=8879)
    p.add_argument('--enable-launch',action='store_true',help='Expose explicit local launch control')
    o=p.parse_args()
    with ThreadingHTTPServer(('127.0.0.1',o.port),SetupHandler) as http:
        if o.enable_launch:
            http.launcher=LocalLauncher(ROOT/'dist'/'operator-matches')
        print(f'http://127.0.0.1:{http.server_port}/',flush=True)
        http.serve_forever()
