"""The editor has form fields for the rule profile: starting food policy, reserve floor and technology costs."""
from pathlib import Path
import re
import unittest

import engine
import society
import studio_scenario

ROOT = Path(engine.ROOT)
PAGE = (ROOT / 'scenario-studio.html').read_text()


def neutral():
    return engine.scenario_state(engine.load_config(ROOT / 'scenario-timed-neutral.json'))


class EditorRuleProfileForm(unittest.TestCase):
    def test_the_page_offers_exactly_the_engines_policies_and_technologies(self):
        select = PAGE.split('id="profile-policy"')[1].split('</select>')[0]
        self.assertEqual(re.findall(r'<option value="([^"]*)">', select), ['', *society.POLICIES])
        for tech in society.STUDIES:
            for cost in ('timber', 'effort', 'turns', 'bonus'):
                with self.subTest(tech=tech, cost=cost):
                    self.assertEqual(PAGE.count(f'id="tech-{tech}-{cost}"'), 1)
        self.assertEqual(PAGE.count("const TECHS=['soil_study','learning_house'],TECH_COSTS=['timber','effort','turns','bonus']"), 1)
        self.assertEqual(sorted(society.STUDIES), ['learning_house', 'soil_study'])
        self.assertEqual(PAGE.count('id="profile-reserve"'), 1)
        self.assertEqual(PAGE.count("$('apply-profile-fields').onclick=fields;"), 1)
        self.assertEqual(PAGE.count("if(Object.keys(rules).length||'rule_profile' in d)d.rule_profile=rules;"), 1)
        # The help text quotes the engine's own costs.
        self.assertEqual({k: society.STUDIES['soil_study'][k] for k in ('timber', 'effort', 'turns')}, {'timber': 4, 'effort': 2, 'turns': 2})
        self.assertEqual({k: society.STUDIES['learning_house'][k] for k in ('timber', 'effort', 'turns')}, {'timber': 5, 'effort': 2, 'turns': 3})
        self.assertIn('Soil study normally costs 4 timber, 2 effort and 2 turns; the learning house 5 timber, 2 effort and 3 turns.', PAGE)

    def test_the_values_the_form_sends_pass_the_engine_and_round_trip(self):
        base = neutral()
        self.assertEqual(base['rule_profile'], {'initial_policy': 'balanced', 'reserve_floor': 8,
                                                'technologies': {'learning_house': {'effort': 2, 'timber': 5, 'turns': 3}}})
        profile = {'initial_policy': 'reserve_first', 'reserve_floor': 12,
                   'technologies': {'soil_study': {'timber': 6, 'bonus': 3}, 'learning_house': {'effort': 3, 'timber': 5, 'turns': 4}}}
        out = studio_scenario.preview({**base, 'rule_profile': profile})['scenario']
        self.assertEqual(out['rule_profile'], profile)
        self.assertEqual(studio_scenario.preview(out)['scenario'], out)
        self.assertEqual({k: v for k, v in out.items() if k != 'rule_profile'}, {k: v for k, v in base.items() if k != 'rule_profile'})
        emptied = studio_scenario.preview({**base, 'rule_profile': {}})['scenario']
        self.assertEqual(emptied['rule_profile'], {})

    def test_wrong_values_reach_the_editor_as_the_engine_words_them(self):
        base = neutral()
        plain = engine.scenario_state(engine.load_config(ROOT / 'scenario.json'))
        self.assertFalse(plain.get('society'))
        cases = (
            ({**base, 'rule_profile': {'reserve_floor': 31}}, 'Reserve floor must be an integer from 0 to 30'),
            ({**base, 'rule_profile': {'reserve_floor': 2.5}}, 'Reserve floor must be an integer from 0 to 30'),
            ({**base, 'rule_profile': {'initial_policy': 'hoard'}}, 'Unknown initial distribution policy'),
            ({**base, 'rule_profile': {'technologies': {'soil_study': {'turns': 21}}}}, 'Invalid turns for soil_study'),
            ({**base, 'rule_profile': {'technologies': {'learning_house': {'effort': 0}}}}, 'Invalid effort for learning_house'),
            ({**base, 'rule_profile': {'technologies': {'soil_study': {'bonus': None}}}}, 'Invalid bonus for soil_study'),
            ({**plain, 'rule_profile': {'reserve_floor': 5}}, 'Rule profile needs household rules'),
        )
        for draft, message in cases:
            with self.subTest(message=message):
                with self.assertRaises(ValueError) as editor:
                    studio_scenario.preview(draft)
                with self.assertRaises(ValueError) as runner:
                    engine.prepare(draft)
                self.assertEqual(str(editor.exception), str(runner.exception))
                self.assertIn(message, str(editor.exception))

    def test_a_technology_can_need_the_other_first_but_not_both_ways(self):
        for tech, other in (('soil_study', 'learning_house'), ('learning_house', 'soil_study')):
            select = PAGE.split(f'id="tech-{tech}-requires"')[1].split('</select>')[0]
            self.assertEqual(re.findall(r'<option value="([^"]*)">', select), ['', other])
        self.assertEqual(PAGE.count("if(first)v.requires=[first];else if(!(Array.isArray(v.requires)&&!v.requires.length))delete v.requires;"), 1)
        self.assertEqual(PAGE.count("TECH_IDS=TECHS.flatMap(t=>[...TECH_COSTS,'requires'].map(k=>'tech-'+t+'-'+k));"), 1)
        base = neutral()
        one = {**base['rule_profile'], 'technologies': {'learning_house': {'requires': ['soil_study']}}}
        self.assertEqual(studio_scenario.preview({**base, 'rule_profile': one})['scenario']['rule_profile']['technologies'],
                         {'learning_house': {'requires': ['soil_study']}})
        empty = {**base['rule_profile'], 'technologies': {'soil_study': {'requires': []}}}
        self.assertEqual(studio_scenario.preview({**base, 'rule_profile': empty})['scenario']['rule_profile']['technologies'],
                         {'soil_study': {'requires': []}})
        both = {'technologies': {'soil_study': {'requires': ['learning_house']}, 'learning_house': {'requires': ['soil_study']}}}
        with self.assertRaisesRegex(ValueError, 'Technology prerequisites must not cycle'):
            studio_scenario.preview({**base, 'rule_profile': both})
        with self.assertRaisesRegex(ValueError, 'Technology prerequisite must be the other recorded technology or empty'):
            studio_scenario.preview({**base, 'rule_profile': {'technologies': {'soil_study': {'requires': ['soil_study']}}}})


if __name__ == '__main__':
    unittest.main()
