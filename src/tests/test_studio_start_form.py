"""The editor has form fields for starting stocks, town names, credit freezes and price floors."""
from pathlib import Path
import unittest

import engine
import studio_scenario

ROOT = Path(engine.ROOT)
PAGE = (ROOT / 'scenario-studio.html').read_text()
IDS = ['founding-workers', 'founding-food', 'founding-timber', 'founding-capacity',
       'name-a', 'name-b', 'name-c', 'name-d', 'credit-freezes', 'price-floors', 'apply-starts']


def neutral():
    return engine.scenario_state(engine.load_config(ROOT / 'scenario-timed-neutral.json'))


class EditorStartForm(unittest.TestCase):
    def test_the_page_has_each_field_once_and_keeps_unapplied_text(self):
        for name in IDS:
            with self.subTest(name):
                self.assertEqual(PAGE.count(f'id="{name}"'), 1)
        for needle in ("fields:Object.fromEntries(TEXT_FIELDS.map(k=>[k,$(k).value]))",
                       "for(const k of TEXT_FIELDS)$(k).addEventListener('input',()=>{mark();preserve()});",
                       "$('apply-starts').onclick=fields;",
                       "$('credit-freezes').disabled=!p.scenario.finance;",
                       "$('price-floors').disabled=!p.scenario.market;",
                       "else delete d.price_shocks;"):
            self.assertEqual(PAGE.count(needle), 1, needle)

    def test_the_values_the_form_sends_pass_the_engine_and_round_trip(self):
        base = neutral()
        edit = {**base, 'founding': {'workers': 14, 'food': 30, 'timber': 8, 'capacity': 42},
                'names': {**base['names'], 'b': 'Harrowgate'},
                'credit_freeze_turns': [40, 7, 19],
                'price_shocks': [{'turn': 40, 'min_price': 7}, {'turn': 16, 'min_price': 5}]}
        out = studio_scenario.preview(edit)['scenario']
        self.assertEqual(out['founding'], edit['founding'])
        self.assertEqual(out['names']['b'], 'Harrowgate')
        self.assertEqual(out['credit_freeze_turns'], [7, 19, 40])
        self.assertEqual(out['price_shocks'], [{'turn': 16, 'min_price': 5}, {'turn': 40, 'min_price': 7}])
        self.assertEqual(studio_scenario.preview(out)['scenario'], out)
        changed = {'founding', 'names', 'credit_freeze_turns', 'price_shocks'}
        self.assertEqual({k: v for k, v in out.items() if k not in changed},
                         {k: v for k, v in base.items() if k not in changed})

    def test_an_empty_price_floor_box_removes_the_field(self):
        base = neutral()
        self.assertIn('price_shocks', base)
        out = studio_scenario.preview({k: v for k, v in base.items() if k != 'price_shocks'})['scenario']
        self.assertNotIn('price_shocks', out)

    def test_wrong_values_reach_the_editor_as_the_engine_words_them(self):
        base = neutral()
        plain = engine.scenario_state(engine.load_config(ROOT / 'scenario.json'))
        self.assertFalse(plain.get('market') or plain.get('finance'))
        cases = (
            ({**base, 'founding': {**base['founding'], 'workers': 3}}, 'Invalid founding stocks or worker count'),
            ({**base, 'founding': {**base['founding'], 'food': 99}}, 'Invalid founding stocks or worker count'),
            ({**base, 'founding': {**base['founding'], 'timber': None}}, 'Invalid founding stocks or worker count'),
            ({**base, 'names': {**base['names'], 'c': base['names']['b']}}, 'Use four different, short seat names'),
            ({**base, 'names': {**base['names'], 'c': ''}}, 'Use four different, short seat names'),
            ({**base, 'names': {**base['names'], 'c': 'x' * 49}}, 'Use four different, short seat names'),
            ({**base, 'credit_freeze_turns': [6, 6]}, 'Credit freeze turns must be distinct and in range'),
            ({**base, 'credit_freeze_turns': [base['turns'] + 1]}, 'Credit freeze turns must be distinct and in range'),
            ({**base, 'price_shocks': [{'turn': 16, 'min_price': 9}]}, 'minimum nominal price 2–8'),
            ({**base, 'price_shocks': [{'turn': 16, 'min_price': None}]}, 'minimum nominal price 2–8'),
            ({**base, 'price_shocks': [{'turn': None, 'min_price': 5}]}, 'minimum nominal price 2–8'),
            ({**plain, 'price_shocks': [{'turn': 3, 'min_price': 4}]}, 'Price shocks need the fictional exchange'),
            ({**plain, 'credit_freeze_turns': [3]}, 'Credit freeze turns require finance rules'),
        )
        for draft, message in cases:
            with self.subTest(message=message, draft={k: draft[k] for k in ('founding', 'names')}):
                with self.assertRaises(ValueError) as editor:
                    studio_scenario.preview(draft)
                with self.assertRaises(ValueError) as runner:
                    engine.prepare(draft)
                self.assertEqual(str(editor.exception), str(runner.exception))
                self.assertIn(message, str(editor.exception))


if __name__ == '__main__':
    unittest.main()
