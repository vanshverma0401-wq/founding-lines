"""Opt-in founding_choice text_limits: the founding prompt states the text limits the engine enforces."""
import copy
import json
import time
import unittest
from unittest.mock import patch

import engine as e
import founding_choice as fc
import founding_choice_fixture as F
import live

OFF = {'version': 1, 'candidates': F.ASYMMETRIC}
ON = {**OFF, 'text_limits': True}
LIMITS = {'priority': {'min': 1, 'max': 100}, 'statement': {'min': 1, 'max': 300}}


def config(choice, **extra):
    return e.prepare(F.scenario(founding_choice=choice, **extra))


def order(target, priority='Water', statement='Near the river.'):
    return {'farm': 0, 'wood': 0, 'effort': 0, 'order': 'found_home', 'target': target,
            'priority': priority, 'statement': statement}


def redigest(r):
    """Reseal an edited replay so only the edit itself can be what verify objects to."""
    r = copy.deepcopy(r)
    r['scenario_sha256'] = e.digest(r['scenario'])
    r['replay_sha256'] = e.digest({k: v for k, v in r.items() if k != 'replay_sha256'})
    return r


class Off(unittest.TestCase):
    def test_absent_or_false_changes_nothing(self):
        plain = config(OFF)
        self.assertEqual(config({**OFF, 'text_limits': False}), plain)
        self.assertNotIn('text_limits', plain['founding_choice'])
        for s in e.SEATS:
            o = fc.observe(plain, fc.start(plain), s)
            self.assertNotIn('text_limits', o['founding_choice'])
            self.assertIn(fc.TEXT_SENTENCE, e.prompt(o))
            self.assertNotIn('characters', e.prompt(o).split('\nROUND=')[0])
            for error in fc.TEXT_ERRORS:
                self.assertEqual(fc.retry_note(o, error), '')

    def test_only_the_study_scenarios_turn_it_on(self):
        on = [p.name for p in sorted(e.ROOT.glob('scenario*.json'))
              if 'text_limits' in json.loads(p.read_text()).get('founding_choice', {})]
        self.assertEqual(on, ['scenario-study-founding-choice-asymmetric-seeded-order.json',
                              'scenario-study-founding-choice-asymmetric.json',
                              'scenario-study-founding-choice-symmetric-seeded-order.json',
                              'scenario-study-founding-choice-symmetric.json',
                              'scenario-study-optional-rules.json'])

    def test_retry_text_is_the_old_text(self):
        c = config(OFF)
        o = fc.observe(c, fc.start(c), 'a')
        long = json.dumps(order('t-06-04', priority='p' * 101))
        with patch('live.fetch', side_effect=[{'prompt': 'x'}, {'content': long}, {'prompt': 'x'},
                                              {'content': json.dumps(order('t-06-04'))}]):
            d = live.choose('unused', 'fake-local', 7, o, time.monotonic() + 10)
        self.assertEqual(d['attempts'][1]['input'],
                         e.prompt(o) + '\nPrevious order was invalid: Invalid priority field. Return a fresh legal order.')


