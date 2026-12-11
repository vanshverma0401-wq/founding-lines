"""The editor's settings form offers the newer opt-in rules, with the values the engine expects."""
from pathlib import Path
import re
import unittest

import engine
import studio_scenario

ROOT = Path(engine.ROOT)
PAGE = (ROOT / 'scenario-studio.html').read_text()
NEW = {'household_levy': True, 'energy_sources': True, 'season_food_facts': True,
       'claim_cost_records': True, 'event_privacy': 1, 'mail_window': 8}


def form_switches():
    body = re.search(r"const profiles=\{(.*?)\};", PAGE).group(1)
    return re.findall(r"(?:^|,)(\w+):'", body)


def nested_sections():
    body = re.search(r"const nestedProfiles=\{(.*?)\};", PAGE, re.S).group(1)
    return dict(re.findall(r"(\w+):\['(\w+)','\w+'\]", body))


def sandbox():
    return engine.scenario_state(engine.load_config(ROOT / 'scenario-full-sandbox.json'))


class EditorNewerRules(unittest.TestCase):
    def test_every_form_switch_is_a_field_the_engine_knows(self):
        keys, nested = form_switches(), nested_sections()
        self.assertEqual(len(keys), len(set(keys)))
        self.assertEqual(len(keys), 42)
        self.assertEqual(len(nested), 6)
        self.assertEqual(nested['founding_text_limits'], 'founding_choice')
        for key in keys:
            with self.subTest(key):
                self.assertIn(nested.get(key, key), engine.SCENARIO_FIELDS)

    def test_the_form_offers_each_newer_rule_once(self):
        keys = form_switches()
        for key in NEW:
            with self.subTest(key):
                if key == 'mail_window':
                    self.assertNotIn(key, keys)
                    self.assertEqual(PAGE.count("mailInput.id='mail-window'"), 1)
                else:
                    self.assertEqual(keys.count(key), 1)
        # event_privacy is a version number, not a boolean; the mail window is read and written as a number.
        version_one = re.search(r"const versionOne=new Set\(\[(.*?)\]\)", PAGE).group(1)
        self.assertIn("'event_privacy'", version_one)
        for needle in ("mailInput.value=p.scenario.mail_window??''",
                       "if(mailInput.value.trim())d.mail_window=Number(mailInput.value);else delete d.mail_window;",
                       "for(const k of [...Object.keys(profiles),...SETTING_VALUES])$(k).addEventListener('input',changedProfiles);"):
            self.assertEqual(PAGE.count(needle), 1, needle)

    def test_the_values_the_form_sends_pass_the_engine_and_round_trip(self):
        base = sandbox()
        for key in NEW:
            self.assertNotIn(key, base)
        for key, value in NEW.items():
            with self.subTest(key):
                out = studio_scenario.preview({**base, key: value})['scenario']
                self.assertEqual(out[key], value)
                self.assertEqual({k: v for k, v in out.items() if k != key}, base)
                self.assertEqual(studio_scenario.preview(out)['scenario'], out)
        everything = studio_scenario.preview({**base, **NEW})['scenario']
        self.assertEqual({k: everything[k] for k in NEW}, NEW)

    def test_clearing_a_switch_removes_the_field(self):
        full = studio_scenario.preview({**sandbox(), **NEW})['scenario']
        for key in NEW:
            with self.subTest(key):
                out = studio_scenario.preview({k: v for k, v in full.items() if k != key})['scenario']
                self.assertNotIn(key, out)

    def test_wrong_values_and_missing_prerequisites_reach_the_editor_as_the_engine_words_them(self):
        base = sandbox()
        cases = (
            ({**base, 'mail_window': 0}, 'mail_window must be a whole number of rounds from 1 to 100'),
            ({**base, 'mail_window': 101}, 'mail_window must be a whole number of rounds from 1 to 100'),
            ({**base, 'mail_window': 8.5}, 'mail_window must be a whole number of rounds from 1 to 100'),
            ({**base, 'event_privacy': True}, 'Use event_privacy version 1'),
            ({**base, 'event_privacy': 2}, 'Use event_privacy version 1'),
            ({**base, 'household_levy': 1}, 'household_levy must be a boolean'),
            ({**{k: v for k, v in base.items() if k != 'mobility'}, 'household_levy': True},
             'household_levy requires mobility'),
        )
        for draft, message in cases:
            with self.subTest(message=message):
                with self.assertRaises(ValueError) as editor:
                    studio_scenario.preview(draft)
                with self.assertRaises(ValueError) as runner:
                    engine.prepare(draft)
                self.assertEqual(str(editor.exception), str(runner.exception))
                self.assertIn(message, str(editor.exception))


if __name__ == '__main__':
    unittest.main()
