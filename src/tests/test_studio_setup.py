import contextlib
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
import json
from threading import Thread
import unittest
from unittest.mock import patch, Mock
from pathlib import Path
import tempfile
import match_setup
import studio_setup

class StudioSetup(unittest.TestCase):
    def test_private_server_preflight_and_no_launch_route(self):
        with ThreadingHTTPServer(('127.0.0.1',0),studio_setup.SetupHandler) as srv:
            t=Thread(target=srv.serve_forever,daemon=True)
            t.start()
            try:
                with contextlib.closing(HTTPConnection('127.0.0.1',srv.server_port,timeout=4)) as h:
                    def request(method,path,body=None,headers=None):
                        h.request(method,path,body,headers or {})
                        r=h.getresponse()
                        return r.status,r.read()
                    code,body=request('GET','/')
                    self.assertEqual(code,200)
                    self.assertIn(b'<h1>New match</h1>',body)
                    cfg=json.dumps(match_setup.initial(90))
                    headers={'Content-Type':'application/json'}
                    code,body=request('POST','/api/preflight',cfg,headers)
                    self.assertEqual(code,200)
                    self.assertEqual(json.loads(body)['windows_upper_bound'],98)
                    self.assertEqual(request('POST','/api/launch',cfg,headers)[0],404)
                    self.assertEqual(request('POST','/api/preflight',cfg,{**headers,'Origin':'https://example.test'})[0],403)
                    self.assertEqual(request('GET','/',headers={'Host':'example.test'})[0],403)
                    self.assertEqual(request('POST','/api/preflight','{}',headers)[0],400)
            finally:
                srv.shutdown()
                t.join()


    def test_enabled_launcher_pins_inputs_and_rejects_overlap_and_hosted(self):
        cfg=match_setup.initial(30)
        with tempfile.TemporaryDirectory() as t, patch.dict('os.environ',{'FOUNDING_LINES_STUDIO_HOST':'operator-studio.local'}), patch('studio_setup.socket.gethostname',return_value='operator-studio.local'), patch('studio_setup.subprocess.Popen') as popen:
            root=Path(t).resolve()
            project=root/'fake-project';project.mkdir()
            models=root/'models';models.mkdir()
            for label in ('qwen2.5','llama3.2'):
                (models/f'{label}.gguf').touch()
            filename=cfg['scenario']
            (project/filename).write_bytes((studio_setup.ROOT/filename).read_bytes())
            root_patch=patch('studio_setup.ROOT',project)
            root_patch.start()
            self.addCleanup(root_patch.stop)
            launcher=studio_setup.LocalLauncher(root/'runs')
            h=match_setup.initial(30)
            h['seats']['a']={'mode':'hosted','provider':'OpenAI','model':'fixture-model',
                             'timeout_seconds':45,'temperature':.2,'max_output_tokens':128,
                             'credential_ref':'alias:fixture'}
            with self.assertRaisesRegex(ValueError,'drafts'):launcher.launch(h)
            popen.assert_not_called()
            child=Mock(); child.poll.return_value=None
            popen.return_value=child
            status=launcher.launch(cfg)
            self.assertIn('awaiting clock receipt',status['status'])
            folder=root/'runs'/status['run']
            self.assertEqual(json.loads((folder/'operator-setup.json').read_text()),cfg)
            self.assertEqual((folder/'operator-setup.json').stat().st_mode & 0o777,0o600)
            self.assertIn('--setup',popen.call_args.args[0])
            self.assertTrue(popen.call_args.kwargs['start_new_session'])
            with self.assertRaisesRegex(ValueError,'already running'):launcher.launch(cfg)
            popen.assert_called_once()