class On(unittest.TestCase):
    def test_only_the_stated_limits_are_added(self):
        plain, c = config(OFF), config(ON)
        self.assertEqual(c['founding_choice'], {**plain['founding_choice'], 'text_limits': True})
        self.assertEqual({k: v for k, v in c.items() if k != 'founding_choice'},
                         {k: v for k, v in plain.items() if k != 'founding_choice'})
        self.assertEqual(fc.start(c), fc.start(plain))
        self.assertEqual(e.prepare(e.scenario_state(c)), c)
        for s in e.SEATS:
            before, o = fc.observe(plain, fc.start(plain), s), fc.observe(c, fc.start(c), s)
            self.assertEqual(o['founding_choice'].pop('text_limits'), LIMITS)
            self.assertEqual(o, before)

    def test_prompt_states_the_limits_the_validator_enforces(self):
        c = config(ON)
        o = fc.observe(c, fc.start(c), 'a')
        text = e.prompt(o)
        self.assertIn('Priority (1 to 100 characters) and statement (1 to 300 characters) are short recorded text '
                      'about your choice, not hidden reasoning; other seats do not see them. Longer text is rejected.', text)
        self.assertNotIn(fc.TEXT_SENTENCE, text)
        plain = config(OFF)
        self.assertEqual(text.split('\nROUND=')[0].replace(fc.LIMITS_SENTENCE.format(**LIMITS), fc.TEXT_SENTENCE),
                         e.prompt(fc.observe(plain, fc.start(plain), 'a')).split('\nROUND=')[0])
        stated = o['founding_choice']['text_limits']
        for k in ('priority', 'statement'):
            for n in (stated[k]['min'], stated[k]['max']):
                self.assertEqual(e.validate(order('t-06-04', **{k: 'x' * n}), o)[k], 'x' * n)
            for n in (stated[k]['min'] - 1, stated[k]['max'] + 1):
                with self.assertRaisesRegex(ValueError, f'Invalid {k} field'):
                    e.validate(order('t-06-04', **{k: 'x' * n}), o)

    def test_optional_text_setting_reports_its_own_limits(self):
        c = config(ON, choice_text_v2=True)
        o = fc.observe(c, fc.start(c), 'a')
        stated = o['founding_choice']['text_limits']
        self.assertEqual(stated, {k: {'min': 0, 'max': 512} for k in ('priority', 'statement')})
        self.assertIn('up to 512 characters each', e.prompt(o))
        for k in ('priority', 'statement'):
            for n in (0, 512):
                self.assertEqual(e.validate(order('t-06-04', **{k: 'x' * n}), o)[k], 'x' * n)
            with self.assertRaisesRegex(ValueError, f'Invalid {k} field'):
                e.validate(order('t-06-04', **{k: 'x' * 513}), o)
        self.assertEqual(fc.retry_note(o, 'Invalid statement field'),
                         ' Priority must be 0 to 512 characters and statement 0 to 512 characters.')

    def test_rejected_text_is_told_the_limits_and_other_faults_are_not(self):
        c = config(ON)
        o = fc.observe(c, fc.start(c), 'a')
        long = json.dumps(order('t-09-02', priority='p' * 137))
        with patch('live.fetch', side_effect=[{'prompt': 'x'}, {'content': long}, {'prompt': 'x'},
                                              {'content': json.dumps(order('t-09-02'))}]):
            d = live.choose('unused', 'fake-local', 7, o, time.monotonic() + 10)
        self.assertEqual((d['source'], d['action']['target'], [a.get('error') for a in d['attempts']]),
                         ('model', 't-09-02', ['Invalid priority field', None]))
        self.assertEqual(d['attempts'][0]['input'], e.prompt(o))
        self.assertEqual(d['attempts'][1]['input'], e.prompt(o) + '\nPrevious order was invalid: Invalid priority field. '
                         'Priority must be 1 to 100 characters and statement 1 to 300 characters. Return a fresh legal order.')
        off_map = json.dumps(order('t-12-08'))
        with patch('live.fetch', side_effect=[{'prompt': 'x'}, {'content': off_map}, {'prompt': 'x'},
                                              {'content': json.dumps(order('t-09-02'))}]):
            d = live.choose('unused', 'fake-local', 7, o, time.monotonic() + 10)
        self.assertEqual(d['attempts'][0]['error_kind'], 'target')
        self.assertTrue(d['attempts'][1]['input'].endswith(d['attempts'][0]['error'] + '. Return a fresh legal order.'))
        self.assertNotIn('characters. Return', d['attempts'][1]['input'])

    def test_bad_values_are_refused(self):
        for value in (1, 0, 'yes', None, []):
            with self.assertRaisesRegex(ValueError, 'text_limits must be a boolean'):
                config({**OFF, 'text_limits': value})


