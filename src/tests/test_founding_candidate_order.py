"""Opt-in founding_choice candidate_order: seeded — each seat's candidate list in a seeded order."""
import copy
import json
import time
import unittest
from unittest.mock import patch

import engine as e
import founding_choice as fc
import founding_choice_fixture as F
import live

SETS = {'symmetric': {'version': 1}, 'asymmetric': {'version': 1, 'candidates': F.ASYMMETRIC}}
HOMES = {s: e.tile_id(*e.HOMES[s]) for s in e.SEATS}


def config(choice, **extra):
    return e.prepare(F.scenario(founding_choice=choice, **extra))


def seeded(name='asymmetric', **extra):
    return config({**SETS[name], 'candidate_order': 'seeded'}, **extra)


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
    def test_absent_or_nearest_changes_nothing(self):
        for name, choice in SETS.items():
            plain = config(choice)
            self.assertEqual(config({**choice, 'candidate_order': 'nearest'}), plain, name)
            self.assertNotIn('candidate_order', plain['founding_choice'])
            for s in e.SEATS:
                o = fc.observe(plain, fc.start(plain), s)
                self.assertNotIn('candidate_order', o['founding_choice'])
                self.assertEqual(o['targets']['found_home'][0], HOMES[s])
                self.assertIn(fc.NEAREST_SENTENCE + '\n{', e.prompt(o))
                self.assertNotIn(fc.SEEDED_SENTENCE, e.prompt(o))
                self.assertEqual((fc.fallback(o)['target'], fc.fallback(o)['statement']),
                                 (HOMES[s], 'No valid founding choice; take the first listed candidate, nearest the arrival point.'))


