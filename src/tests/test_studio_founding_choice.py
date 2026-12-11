"""The Studio editor accepts founding-choice scenarios, shows their sites, and keeps them out of timed matches."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import engine
import founding_choice
import studio_scenario

ROOT = Path(engine.ROOT)
CHOICE = sorted(p.name for p in ROOT.glob('scenario*.json') if 'founding_choice' in engine.load_config(p))


def page_text():
    return (ROOT / 'scenario-studio.html').read_text()


def draft(name):
    return engine.scenario_state(engine.load_config(ROOT / name))


class EditorFoundingChoice(unittest.TestCase):
    def test_every_shipped_scenario_opens_in_the_editor(self):
        names = sorted(p.name for p in ROOT.glob('scenario*.json'))
        self.assertGreaterEqual(len(names), 27)
        self.assertEqual(len(CHOICE), 7)
        for name in names:
            with self.subTest(name):
                self.assertEqual(studio_scenario.preview(draft(name))['scenario'], draft(name))

    def test_the_map_gets_arrival_points_and_the_candidate_sites(self):
        for name in CHOICE:
            with self.subTest(name):
                stored = engine.load_config(ROOT / name)['founding_choice']
                out = studio_scenario.preview(draft(name))
                self.assertEqual(out['foundings'], {s: founding_choice.arrival(s) for s in engine.SEATS})
                self.assertEqual(out['founding_choice'], {'candidate_set': stored['candidate_set'],
                                                          'candidates': stored['candidates'],
                                                          'rounds': stored['rounds']})
                tiles = {t['id'] for t in out['tiles']}
                self.assertTrue(set(out['founding_choice']['candidates']) <= tiles)
        sizes = {n: len(studio_scenario.preview(draft(n))['founding_choice']['candidates']) for n in CHOICE}
        self.assertEqual(sizes['scenario-study-founding-choice-symmetric.json'], 8)
        self.assertEqual(sizes['scenario-study-founding-choice-asymmetric.json'], 5)

    def test_scenarios_without_the_field_preview_as_before(self):
        fixed = [n for n in studio_scenario.BASE_SCENARIOS if n not in CHOICE]
        self.assertEqual(len(fixed), 9)     # three of the twelve bases let towns choose
        for name in fixed:
            with self.subTest(name):
                cfg = engine.load_config(ROOT / name)
                out = studio_scenario.preview(draft(name))
                self.assertNotIn('founding_choice', out)
                self.assertEqual(out['foundings'], engine.founding_sites(cfg))
                self.assertEqual(set(out), {'scenario', 'foundings', 'tiles', 'width', 'height'})

    def test_an_edit_goes_through_the_engine_and_round_trips(self):
        d = draft('scenario-study-founding-choice-asymmetric.json')
        d['founding_choice'] = {**d['founding_choice'], 'rounds': 2, 'candidate_order': 'seeded'}
        out = studio_scenario.preview(d)
        self.assertEqual(out['founding_choice']['rounds'], 2)
        self.assertEqual(out['scenario']['founding_choice']['candidate_order'], 'seeded')
        self.assertEqual(studio_scenario.preview(out['scenario'])['scenario'], out['scenario'])

    def test_fixed_seat_starts_are_refused_with_the_engine_reason(self):
        d = draft('scenario-study-founding-choice-symmetric.json')
        d['founding_positions'] = {s: founding_choice.arrival(s) for s in engine.SEATS}
        with self.assertRaisesRegex(ValueError, 'cannot be combined with founding_positions'):
            studio_scenario.preview(d)

    def test_a_bad_candidate_list_is_refused_like_the_runner_refuses_it(self):
        d = draft('scenario-study-founding-choice-asymmetric.json')
        d['founding_choice'] = {**d['founding_choice'], 'candidates': d['founding_choice']['candidates'][:2]}
        with self.assertRaises(ValueError) as editor:
            studio_scenario.preview(d)
        with self.assertRaises(ValueError) as runner:
            engine.prepare(d)
        self.assertEqual(str(editor.exception), str(runner.exception))

    def test_it_cannot_be_registered_for_a_timed_match(self):
        for name in CHOICE:
            with self.subTest(name), TemporaryDirectory() as folder:
                with self.assertRaisesRegex(ValueError, 'timed matches do not run the founding rounds'):
                    studio_scenario.register(folder, draft(name))
                self.assertEqual(list(Path(folder).iterdir()), [])

    def test_every_base_in_the_page_loads_and_the_page_lists_exactly_the_bases(self):
        import re
        options = re.findall(r'<option value="(scenario[^"]*\.json)">', page_text().split('id="base"')[1].split('</select>')[0])
        self.assertEqual(options[0], studio_scenario.BASE_SCENARIOS[0])
        self.assertEqual(sorted(options), sorted(studio_scenario.BASE_SCENARIOS))
        self.assertEqual(len(options), 12)
        for name in studio_scenario.BASE_SCENARIOS:
            with self.subTest(name):
                out = studio_scenario.starter(ROOT, name)
                self.assertEqual(out['scenario'], draft(name))
                self.assertEqual('founding_choice' in out, name in CHOICE)
        with self.assertRaisesRegex(ValueError, 'Choose a listed base scenario'):
            studio_scenario.starter(ROOT, 'scenario-full-smoke.json')

    def test_candidate_edits_from_the_map_brush_go_through_the_engine(self):
        base = draft('scenario-study-founding-choice-symmetric.json')
        sites = base['founding_choice']['candidates']
        self.assertEqual(len(sites), 8)
        fewer = {**base, 'founding_choice': {**base['founding_choice'], 'candidate_set': 'listed', 'candidates': sites[1:]}}
        out = studio_scenario.preview(fewer)
        self.assertEqual(out['founding_choice']['candidate_set'], 'listed')
        self.assertEqual(out['founding_choice']['candidates'], sites[1:])
        self.assertEqual(out['scenario']['founding_choice']['rounds'], base['founding_choice']['rounds'])
        back = {**base, 'founding_choice': {**out['scenario']['founding_choice'], 'candidates': sorted(sites)}}
        self.assertEqual(studio_scenario.preview(back)['founding_choice']['candidates'], sorted(sites))
        x, y = (int(n) for n in sites[0].split('-')[1:])
        near = f't-{x + 1:02d}-{y:02d}'
        cases = (({'candidates': sorted(sites + [near])}, r'closer than 5 tiles|must be interior plains'),
                 ({'candidates': sorted(sites[1:] + ['t-00-00'])}, 'must be interior plains'),
                 ({'candidates': sites[:3]}, 'must list 4-16 distinct tile IDs'))
        for change, message in cases:
            with self.subTest(message=message):
                bad = {**base, 'founding_choice': {**base['founding_choice'], 'candidate_set': 'listed', **change}}
                with self.assertRaisesRegex(ValueError, message) as editor:
                    studio_scenario.preview(bad)
                with self.assertRaises(ValueError) as runner:
                    engine.prepare(bad)
                self.assertEqual(str(editor.exception), str(runner.exception))

    def test_the_switch_in_the_form_sends_the_shape_the_engine_expects(self):
        base = draft('scenario-full-sandbox.json')
        self.assertNotIn('founding_choice', base)
        out = studio_scenario.preview({**base, 'founding_choice': {'version': 1}})
        self.assertEqual(out['founding_choice']['candidate_set'], 'default')
        self.assertEqual(len(out['founding_choice']['candidates']), 8)
        neutral = draft('scenario-timed-neutral.json')
        with self.assertRaisesRegex(ValueError, 'founding_choice cannot be combined with economic_play'):
            studio_scenario.preview({**neutral, 'founding_choice': {'version': 1}})
        page = page_text()
        for needle in ("if(!$(k).checked){delete d[k];continue;}", "const choice={...(d[k]||{version:1})};",
                       "d.founding_choice={...d.founding_choice,candidate_set:'listed',candidates:[...sites].sort()};validate(d,tile);return;",
                       '<option value="candidate">Founding candidate site (add or remove)</option>'):
            self.assertEqual(page.count(needle), 1, needle)

    def test_the_page_marks_candidates_and_blocks_what_cannot_work(self):
        page = (ROOT / 'scenario-studio.html').read_text()
        for needle in ("b.dataset.candidate='1'", '#map button[data-candidate]', 'id="choice-note"',
                       "!!p.scenario.lineage||!!p.scenario.founding_choice",
                       "includes(mode)&&valid.founding_choice"):
            self.assertEqual(page.count(needle), 1, needle)

    def test_rounds_listing_order_and_text_limits_have_controls_that_send_what_the_engine_accepts(self):
        import founding_choice
        page = (ROOT / 'scenario-studio.html').read_text()
        for needle in ("roundsInput.id='choice-rounds';roundsInput.type='number';roundsInput.min=1;roundsInput.max=4;",
                       "for(const [value,text] of [['nearest','nearest first'],['seeded','in a seeded order']])",
                       "founding_text_limits:['founding_choice','text_limits']",
                       "if(roundsInput.value.trim())choice.rounds=Number(roundsInput.value);else delete choice.rounds;",
                       "if(orderSelect.value==='seeded')choice.candidate_order='seeded';else delete choice.candidate_order;",
                       "if(section==='founding_choice'&&!$('founding_choice').checked)continue;",
                       "const SETTING_VALUES=['choice-surface-version','town-service-faults','mail-window','choice-rounds','choice-order'];",
                       "roundsLabel.textContent='Founding rounds (blank = 3) ';"):
            self.assertEqual(page.count(needle), 1, needle)
        self.assertEqual((founding_choice.DEFAULT_ROUNDS, founding_choice.MAX_ROUNDS), (3, 4))
        self.assertEqual(founding_choice.ORDERS_OF_LISTING, ('nearest', 'seeded'))
        base = engine.scenario_state(engine.load_config(ROOT / 'scenario-study-founding-choice-symmetric.json'))
        sent = {**base, 'founding_choice': {**base['founding_choice'], 'rounds': 2, 'candidate_order': 'seeded', 'text_limits': False}}
        out = studio_scenario.preview(sent)['scenario']['founding_choice']
        self.assertEqual((out['rounds'], out.get('candidate_order'), 'text_limits' in out), (2, 'seeded', False))
        blank = {k: v for k, v in base['founding_choice'].items() if k not in ('rounds', 'candidate_order', 'text_limits')}
        out = studio_scenario.preview({**base, 'founding_choice': blank})['scenario']['founding_choice']
        self.assertEqual((out['rounds'], 'candidate_order' in out, 'text_limits' in out), (3, False, False))
        for change, message in (({'rounds': 5}, 'rounds must be an integer from 1 to 4'), ({'rounds': 0}, 'rounds must be an integer from 1 to 4'),
                                ({'rounds': 2.5}, 'rounds must be an integer from 1 to 4'), ({'candidate_order': 'random'}, 'candidate_order must be nearest or seeded')):
            with self.subTest(change=change):
                with self.assertRaisesRegex(ValueError, message):
                    studio_scenario.preview({**base, 'founding_choice': {**base['founding_choice'], **change}})


if __name__ == '__main__':
    unittest.main()
