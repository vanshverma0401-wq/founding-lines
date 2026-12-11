import json
import time
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

import engine
import live
from orders import model_grammar

ROOT=Path(__file__).resolve().parents[1]

class ChoiceText(TestCase):
    def setUp(self):
        self.legacy=engine.load_config(ROOT/'scenario-full-scope-candidate.json')
        self.updated=engine.load_config(ROOT/'scenario-full-scope-development.json')

    def obs(self, c):
        return engine.observe(c,engine.start(c),'a',0)

    def test_does_not_reject_legal_action_due_to_old_note_limit(self):
        obs = self.obs(self.updated)
        chosen = {**engine.fallback(obs),'priority':'x'*257,'statement':''}
        self.assertEqual(engine.validate(chosen,obs), chosen)
        with self.assertRaisesRegex(ValueError,'Invalid priority field'):
            engine.validate(chosen,self.obs(self.legacy))
        self.assertIn('can each be empty',engine.prompt(obs))
        self.assertEqual(engine.action_schema(obs)['properties']['priority']['maxLength'],512)
        self.assertEqual(engine.action_schema(obs)['properties']['statement']['minLength'],0)

    def test_optional_notes_never_bypass_action_validation(self):
        obs=self.obs(self.updated)
        chosen={**engine.fallback(obs),'priority':'','statement':''}
        self.assertEqual(engine.validate(chosen,obs),chosen)
        for patch,msg in [({'priority':'x'*513},'Invalid priority field'),
                          ({'farm':-1},'Allocate exactly'),({'order':'unlisted'},'Order must')]:
            with self.assertRaisesRegex(ValueError,msg):
                engine.validate({**chosen,**patch},obs)
        self.assertNotIn('choice_text_v2',self.obs(self.legacy))

    def test_stated_notes_are_preserved_in_replay_without_affecting_the_world(self):
        obs=self.obs(self.updated)
        world=engine.start(self.updated)
        actions={s:engine.fallback(engine.observe(self.updated,world,s,0)) for s in engine.SEATS}
        same={**actions,'a':{**actions['a'],'priority':'x'*257,'statement':''}}
        def recorded(choices):
            return engine.record(self.updated,world,{s:{'source':'scripted','action':a}
                                 for s,a in choices.items()},0)
        r0,r1=recorded(actions),recorded(same)
        self.assertEqual((r0['after'],r0['events']),(r1['after'],r1['events']))
        replay=engine.make_replay(self.updated,{s:'authored fixture' for s in engine.SEATS},[r1],'scripted')
        self.assertTrue(engine.verify(replay))
        self.assertEqual(replay['turns'][0]['decisions']['a']['action']['priority'],'x'*257)
        self.assertEqual(engine.validate(same['a'],obs)['priority'],'x'*257)

    def test_local_adapter_no_retry_for_volunteered_long_note(self):
        obs=self.obs(self.updated)
        chosen={**engine.fallback(obs),'priority':'x'*257,'statement':''}
        with patch('live.fetch', side_effect=[{'prompt':'fixture'},{'content':json.dumps(chosen)}]) as provider:
            d=live.choose('unused','fake-local',42,obs,time.monotonic()+10)
        self.assertEqual(provider.call_count,2)
        self.assertEqual(d['source'],'model')
        self.assertEqual(len(d['attempts']),1)
        self.assertEqual(d['raw_action'],chosen)

    def test_native_grammar_aligns_with_optional_public_notes(self):
        c0,c1=self.obs(self.legacy),self.obs(self.updated)
        grammar=lambda o:next(x for x in model_grammar(o,engine.allowed_orders(o)).splitlines() if x.startswith('jstr ::='))
        self.assertIn('))+',grammar(c0))
        self.assertIn('))*',grammar(c1))
        self.assertEqual(grammar(c0).replace('))+','))*'),grammar(c1))

    def test_invalid_profile_does_not_silently_enable(self):
        data=json.loads((ROOT/'scenario-full-scope-development.json').read_text())
        with self.assertRaisesRegex(ValueError,'choice_text_v2 must be a boolean'):
            engine.prepare(dict(data,choice_text_v2=1))