class On(unittest.TestCase):
    def test_only_the_order_and_its_label_change(self):
        for name, choice in SETS.items():
            plain, c = config(choice), seeded(name)
            self.assertEqual(c['founding_choice'], {**plain['founding_choice'], 'candidate_order': 'seeded'})
            self.assertEqual({k: v for k, v in c.items() if k != 'founding_choice'},
                             {k: v for k, v in plain.items() if k != 'founding_choice'})
            self.assertEqual(fc.start(c), fc.start(plain))
            self.assertEqual(e.prepare(e.scenario_state(c)), c)
            self.assertEqual(e.map_symmetry(c), e.map_symmetry(plain))
            for s in e.SEATS:
                before, o = fc.observe(plain, fc.start(plain), s), fc.observe(c, fc.start(c), s)
                self.assertEqual(o['founding_choice'].pop('candidate_order'), 'seeded')
                listed = o['founding_choice'].pop('candidates')
                was = before['founding_choice'].pop('candidates')
                self.assertEqual(o['targets'].pop('found_home'), [q['tile'] for q in listed])
                self.assertEqual(before['targets'].pop('found_home'), [q['tile'] for q in was])
                self.assertEqual(sorted(listed, key=lambda q: q['tile']), sorted(was, key=lambda q: q['tile']))
                self.assertNotEqual(listed, was)
                self.assertEqual(o, before)

    def test_order_is_the_stated_seeded_draw_per_seat_and_round(self):
        c = seeded('symmetric')
        f = fc.start(c)
        orders = {}
        for s in e.SEATS:
            o = fc.observe(c, f, s)
            orders[s] = o['targets']['found_home']
            self.assertEqual(orders[s], sorted(c['founding_choice']['candidates'],
                                               key=lambda t: fc.draw('founding_choice_order', c['seed'], 1, s, t)))
            self.assertEqual(fc.observe(c, f, s), o)
        self.assertEqual(len({tuple(v) for v in orders.values()}), 4)
        # No seat's home is listed first on the study seed, so "first listed" and "nearest" pick different sites.
        self.assertEqual([orders[s].index(HOMES[s]) + 1 for s in e.SEATS], [3, 2, 6, 8])
        other = seeded('symmetric', seed=c['seed'] + 1)
        self.assertNotEqual({s: fc.observe(other, fc.start(other), s)['targets']['found_home'] for s in e.SEATS}, orders)
        # Round 2 is a fresh draw over the sites still open.
        c = seeded('asymmetric')
        clash = {'a': 't-09-02', 'b': 't-09-02', 'c': 't-06-11', 'd': 't-17-11'}
        row = fc.record(c, fc.start(c), {s: F.pick(s, t) for s, t in clash.items()})
        loser = next(s for s in 'ab' if s not in row['after']['settled'])
        o2 = fc.observe(c, row['after'], loser)
        open_sites = [t for t in F.ASYMMETRIC if t not in row['after']['settled'].values()]
        self.assertEqual(o2['targets']['found_home'],
                         sorted(open_sites, key=lambda t: fc.draw('founding_choice_order', c['seed'], 2, loser, t)))
        self.assertEqual(o2['founding_choice']['candidate_order'], 'seeded')

    def test_prompt_says_the_order_is_seeded(self):
        c = seeded()
        for s in e.SEATS:
            text = e.prompt(fc.observe(c, fc.start(c), s))
            self.assertIn(f'ARRIVAL={HOMES[s]}. {fc.SEEDED_SENTENCE}\n{{', text)
            self.assertNotIn('nearest your arrival first', text)
        plain = config(SETS['asymmetric'])
        self.assertEqual(e.prompt(fc.observe(c, fc.start(c), 'a')).split('\nROUND=')[0],
                         e.prompt(fc.observe(plain, fc.start(plain), 'a')).split('\nROUND=')[0])

    def test_fallback_is_the_nearest_site_not_the_first_listed(self):
        for name in SETS:
            c = seeded(name)
            for s in e.SEATS:
                o = fc.observe(c, fc.start(c), s)
                self.assertNotEqual(o['targets']['found_home'][0], HOMES[s])
                self.assertEqual(e.fallback(o), {'farm': 0, 'wood': 0, 'effort': 0, 'order': 'found_home', 'target': HOMES[s],
                                                 'priority': 'Engine fallback',
                                                 'statement': 'No valid founding choice; take the candidate nearest the arrival point.'})
                self.assertEqual(e.validate(e.fallback(o), o), e.fallback(o))
        # With the home gone, it is the nearest site still open; the first listed of any equally near.
        c = seeded('symmetric')
        row = fc.record(c, fc.start(c), {s: F.pick(s, HOMES['a'] if s in 'ab' else HOMES[s]) for s in e.SEATS})
        loser = next(s for s in 'ab' if s not in row['after']['settled'])
        o2 = fc.observe(c, row['after'], loser)
        listed = o2['founding_choice']['candidates']
        best = min(q['distance_from_arrival'] for q in listed)
        self.assertEqual(e.fallback(o2)['target'], next(q['tile'] for q in listed if q['distance_from_arrival'] == best))
        # Two sites equally near: the first of them in the seat's own listed order, not in tile-ID order.
        c = config({'version': 1, 'candidates': ['t-02-05', 't-06-11', 't-10-05', 't-17-04', 't-17-11'],
                    'candidate_order': 'seeded'})
        o = fc.observe(c, fc.start(c), 'a')
        near = [q['tile'] for q in o['founding_choice']['candidates'] if q['distance_from_arrival'] == 5]
        self.assertEqual((near, min(q['distance_from_arrival'] for q in o['founding_choice']['candidates'])),
                         (['t-10-05', 't-02-05'], 5))
        self.assertEqual(e.fallback(o)['target'], 't-10-05')

    def test_listing_order_never_changes_who_gets_a_site(self):
        picks = [{'a': 't-09-02', 'b': 't-09-02', 'c': 't-06-11', 'd': 't-17-11'}]
        plain, c = config(SETS['asymmetric']), seeded()
        first_plain = fc.record(plain, fc.start(plain), {s: F.pick(s, t) for s, t in picks[0].items()})
        first = fc.record(c, fc.start(c), {s: F.pick(s, t) for s, t in picks[0].items()})
        self.assertEqual(first['resolution'], first_plain['resolution'])
        self.assertEqual(first['after'], first_plain['after'])
        self.assertEqual(len(first['resolution']['conflicts']), 1)

    def test_bad_values_are_refused(self):
        for value in ('random', 'first', True, 1, None, ['seeded']):
            with self.assertRaisesRegex(ValueError, 'candidate_order must be nearest or seeded'):
                config({**SETS['asymmetric'], 'candidate_order': value})


