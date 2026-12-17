from contextlib import closing, contextmanager
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
import io
import fcntl
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch
from urllib.parse import quote
import zipfile

import engine
import studio_fork_panel as panel
import studio_setup
import timed_match

RUN='fork-'+'d'*32


@contextmanager
def server(launcher=None):
    with ThreadingHTTPServer(('127.0.0.1',0),studio_setup.SetupHandler) as http:
        if launcher:http.launcher=launcher
        task=Thread(target=http.serve_forever,daemon=True)
        task.start()
        with closing(HTTPConnection('127.0.0.1',http.server_port,timeout=5)) as client:
            origin=f'http://127.0.0.1:{http.server_port}'
            def request(path,data,extra=None,body=None):
                h={'Origin':origin,'Content-Type':'application/json',**(extra or {})}
                client.request('POST',path,json.dumps(data).encode() if body is None else body,h)
                r=client.getresponse()
                return r.status,dict(r.getheaders()),r.read()
            try:yield request
            finally:http.shutdown();task.join()


class BrowserFork(TestCase):
    def setUp(self):
        temp=TemporaryDirectory();self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        self.launcher=studio_setup.LocalLauncher(self.root/'preset')
        self.forks=self.launcher.forks
        self.forks.root.mkdir(mode=0o700)
        self.folder=self.forks.root/RUN
        self.folder.mkdir(mode=0o700)
        self.manifest={'inherited_rounds':18,'parent_replay_sha256':'parent','parent_checkpoint_sha256':'checkpoint',
                       'child_schedule':{'duration_ns':120000000000,'cadence_ns':60000000000}}
        self.challenge=engine.digest(self.manifest)
        self.pin={'ancestry_sha256':self.challenge,'era':'new-era','source_changes':{},
                  'local':{'assignments':{'a':{'name':'fixture'}},'scenario_file_sha256':'fixture'}}
        for name,val in [(panel.forkio.FORK_FILE,self.manifest),(panel.native.PIN,self.pin),
                         (panel.native.SCENARIO,{}),(panel.forkio.PARENT_FILE,{'secret':'private-parent'})]:
            timed_match.write(self.folder/name,val)
        self.command={'run':RUN,'challenge':self.challenge,'confirmed':True}

    def journal(self,state):
        timed_match.write(self.folder/'journal.json',{'status':state,'guard':{
            'source':self.pin,'fork_ancestry_sha256':self.challenge},'windows':[{'status':'committed'}]})

    def test_http_guards_and_exact_upload_bytes(self):
        body=b' { "parent" : "preserve exact bytes" } \n'
        headers={'Content-Type':'application/octet-stream',
                 'X-Founding-Lines-Fork':quote(json.dumps({'turn':18,'future':{'drought_turns':[20]},'seconds':120,'cadence':60}))}
        with server() as req:
            self.assertEqual(req('/api/timed-fork/prepare',None,headers,body)[0],404)
        with server(self.launcher) as req,patch.object(self.forks,'prepare',return_value={'pinned':True}) as prepare:
            path='/api/timed-fork/prepare'
            self.assertEqual(req(path,None,{**headers,'Origin':'https://elsewhere.invalid'},body)[0],403)
            self.assertEqual(req(path,None,{**headers,'Origin':''},body)[0],403)
            self.assertEqual(req(path,None,{'Content-Type':'application/json'},body)[0],415)
            self.assertEqual(req(path,None,{**headers,'X-Founding-Lines-Fork':'%7B%22turn%22:1,%22turn%22:2%7D'},body)[0],400)
            prepare.assert_not_called()
            self.assertEqual(req(path,None,headers,body)[0],200)
            self.assertEqual(prepare.call_args.args[0],body)
            self.assertEqual(prepare.call_args.args[1]['future'],{'drought_turns':[20]})
            self.assertEqual(req('/api/timed-fork/status',{'run':'../replays'})[0],400)
            self.assertEqual(req('/api/timed-fork/status',{'run':RUN,'path':'../secret'})[0],400)
            self.assertEqual(req('/api/timed-fork/status',{'run':RUN})[0],200)
            for route in ('status','start','resume','artifact'):
                target='/api/timed-fork/'+route
                self.assertEqual(req(target,self.command,{'Origin':'https://elsewhere.invalid'})[0],403)
                self.assertEqual(req(target,self.command,{'Origin':''})[0],403)
                self.assertEqual(req(target,self.command,{'Host':'other.local:'+str(8879)})[0],403)

    def test_bad_interval_starts_no_verifier_or_server(self):
        with patch.object(panel.native,'prepare') as prepare:
            for change in ({'turn':True},{'seconds':180,'cadence':20},{'seconds':55},{'cadence':1},{'model':'hosted'}):
                opts={'turn':18,'seconds':120,'cadence':60,'future':{'drought_turns':[20]},**change}
                with self.assertRaises(ValueError):
                    self.forks.prepare(b'{}',opts)
            prepare.assert_not_called()

    def test_runtime_lock_disallows_overlap_across_panel_instances(self):
        path=self.root/'.studio-panel-runtime.lock'
        other=studio_setup.LocalLauncher(self.root/'different-panel-but-same-root')
        with path.open('wb') as lock_file,patch('studio_setup.subprocess.Popen') as popen:
            fcntl.flock(lock_file,fcntl.LOCK_EX|fcntl.LOCK_NB)
            with self.assertRaisesRegex(ValueError,'already running'):
                other.start_process(['unused'],self.folder,'timed-fork','not-created.log')
            popen.assert_not_called()

    def test_browser_requires_confirmed_fresh_match_then_resume(self):
        with server(self.launcher) as req, patch.object(panel.forkio,'open_context',return_value=SimpleNamespace()), \
             patch.object(panel.native,'_collect',return_value=self.pin) as collect, \
             patch('studio_setup.subprocess.Popen') as popen, \
             patch.object(studio_setup,'ROOT',self.root/'mock-src'):
            # The launcher's project lock then lives in this test's temporary folder, not the checkout.
            fake=Mock();fake.poll.return_value=None;popen.return_value=fake
            self.assertEqual(req('/api/timed-fork/start',{**self.command,'confirmed':False})[0],400)
            self.assertEqual(req('/api/timed-fork/start',{**self.command,'challenge':'stale'})[0],400)
            self.assertEqual(req('/api/timed-fork/resume',self.command)[0],400)
            with patch.object(panel.native,'_collect',return_value={}):
                self.assertEqual(req('/api/timed-fork/start',self.command)[0],400)
            popen.assert_not_called()
            code,_,result=req('/api/timed-fork/start',self.command)
            self.assertEqual(code,200); self.assertEqual(json.loads(result)['status'],'running')
            self.assertTrue(popen.call_args.args[0][1].endswith('timed_fork_native.py'))
            self.assertNotIn('--setup',popen.call_args.args[0])
            self.assertEqual(req('/api/timed-fork/start',self.command)[0],400)
            fake.poll.return_value=75
            self.journal('active')
            self.assertEqual(req('/api/timed-fork/start',self.command)[0],400)
            other=Mock();other.poll.return_value=None;popen.return_value=other
            self.assertEqual(req('/api/timed-fork/resume',self.command)[0],200)
            self.assertIn('--resume',popen.call_args.args[0])
            self.assertEqual(collect.call_count,2)

    def test_private_and_redacted_are_distinct_confirmed_sealed_outputs(self):
        init={'ownership':{},'seats':{},'settlements':{},'fields':{},'units':{},'private':'secret-initial'}
        child={'tiles':[],'initial':init,'turns':[{'turn':19,'season':'Winter · Year 4',
               'after':init,'events':[{'kind':'cargo_delivered','seat':'a','message':'secret-event'},
               {'kind':'cargo_delivered','seat':'a','private_to':['a'],'message':'secret-private'}],
               'observations':{'a':'secret-observation'}}]}
        with server(self.launcher) as req, patch.object(panel.native,'verify',return_value=child) as verify:
            args={**self.command,'classification':'public-map-only'}
            self.assertEqual(req('/api/timed-fork/artifact',args)[0],400)
            self.journal('ended')
            timed_match.write(self.folder/'replay.json',child)
            timed_match.write(self.folder/'clock-receipt.json',{'secret':'private-clock'})
            self.assertEqual(req('/api/timed-fork/artifact',{**args,'confirmed':1})[0],400)
            code,h,r=req('/api/timed-fork/artifact',args)
            self.assertEqual(code,200)
            self.assertIn('map-only.json',h['Content-Disposition'])
            self.assertNotIn(b'secret',r)
            self.assertNotIn(b'parent',r)
            self.assertEqual(json.loads(r)['turns'][0]['events'],[{'kind':'cargo_delivered','seat':'a'}])
            code,h,z=req('/api/timed-fork/artifact',{**args,'classification':'private-exact'})
            self.assertEqual(code,200)
            self.assertIn('PRIVATE',h['Content-Disposition'])
            with zipfile.ZipFile(io.BytesIO(z)) as archive:
                self.assertEqual(set(archive.namelist()),set(panel.PRIVATE_FILES))
                self.assertIn(b'private-parent',archive.read(panel.forkio.PARENT_FILE))
            self.assertEqual(verify.call_count,2)
            (self.folder/'replay.json').unlink()
            (self.folder/'replay.json').symlink_to('/etc/hosts')
            self.assertEqual(req('/api/timed-fork/artifact',args)[0],400)
