"""The four shipped founding-choice study scenarios: what they change and that they play 30 rounds."""
import json
import unittest

import engine as e
import founding_choice as fc
import founding_choice_fixture as F

STUDY = {
    'scenario-study-founding-choice-symmetric.json':
        ('scenario-full-smoke-founding-choice.json', 'symmetric', {'text_limits': True}),
    'scenario-study-founding-choice-symmetric-seeded-order.json':
        ('scenario-full-smoke-founding-choice.json', 'symmetric', {'text_limits': True, 'candidate_order': 'seeded'}),
    'scenario-study-founding-choice-asymmetric.json':
        ('scenario-full-smoke-founding-choice-asymmetric.json', 'asymmetric', {'text_limits': True}),
    'scenario-study-founding-choice-asymmetric-seeded-order.json':
        ('scenario-full-smoke-founding-choice-asymmetric.json', 'asymmetric',
         {'text_limits': True, 'candidate_order': 'seeded'}),
}
HOMES = {s: e.tile_id(*e.HOMES[s]) for s in e.SEATS}


def load(name):
    return json.loads((e.ROOT / name).read_text())


class StudyScenarios(unittest.TestCase):
    def test_each_is_its_studio_played_base_plus_the_switches_and_thirty_rounds(self):
        self.assertEqual(sorted(p.name for p in e.ROOT.glob('scenario-study-founding-choice*.json')), sorted(STUDY))
        titles = set()
        for name, (base_name, label, switches) in STUDY.items():
            base, new = load(base_name), load(name)
            self.assertEqual(set(new), set(base), name)
            self.assertEqual({k for k in base if new[k] != base[k]}, {'title', 'turns', 'founding_choice'}, name)
            self.assertEqual((base['turns'], new['turns'], new['seed']), (8, 30, 448931), name)
            self.assertEqual(new['founding_choice'], {**base['founding_choice'], **switches}, name)
            self.assertIn(label + ' sites', new['title'])
            self.assertEqual('seeded order' in new['title'], 'candidate_order' in switches, name)
            titles.add(new['title'])
            c = e.prepare(new)
            self.assertEqual(e.map_symmetry(c)['candidates']['status'], label, name)
            self.assertEqual(e.prepare(e.scenario_state(c)), c)
        self.assertEqual(len(titles), 4)

    def test_every_seat_is_told_the_limits_and_the_order_it_is_given(self):
        for name, (_, _, switches) in STUDY.items():
            c = e.prepare(load(name))
            for s in e.SEATS:
                o = fc.observe(c, fc.start(c), s)
                text = e.prompt(o)
                self.assertIn('Priority (1 to 100 characters) and statement (1 to 300 characters)', text, name)
                if 'candidate_order' in switches:
                    self.assertIn(fc.SEEDED_SENTENCE, text, name)
                    self.assertNotEqual(o['targets']['found_home'][0], HOMES[s], name)
                else:
                    self.assertIn(fc.NEAREST_SENTENCE, text, name)
                    self.assertEqual(o['targets']['found_home'][0], HOMES[s], name)
                self.assertEqual(e.fallback(o)['target'], HOMES[s], name)

    def test_seeded_order_scenarios_play_thirty_scripted_rounds_and_verify(self):
        for name, (_, label, switches) in STUDY.items():
            if 'candidate_order' not in switches:
                continue
            c = e.prepare(load(name))
            # Seat a moves to the river-side site, the others stay home: the asymmetric outcome the Studio games produced.
            rounds = F.found(c, [{**HOMES, 'a': 't-09-02'}])
            game, rows = F.play(c, rounds)
            self.assertEqual(len(rows), 30, name)
            r = json.loads(json.dumps(e.make_replay(game, F.LABELS, rows, 'scripted')))
            self.assertTrue(e.verify(r), name)
            self.assertEqual((r['complete'], r['map_symmetry']['status'], r['founding']['sites']['a']),
                             (True, 'asymmetric', 't-09-02'), name)


OPTIONAL = {'mail_window': 8, 'household_levy': True, 'energy_sources': True, 'event_privacy': 1,
            'claim_cost_records': True}


class OptionalRulesScenario(unittest.TestCase):
    """scenario-study-optional-rules.json: the symmetric study scenario with every opt-in rule on."""

    def game(self):
        c = e.prepare(load('scenario-study-optional-rules.json'))
        return F.play(c, F.found(c, [HOMES]))

    def test_it_is_the_symmetric_study_scenario_plus_the_five_rules(self):
        base, new = load('scenario-study-founding-choice-symmetric.json'), load('scenario-study-optional-rules.json')
        self.assertEqual({k: new[k] for k in set(new) - set(base)}, OPTIONAL)
        self.assertEqual({k for k in base if new[k] != base[k]}, {'title'})
        self.assertIn('every opt-in rule on', new['title'])
        c = e.prepare(new)
        self.assertEqual({k: c[k] for k in OPTIONAL}, OPTIONAL)
        self.assertEqual(e.prepare(e.scenario_state(c)), c)
        on = [p.name for p in sorted(e.ROOT.glob('scenario*.json'))
              if any(k in json.loads(p.read_text()) for k in OPTIONAL)]
        self.assertEqual(on, ['scenario-study-optional-rules.json'])

    def test_every_seat_is_offered_and_told_the_new_rules(self):
        game, rows = self.game()
        plain_c = e.prepare(load('scenario-study-founding-choice-symmetric.json'))
        plain = F.play(plain_c, F.found(plain_c, [HOMES]), turns=1)[1][0]
        for s in e.SEATS:
            o, before = rows[0]['observations'][s], plain['observations'][s]
            self.assertEqual(set(e.allowed_orders(o)) - set(e.allowed_orders(before)),
                             {'set_household_levy', 'install_water_wheel', 'install_wind_sails', 'set_works_power'})
            text = e.prompt(o)
            for words in ('Household levy: your town may set a levy of 0, 25 or 50 percent',
                          'install_water_wheel fits a listed works beside a river',
                          'A delivered note stays in the sender\'s and the recipient\'s records for 8 rounds'):
                self.assertIn(words, text, s)
                self.assertNotIn(words, e.prompt(before), s)
            # Still inside the 16,384-token context the Studio models run with (about 3.5 characters a token).
            self.assertLess(max(len(e.prompt(t['observations'][s])) for t in rows), 45000)

    def test_thirty_scripted_rounds_verify_with_the_rules_working(self):
        game, rows = self.game()
        self.assertEqual(len(rows), 30)
        r = json.loads(json.dumps(e.make_replay(game, F.LABELS, rows, 'scripted')))
        self.assertTrue(e.verify(r))
        events = [x for t in rows for x in t['events']]
        self.assertEqual([x for x in events if x.get('seat') in e.SEATS and 'private_to' not in x], [])
        self.assertEqual(sum(x['kind'] == 'wind_draw' for x in events), 30)
        self.assertEqual(e.resume(game, rows[:7]), rows[6]['after'])


if __name__ == '__main__':
    unittest.main()