class WholeGame(unittest.TestCase):
    def model_game(self, choice, invalid_seat='b'):
        """Model-path founding through live.choose; one seat sends three invalid replies and gets the fallback."""
        c = config(choice, turns=1)
        f = fc.start(c)
        assignments = {s: ('fake', 'fake-local', 100 * (n + 1)) for n, s in enumerate(e.SEATS)}
        stream = []
        for s in fc.waiting(f):
            if s == invalid_seat:
                stream += [{'prompt': 't'}, {'content': '{'}] * live.ATTEMPT_LIMIT
            else:
                stream += [{'prompt': 't'}, {'content': json.dumps(order(HOMES[s]))}]
        with patch('live.fetch', side_effect=stream):
            first = live.founding_decisions(c, f, assignments, {'fake': 'unused'}, time.monotonic() + 10)
        row = fc.record(c, f, first)
        game = e.found(c, [row])
        w = e.start(game)
        obs = {s: e.observe(game, w, s, 0) for s in e.SEATS}
        season = {s: {'source': 'fallback', 'action': e.fallback(obs[s]),
                      'attempts': [{'input': e.prompt(obs[s]), 'output': '{', 'error': 'schema'}]} for s in e.SEATS}
        turn = e.record(game, w, season, 0)
        return json.loads(json.dumps(e.make_replay(game, {s: 'fake-local' for s in e.SEATS}, [turn], 'local-models'))), obs

    def test_model_replay_verifies_and_changes_are_caught(self):
        choice = {**SETS['asymmetric'], 'candidate_order': 'seeded'}
        r, _ = self.model_game(choice)
        self.assertTrue(e.verify(redigest(r)))
        b = r['founding']['rounds'][0]['decisions']['b']
        self.assertEqual((b['source'], b['action']['target'], len(b['attempts'])), ('fallback', HOMES['b'], live.ATTEMPT_LIMIT))
        self.assertEqual(r['founding']['sites'], HOMES)
        first_listed = r['founding']['rounds'][0]['observations']['b']['targets']['found_home'][0]
        self.assertNotEqual(first_listed, HOMES['b'])
        forged = copy.deepcopy(r)
        forged['founding']['rounds'][0]['decisions']['b']['action']['target'] = first_listed
        with self.assertRaises(ValueError):
            e.verify(redigest(forged))
        stripped = copy.deepcopy(r)
        del stripped['scenario']['founding_choice']['candidate_order']
        with self.assertRaisesRegex(ValueError, 'Founding round 1 differs from deterministic resolution'):
            e.verify(redigest(stripped))
        plain, _ = self.model_game(SETS['asymmetric'])
        self.assertTrue(e.verify(plain))
        added = copy.deepcopy(plain)
        added['scenario']['founding_choice']['candidate_order'] = 'seeded'
        with self.assertRaisesRegex(ValueError, 'Founding round 1 differs from deterministic resolution'):
            e.verify(redigest(added))

    def test_seasons_after_founding_are_untouched(self):
        on, seen_on = self.model_game({**SETS['asymmetric'], 'candidate_order': 'seeded'})
        off, seen_off = self.model_game(SETS['asymmetric'])
        self.assertEqual(seen_on, seen_off)
        self.assertEqual({s: e.prompt(seen_on[s]) for s in e.SEATS}, {s: e.prompt(seen_off[s]) for s in e.SEATS})
        self.assertEqual(on['turns'], off['turns'])
        self.assertEqual(on['founding']['sites'], off['founding']['sites'])

    def test_scripted_game_plays_restarts_and_verifies(self):
        c = seeded('symmetric')
        rounds = F.found(c, [HOMES])
        self.assertEqual(fc.resume(c, rounds), rounds[-1]['after'])
        game, rows = F.play(c, rounds)
        self.assertEqual(e.resume(game, rows[:2]), rows[1]['after'])
        r = json.loads(json.dumps(e.make_replay(game, F.LABELS, rows, 'scripted')))
        self.assertTrue(e.verify(r))
        self.assertEqual(r['scenario']['founding_choice']['candidate_order'], 'seeded')

    def test_both_switches_together(self):
        c = config({**SETS['symmetric'], 'candidate_order': 'seeded', 'text_limits': True})
        o = fc.observe(c, fc.start(c), 'a')
        self.assertEqual((o['founding_choice']['candidate_order'], o['founding_choice']['text_limits']['priority']),
                         ('seeded', {'min': 1, 'max': 100}))
        text = e.prompt(o)
        self.assertIn('Priority (1 to 100 characters)', text)
        self.assertIn(fc.SEEDED_SENTENCE, text)
        self.assertEqual(fc.retry_note(o, 'Invalid priority field'),
                         ' Priority must be 1 to 100 characters and statement 1 to 300 characters.')


if __name__ == '__main__':
    unittest.main()
