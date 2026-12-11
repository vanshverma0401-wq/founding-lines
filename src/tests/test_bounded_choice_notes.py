import unittest

import engine
from orders import model_grammar
from trade_value_fixture import candidates


class BoundedChoiceNotes(unittest.TestCase):
    def setUp(self):
        c,_,_=candidates()[0]
        raw=engine.scenario_state(c)
        self.old=engine.prepare({**raw,'choice_text_v2':True})
        self.new=engine.prepare({**raw,'choice_text_v2':True,'bounded_choice_notes':True})

    def test_opt_in_changes_notes_not_choices_or_allocation_grammar(self):
        def opening(c):
            o=engine.observe(c,engine.start(c),'c',0)
            return o,model_grammar(o,engine.allowed_orders(o))
        o,a=opening(self.old)
        n,b=opening(self.new)
        self.assertEqual(o['targets'],n['targets'])
        self.assertTrue(all(x in b.splitlines() for x in a.splitlines()[1:]))
        self.assertIn('note-priority',b.splitlines()[0])
        self.assertIn('note-statement',b.splitlines()[0])
        self.assertNotIn('note-priority',a)
        self.assertIn(r'note-priority ::= "\"" notecp{0,512} "\""',b)
        self.assertIn(r'notecp ::= ([^"\\\x00-\x1F]',b)
        self.assertEqual(engine.scenario_state(self.new)['bounded_choice_notes'],True)

    def test_optional_empty_notes_and_exact_validator_boundary(self):
        o=engine.observe(self.new,engine.start(self.new),'c',0)
        raw={'order':'none','target':'','farm':0,'wood':o['own']['workers'],
             'effort':0,'priority':'','statement':'ok'}
        self.assertEqual(engine.validate(raw,o),raw)
        raw['priority']='é'*512
        self.assertEqual(engine.validate(raw,o),raw)
        raw['priority']+='é'
        with self.assertRaisesRegex(ValueError,'Invalid priority'):
            engine.validate(raw,o)

    def test_profile_rejects_missing_optional_note_policy(self):
        raw=engine.scenario_state(self.new);raw.pop('choice_text_v2')
        with self.assertRaisesRegex(ValueError,'requires optional'):
            engine.prepare(raw)
