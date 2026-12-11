import json
from pathlib import Path
import tempfile
from unittest import TestCase
import engine, relay, seat_plan

PLAN={'schema_version':1,'seats':{s:{'mode':'manual','provider':'ChatGPT' if s in ('a','d') else 'Claude',
          'model':'MOCK RESPONSE ONLY'} for s in engine.SEATS}}

class CredentialFreeSetup(TestCase):
    def test_validated_exact_labels_no_provider_or_secrets(self):
        raw={'schema_version':1,'seats':{**PLAN['seats'],'c':{'mode':'local','model':'llama3.2'}}}
        self.assertEqual(seat_plan.normalize(raw)['seats']['a']['provider'],'ChatGPT')
        self.assertEqual(seat_plan.labels(raw)['c'],'Llama 3.2 3B Instruct')
        raw['seats']['a']['api_key']='not allowed'
        with self.assertRaises(ValueError):seat_plan.normalize(raw)

    def test_relay_waits_for_all_four_pastes_checks_observation_and_replay(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);sc=root/'sc.json';plan=root/'assign.json';run=root/'run'
            configuration=engine.scenario_state(engine.load_config())
            configuration.update(extended=True,turns=2,drought_turns=[2])
            plan.write_text(json.dumps(PLAN));sc.write_text(json.dumps(configuration))
            a,c,j=relay.new(run,sc,plan)
            folder=relay.prepare(run,a,c,j)
            with self.assertRaisesRegex(ValueError,'Missing'):
                relay.commit(run,a,c,j)
            self.assertFalse((run/'replay.json').exists())
            (folder/'a-response.json').write_text('not a model response')
            with self.assertRaisesRegex(ValueError,'not accepted'):
                relay.commit(run,a,c,j)
            self.assertEqual(json.loads((run/'journal.json').read_text())['records'],[])
            for s in engine.SEATS:
                data=dict(order='none',target='',farm=8,wood=4,effort=0,priority='Manual mock',statement='Authored only for replay plumbing.')
                text=json.dumps(data)
                (folder/f'{s}-response.json').write_text(('```json\n'+text+'\n```') if s=='a' else text)
            self.assertEqual(relay.commit(run,a,c,j),1)
            r=json.loads((run/'replay.json').read_text())
            self.assertFalse(r['complete'])
            self.assertTrue(engine.verify(r))
            self.assertEqual(r['mode'],'manual-relay')
            self.assertEqual(r['turns'][0]['decisions']['a']['source'],'manual-external')
            self.assertEqual(len(r['turns'][0]['decisions']['a']['attempts']),2)
            self.assertEqual(r['turns'][0]['decisions']['a']['attempts'][-1]['input'],(folder/'a-prompt.txt').read_text())
            r['turns'][0]['decisions']['b']['assignment']['provider']='ChatGPT'
            r['replay_sha256']=engine.digest({k:v for k,v in r.items() if k!='replay_sha256'})
            with self.assertRaisesRegex(ValueError,'missing its assignment'):
                engine.verify(r)
