import copy
import unittest
import match_setup as m

class Setup(unittest.TestCase):
    def test_presets(self):
        self.assertEqual([m.preflight(m.initial(i))['windows_upper_bound'] for i in m.DURATIONS],[32,65,98])
        self.assertEqual(m.normalize(m.initial()),m.initial())
    def test_mixed_and_roundtrip(self):
        d=m.initial()
        d['seats']['a']={'mode':'manual','provider':'Claude','model':'Sonnet 4.6','timeout_seconds':45}
        d['seats']['b']={'mode':'hosted','provider':'Gemini','model':'gemini-example-pinned','timeout_seconds':45,
                         'temperature':0.3,'max_output_tokens':1024,'credential_ref':'alias:gemini'}
        self.assertEqual(m.normalize(d),d)
        self.assertFalse(m.preflight(d)['hosted_live_ready'])
    def test_old_plan(self):
        d={'schema_version':1,'seats':{s:{'mode':'local','model':'qwen2.5'} for s in 'abcd'}}
        self.assertEqual(m.normalize(d)['seats']['a']['model'],'qwen2.5')
    def test_no_secrets_urls_or_overclaims(self):
        for key,value in [('model','sk-proj-'+('z'*32)),('credential','example'),('timeout_seconds',54)]:
            d=m.initial()
            d['seats']['a'][key]=value
            with self.assertRaises(ValueError):m.normalize(d)
        d=m.initial(90);d['cadence_seconds']=50
        with self.assertRaises(ValueError):m.normalize(d)
        d=m.initial();d['scenario']='../../etc/shadow'
        with self.assertRaises(ValueError):m.normalize(d)