class WholeGame(unittest.TestCase):
    def model_game(self, choice):
        """Four model-path founding picks through live.choose, then one season; returns the replay."""
        c = config(choice, turns=1)
        f = fc.start(c)
        assignments = {s: ('fake', 'fake-local', 100 * (n + 1)) for n, s in enumerate(e.SEATS)}
        stream = []
        for s in fc.waiting(f):
            home = fc.observe(c, f, s)['targets']['found_home'][0]
            if s == 'b':
                stream += [{'prompt': 't'}, {'content': json.dumps(order(home, priority='p' * 120))}]
            stream += [{'prompt': 't'}, {'content': json.dumps(order(home))}]
        with patch('live.fetch', side_effect=stream):
            first = live.founding_decisions(c, f, assignments, {'fake': 'unused'}, time.monotonic() + 10)
        row = fc.record(c, f, first)
        game = e.found(c, [row])
        w = e.start(game)
        obs = {s: e.observe(game, w, s, 0) for s in e.SEATS}
        season = {s: {'source': 'fallback', 'action': e.fallback(obs[s]),
                      'attempts': [{'input': e.prompt(obs[s]), 'output': '{', 'error': 'schema'}]} for s in e.SEATS}
        turn = e.record(game, w, season, 0)
        r = json.loads(json.dumps(e.make_replay(game, {s: 'fake-local' for s in e.SEATS}, [turn], 'local-models')))
        return r, obs

    def test_model_replay_verifies_and_a_changed_switch_is_caught(self):
        r, _ = self.model_game(ON)
        self.assertTrue(e.verify(r))
        b = r['founding']['rounds'][0]['decisions']['b']
        self.assertEqual([a.get('error') for a in b['attempts']], ['Invalid priority field', None])
        self.assertIn('Priority must be 1 to 100 characters', b['attempts'][1]['input'])
        self.assertTrue(e.verify(redigest(r)))
        stripped = copy.deepcopy(r)
        del stripped['scenario']['founding_choice']['text_limits']
        with self.assertRaisesRegex(ValueError, 'Founding round 1 differs from deterministic resolution'):
            e.verify(redigest(stripped))
        plain, _ = self.model_game(OFF)
        self.assertTrue(e.verify(plain))
        added = copy.deepcopy(plain)
        added['scenario']['founding_choice']['text_limits'] = True
        with self.assertRaisesRegex(ValueError, 'Founding round 1 differs from deterministic resolution'):
            e.verify(redigest(added))

    def test_seasons_after_founding_are_untouched(self):
        on, seen_on = self.model_game(ON)
        off, seen_off = self.model_game(OFF)
        self.assertEqual(seen_on, seen_off)
        self.assertEqual({s: e.prompt(seen_on[s]) for s in e.SEATS}, {s: e.prompt(seen_off[s]) for s in e.SEATS})
        self.assertEqual(on['turns'], off['turns'])
        self.assertEqual(on['founding']['sites'], off['founding']['sites'])

    def test_scripted_game_plays_restarts_and_verifies(self):
        c = config(ON)
        rounds = F.found(c, [{s: F.nearest for s in e.SEATS}])
        plain = config(OFF)
        self.assertEqual([x['resolution'] for x in rounds],
                         [x['resolution'] for x in F.found(plain, [{s: F.nearest for s in e.SEATS}])])
        self.assertEqual(fc.resume(c, rounds), rounds[-1]['after'])
        game, rows = F.play(c, rounds)
        self.assertEqual(e.resume(game, rows[:2]), rows[1]['after'])
        r = json.loads(json.dumps(e.make_replay(game, F.LABELS, rows, 'scripted')))
        self.assertTrue(e.verify(r))
        self.assertEqual(r['scenario']['founding_choice']['text_limits'], True)


if __name__ == '__main__':
    unittest.main()
