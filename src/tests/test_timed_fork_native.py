"""No provider, model server, or wall-clock launch in this suite."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

import engine
from match_clock import S,Schedule
import timed_fork_native as native
import timed_match


class NativeGate(TestCase):
    def setUp(self):
        self.fork=SimpleNamespace(assignments={
            s:{'mode':'local','provider':'llama.cpp','model':m,'label':l,'seed_base':seed}
            for s,(m,l,seed) in native.live.MODELS.items()},schedule=Schedule(120*S,60*S,5*S),
            manifest={'child_scenario_sha256':'1'*64},inherited=[{},{}])
        self.local={'machine':'reference-host.local','backend':'llama.cpp native local (Metal)',
            'api_spend_usd':0,'assignments':{s:{'id':a['model']+':3b','name':a['label'],
            'seed_base':a['seed_base'],'weights_sha256':'sha256:'+'1'*64} for s,a in self.fork.assignments.items()},
            'llama_version':'version fixture','temperature':.25,'attempt_limit':3,'max_tokens':256,
            'context_tokens':16384,'engine_sha256':'2'*64,'runner_sha256':'3'*64,
            'transport_source_sha256':'4'*64,'scenario_file_sha256':'5'*64}
        self.before={'engine.py':'8'*64,'live.py':'3'*64,'../match.py':'4'*64}
        sources={**self.before,'engine.py':'2'*64,'timed_fork_native.py':'0'*64}
        self.parent={'evidence':'studio-real-clock','host':'reference-host.local',
            'runtime_pins':{'local':self.local,'sources':self.before}}
        self.pin={'profile':native.PROFILE,'ancestry_sha256':engine.digest(self.fork.manifest),
            'scenario_sha256':'1'*64,'local':deepcopy(self.local),'sources':sources,
            'llama_binary_sha256':'9'*64,'source_changes':native.source_delta(self.before,sources),
            'era':'inherited-parent-semantics-verified/new-run-code-era'}

    def test_offline_pin_rejects_weights_seed_spend_hosted_fake_parent_and_version_drift(self):
        with patch.object(native,'parent_clock',return_value=self.parent):
            self.assertTrue(native.verify_pins(self.fork,self.pin))
            for key in ('id','name','seed_base','weights_sha256'):
                forged=deepcopy(self.pin);forged['local']['assignments']['a'][key]='changed'
                with self.assertRaisesRegex(ValueError,'differ from parent'):
                    native.verify_pins(self.fork,forged)
            for key in ('llama_version','api_spend_usd','backend'):
                forged=deepcopy(self.pin);forged['local'][key]='changed'
                with self.assertRaisesRegex(ValueError,'differ from parent'):
                    native.verify_pins(self.fork,forged)
            self.fork.assignments['a']['mode']='hosted'
            with self.assertRaisesRegex(ValueError,'exact supported parent local assignments'):
                native.verify_pins(self.fork,self.pin)
            self.fork.assignments['a']['mode']='local'
            self.parent['evidence']='synthetic'
            with self.assertRaisesRegex(ValueError,'exact sealed real Studio parent'):
                native.verify_pins(self.fork,self.pin)

    def test_label_source_and_ancestry_drift_rejected(self):
        with patch.object(native,'parent_clock',return_value=self.parent):
            for field,value in [('era','identical-runtime'),('source_changes',{}),('scenario_sha256','a'*64)]:
                forged={**self.pin,field:value}
                with self.assertRaises(ValueError):native.verify_pins(self.fork,forged)

    def test_schedule_restricts_live_launch(self):
        for size,cad in [(30,15),(181,60),(120,20)]:
            self.fork.schedule=Schedule(size*S,cad*S,5*S)
            with self.assertRaisesRegex(ValueError,'60–180 seconds'):
                native.assignments(self.fork)

    def test_observed_start_fails_closed_before_servers_on_bad_pin_and_unmatched_resume(self):
        with TemporaryDirectory() as d:
            root=Path(d);timed_match.write(root/native.PIN,self.pin)
            # The project lock is taken beside ROOT; point ROOT into this temporary folder so no lock is left in the checkout.
            with patch.object(native,'_studio'),patch.object(native.forkio,'open_context',return_value=self.fork), \
                 patch.object(timed_match,'ROOT',root/'mock-src'), \
                 patch.object(native,'_collect',return_value={}),patch.object(native.live,'server') as model:
                with self.assertRaisesRegex(ValueError,'drifted'):
                    native.start(root)
                with self.assertRaisesRegex(ValueError,'existing launch journal'):
                    native.start(root,resume=True)
                timed_match.write(root/'journal.json',{'guard':{'source':{}}})
                with patch.object(native,'_collect',return_value=self.pin):
                    with self.assertRaisesRegex(ValueError,'resume journal'):
                        native.start(root,resume=True)
                model.assert_not_called()

    def test_suffix_seed_and_interface_cannot_be_inherited_or_mocked(self):
        obs={'some':'input'}
        a=self.fork.assignments['a']
        prompt='canonical child turn 3'
        controls={'some':'grammar'}
        attempt={'input':prompt,'prompt':prompt,'model':a['label'],'seed':a['seed_base']+34,
                 'interface_sha256':engine.digest(controls),'rendered_prompt':'native rendered','timings':{},
                 'output':'model data'}
        row={'decisions':{'a':{'source':'model','attempts':[attempt]}},'observations':{'a':obs}}
        child={'turns':[{}, {}, row]}
        with patch.object(native.engine,'prompt',return_value=prompt), \
             patch.object(native.live,'inference_controls',return_value=controls):
            self.assertTrue(native.verify_native_attempts(self.fork,child))
            for key,value in [('seed',a['seed_base']),('input','parent future'),('transport','fixture')]:
                altered=deepcopy(child);altered['turns'][2]['decisions']['a']['attempts'][0][key]=value
                with self.assertRaisesRegex(ValueError,'Accepted native trace'):
                    native.verify_native_attempts(self.fork,altered)
