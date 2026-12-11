"""P01 founding choice and map symmetry: scripted only, no model launched."""
import contextlib
import copy
import io
import json
import time
import unittest
from unittest.mock import patch

import engine as e
import experiment
import founding_choice as fc
import founding_choice_fixture as F
import live
import mind_report
import mirror_symmetry as ms
from orders import OrderTargetError, interpret, model_grammar
from study_opening_fairness import Reflection

ROUND1 = {'a': 't-09-02', 'b': 't-09-02', 'c': 't-06-11', 'd': 't-17-11'}


def redigest(r):
    r = copy.deepcopy(r)
    r['replay_sha256'] = e.digest({k: v for k, v in r.items() if k != 'replay_sha256'})
    return r


def symmetric_config(**extra):
    return e.prepare(F.scenario(founding_choice={'version': 1}, **extra))


def asymmetric_config(rounds=3, **extra):
    return e.prepare(F.scenario(founding_choice={'version': 1, 'candidates': F.ASYMMETRIC, 'rounds': rounds}, **extra))


class SymmetricDefaultSet(unittest.TestCase):
    def test_default_set_is_symmetric_and_every_seat_sees_the_mirror_of_seat_a(self):
        c = symmetric_config()
        spec = c['founding_choice']
        self.assertEqual(spec, {'version': 1, 'candidate_set': 'default', 'rounds': 3, 'candidates':
                                ['t-06-04', 't-06-11', 't-09-02', 't-09-13', 't-14-02', 't-14-13', 't-17-04', 't-17-11']})
        report = e.map_symmetry(c)
        self.assertEqual((report['status'], report['basis'], report['candidates']['status']),
                         ('symmetric', 'map_and_candidate_set', 'symmetric'))
        f = fc.start(c)
        anchor = fc.observe(c, f, 'a')
        self.assertEqual(anchor['targets']['found_home'][:2], ['t-06-04', 't-09-02'])
        for s in e.SEATS:
            o = fc.observe(c, f, s)
            m = Reflection(c, s).tile
            self.assertEqual([m[t] for t in anchor['targets']['found_home']], o['targets']['found_home'], s)
            self.assertEqual(o['founding_choice']['arrival'], m[anchor['founding_choice']['arrival']])
            for q, mine in zip(anchor['founding_choice']['candidates'], o['founding_choice']['candidates']):
                self.assertEqual(m[q['tile']], mine['tile'])
                for k in ('terrain', 'water', 'within_2', 'distance_from_arrival'):
                    if k == 'water':
                        self.assertEqual(q[k]['river_distance'], mine[k]['river_distance'])
                        self.assertEqual(q[k]['river_tiles_within_2'], mine[k]['river_tiles_within_2'])
                    else:
                        self.assertEqual(q[k], mine[k], (s, k))
                self.assertEqual({m[t]: d for t, d in q['distance_to_candidates'].items()}, mine['distance_to_candidates'])

    def test_nearest_picks_found_the_default_homes_and_replay_the_legacy_game_exactly(self):
        c = symmetric_config()
        r = F.replay(c, [{s: F.nearest for s in e.SEATS}])
        self.assertTrue(e.verify(json.loads(json.dumps(r))))
        self.assertEqual(r['founding']['sites'], {s: e.tile_id(*e.HOMES[s]) for s in e.SEATS})
        self.assertEqual(r['map_symmetry']['status'], 'symmetric')
        self.assertEqual(r['map_symmetry']['basis'], 'map_and_founding_positions')
        legacy = F.legacy_replay(e.prepare(F.scenario()))
        self.assertNotIn('founding', legacy)
        self.assertNotIn('map_symmetry', legacy)
        self.assertEqual(r['initial'], legacy['initial'])
        self.assertEqual(r['turns'], legacy['turns'])
        self.assertEqual({s: v['home'] for s, v in r['seats'].items()}, {s: v['home'] for s, v in legacy['seats'].items()})

    def test_second_sites_stay_symmetric_and_play_on_the_extended_full_sandbox(self):
        c = e.prepare(F.scenario(turns=8, base='scenario-full-smoke.json', founding_choice={'version': 1}))
        g, turns = F.play(c, F.found(c, [{s: F.second for s in e.SEATS}]), turns=2)
        r = e.make_replay(g, F.LABELS, turns, 'scripted')
        self.assertEqual(r['founding']['sites'], {'a': 't-09-02', 'b': 't-14-02', 'c': 't-09-13', 'd': 't-14-13'})
        self.assertEqual(r['map_symmetry']['status'], 'symmetric')
        self.assertTrue(e.verify(json.loads(json.dumps(r))))
        self.assertEqual(r['initial']['water_sources']['t-10-02']['id'], 'spring-a')
        o = r['founding']['rounds'][0]['observations']['a']['founding_choice']['candidates'][1]
        self.assertEqual((o['tile'], o['water']['spring_tile']), ('t-09-02', 't-10-02'))

    def test_shipped_studio_scenario_is_the_smoke_plus_the_switch(self):
        smoke = json.loads((e.ROOT / 'scenario-full-smoke.json').read_text())
        new = json.loads((e.ROOT / 'scenario-full-smoke-founding-choice.json').read_text())
        self.assertEqual(set(new) - set(smoke), {'founding_choice'})
        self.assertEqual({k for k in smoke if new[k] != smoke[k]}, {'title'})
        self.assertEqual(new['founding_choice'], {'version': 1})
        c = e.prepare(new)
        self.assertEqual((c['founding_choice']['candidate_set'], e.map_symmetry(c)['status']), ('default', 'symmetric'))
        o = fc.observe(c, fc.start(c), 'd')
        self.assertEqual(o['targets']['found_home'][0], 't-17-11')
        self.assertIn('"spring_tile":"t-16-11"', e.prompt(o))

    def test_decision_path_prompt_grammar_validator_and_interpreter(self):
        c = symmetric_config(choice_text_v2=True)
        o = fc.observe(c, fc.start(c), 'c')
        self.assertEqual(e.allowed_orders(o), ('found_home',))
        text = e.prompt(o)
        self.assertTrue(text.startswith('Before the first season'))
        self.assertIn('can each be empty', text)
        self.assertIn('ROUND=1 of 3. ARRIVAL=t-06-11.', text)
        grammar = model_grammar(o, e.allowed_orders(o))
        for t in o['targets']['found_home']:
            self.assertIn(json.dumps(json.dumps(t)), grammar)
        self.assertNotIn('"\\"expand\\""', grammar)
        self.assertIn('e-0 ::= "0"', grammar)
        good = {'farm': 0, 'wood': 0, 'effort': 0, 'order': 'found_home', 'target': 't-06-04',
                'priority': '', 'statement': ''}
        self.assertEqual(interpret(e.validate(good, o), o), good)
        for bad, why in [({'farm': 1}, 'Allocate exactly 0'), ({'order': 'none'}, 'Order must'),
                         ({'order': 'expand'}, 'Order must')]:
            with self.assertRaisesRegex(ValueError, why):
                e.validate({**good, **bad}, o)
        with self.assertRaises(OrderTargetError):
            interpret(e.validate({**good, 'target': 't-12-08'}, o), o)
        self.assertEqual(e.fallback(o)['target'], 't-06-11')
        self.assertEqual(e.validate(e.fallback(o), o), e.fallback(o))
        self.assertEqual(e.action_schema(o)['properties']['order']['enum'], ['found_home'])


class AsymmetricSetAndConflicts(unittest.TestCase):
    def test_conflict_is_drawn_seat_neutrally_and_the_loser_chooses_again(self):
        c = asymmetric_config()
        self.assertEqual(e.map_symmetry(c)['status'], 'asymmetric')
        self.assertEqual(e.map_symmetry(c)['candidates']['missing_reflections'], ['t-09-13', 't-14-02', 't-14-13'])
        rows = F.found(c, [ROUND1, {'b': F.nearest}])
        first, second = rows
        conflict, = first['resolution']['conflicts']
        draws = {s: e.digest(['founding_choice', c['seed'], 1, 't-09-02', s]) for s in 'ab'}
        self.assertEqual(conflict, {'site': 't-09-02', 'claimants': ['a', 'b'], 'draws': draws,
                                    'winner': min('ab', key=draws.get)})
        self.assertEqual(conflict['winner'], 'a')
        self.assertEqual(first['after']['settled'], {'a': 't-09-02', 'c': 't-06-11', 'd': 't-17-11'})
        lost = [x for x in first['events'] if x['kind'] == 'founding_conflict' and x['seat'] == 'b'][0]
        self.assertEqual((lost['outcome'], lost['draw'], lost['winning_draw'], lost['claimants']),
                         ('lost', draws['b'], draws['a'], 2))
        self.assertEqual(set(second['observations']), {'b'})
        view = second['observations']['b']
        self.assertEqual(view['targets']['found_home'], ['t-17-04', 't-06-04'])
        self.assertEqual(view['founding_choice']['unavailable'], ['t-06-11', 't-09-02', 't-17-11'])
        self.assertEqual(view['founding_choice']['your_earlier_picks'], [{'round': 1, 'site': 't-09-02', 'result': 'lost_draw'}])
        self.assertEqual(second['after']['settled']['b'], 't-17-04')
        self.assertTrue(second['after']['complete'])

    def test_rule_has_no_seat_order_and_uses_the_scenario_seed(self):
        c = asymmetric_config()
        wins = {'a': 0, 'b': 0}
        for seed in range(1, 41):
            moved = dict(c, seed=seed)
            row = fc.record(moved, fc.start(moved), {s: F.pick(s, t) for s, t in ROUND1.items()})
            wins[row['resolution']['conflicts'][0]['winner']] += 1
        self.assertEqual(wins, {'a': 22, 'b': 18})
        swapped = fc.record(c, fc.start(c), {s: F.pick(s, t) for s, t in {**ROUND1, 'a': 't-06-04'}.items()})
        self.assertEqual(swapped['resolution']['conflicts'], [])
        self.assertEqual(swapped['after']['settled']['b'], 't-09-02')

    def test_bounded_rounds_end_in_a_recorded_deterministic_fallback(self):
        c = asymmetric_config(rounds=1)
        row, = F.found(c, [ROUND1])
        self.assertEqual(row['resolution']['fallback'],
                         [{'seat': 'b', 'site': 't-17-04', 'order_draw': e.digest(['founding_choice_fallback', c['seed'], 'b'])}])
        kinds = [(x['kind'], x['seat']) for x in row['events'] if x['seat'] == 'b']
        self.assertEqual(kinds, [('founding_pick', 'b'), ('founding_conflict', 'b'),
                                 ('founding_fallback', 'b'), ('home_founded', 'b')])
        c2 = asymmetric_config(rounds=2)
        rows = F.found(c2, [ROUND1, {'b': 't-09-02'}])
        refused = [x for x in rows[1]['events'] if x['kind'] == 'founding_pick_refused']
        self.assertEqual([(x['seat'], x['requested_target'], x['reason_code']) for x in refused],
                         [('b', 't-09-02', 'target_unavailable')])
        self.assertEqual(rows[1]['after']['settled']['b'], 't-17-04')
        self.assertEqual(rows[1]['after']['history']['b'][-2:], [
            {'round': 2, 'site': 't-09-02', 'result': 'refused_not_listed'},
            {'round': 2, 'site': 't-17-04', 'result': 'fallback'}])

    def test_fallback_order_is_seeded_when_several_seats_remain(self):
        c = e.prepare(F.scenario(founding_choice={'version': 1, 'rounds': 1}))
        same = {s: 't-09-02' for s in e.SEATS}
        row, = F.found(c, [same])
        winner = row['resolution']['conflicts'][0]['winner']
        rest = [s for s in e.SEATS if s != winner]
        order = sorted(rest, key=lambda s: e.digest(['founding_choice_fallback', c['seed'], s]))
        self.assertEqual([x['seat'] for x in row['resolution']['fallback']], order)
        self.assertEqual(len(set(row['after']['settled'].values())), 4)

    def test_mirrored_fair_start_mode_refuses_a_founding_choice(self):
        shipped = json.loads((e.ROOT / 'scenario-study-fair-start.json').read_text())
        with self.assertRaisesRegex(ValueError, 'founding_choice cannot be combined with economic_play'):
            e.prepare({**shipped, 'founding_choice': {'version': 1}})
        study = F.scenario(extended=True, study_target_order='mirrored_study_v1', founding_choice={'version': 1})
        with self.assertRaises(ValueError) as caught:
            e.prepare(study)
        self.assertEqual(str(caught.exception),
                         'study_target_order requires mirrored_study_v1 and the default extended map/foundings: '
                         'founding_choice lets seats choose their own, possibly unequal, homes. Mirrored fair-start '
                         'studies run only on the default symmetric map with the default founding positions; run this '
                         'scenario without study_target_order and declare map_symmetry instead')

    def test_asymmetric_outcome_is_recorded_and_the_declaration_is_checked(self):
        raw = F.scenario(founding_choice={'version': 1, 'candidates': F.ASYMMETRIC})
        with self.assertRaisesRegex(ValueError, 'map_symmetry declares symmetric, but the map and candidate set are '
                                                'asymmetric under the mirrored reflection: candidate set lacks reflections t-09-13'):
            e.prepare({**raw, 'map_symmetry': 'symmetric'})
        c = e.prepare({**raw, 'map_symmetry': 'asymmetric'})
        r = F.replay(c, [ROUND1, {'b': F.nearest}])
        self.assertTrue(e.verify(json.loads(json.dumps(r))))
        m = r['map_symmetry']
        self.assertEqual((m['status'], m['declared'], m['candidates']['status'], m['terrain']['status']),
                         ('asymmetric', 'asymmetric', 'asymmetric', 'symmetric'))
        self.assertEqual(m['founding']['mismatches']['b'], {'expected': 't-14-02', 'actual': 't-17-04'})
        self.assertEqual(r['seats']['a']['home'], 't-09-02')


class Privacy(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.r = F.replay(asymmetric_config(), [ROUND1, {'b': F.nearest}])

    def test_every_seat_event_is_private_to_its_seat(self):
        for rnd in self.r['founding']['rounds']:
            for x in rnd['events']:
                if x['kind'] == 'founding_complete':
                    self.assertNotIn('private_to', x)
                    self.assertIsNone(x['seat'])
                    self.assertIsNone(x['tile'])
                else:
                    self.assertEqual(x['private_to'], [x['seat']], x['kind'])
                for s in e.SEATS:
                    self.assertEqual(mind_report._visible(x, s), x['seat'] in (None, s))

    def test_observations_never_carry_another_seat_pick_reason_or_home(self):
        texts = {s: F.TEXT[s] for s in e.SEATS}
        for rnd in self.r['founding']['rounds']:
            for s, o in rnd['observations'].items():
                blob = json.dumps(o)
                for other in e.SEATS:
                    if other != s:
                        for t in texts[other]:
                            self.assertNotIn(t, blob)
                self.assertEqual(set(o['founding_choice']), {'version', 'round', 'rounds', 'arrival', 'candidates', 'unavailable',
                                                             'your_earlier_picks', 'conflict_rule', 'fallback_rule'})
        for t in self.r['turns']:
            for s, o in t['observations'].items():
                blob = json.dumps(o)
                self.assertNotIn('founding_choice', blob)
                for other in e.SEATS:
                    for text in texts[other]:
                        self.assertNotIn(text, blob)
        b2 = self.r['founding']['rounds'][1]['observations']['b']
        self.assertNotIn('settled', json.dumps(b2))
        self.assertTrue(all(type(x) is str for x in b2['founding_choice']['unavailable']))


class ExactRestart(unittest.TestCase):
    def test_founding_rounds_and_first_seasons_resume_exactly(self):
        c = asymmetric_config(turns=6)
        plan = [ROUND1, {'b': F.nearest}]
        rounds = F.found(c, plan)
        for k in range(len(rounds) + 1):
            f = fc.resume(c, rounds[:k])
            self.assertEqual(f, rounds[k - 1]['after'] if k else fc.start(c))
            if k < len(rounds):
                self.assertEqual(fc.record(c, f, rounds[k]['decisions']), rounds[k])
        g, turns = F.play(c, rounds)
        self.assertEqual(e.found(c, rounds), g)
        for n in (0, 1, 3, 5):
            w = e.resume(g, turns[:n])
            self.assertEqual(e.digest(w), turns[n - 1]['checkpoint_sha256'] if n else e.digest(e.start(g)))
            self.assertEqual(e.record(g, w, turns[n]['decisions'], n), turns[n])
        whole = e.make_replay(g, F.LABELS, turns, 'scripted')
        again = e.make_replay(e.found(c, copy.deepcopy(rounds)), F.LABELS, copy.deepcopy(turns), 'scripted')
        self.assertEqual(whole['replay_sha256'], again['replay_sha256'])

    def test_live_runner_resumes_an_interrupted_founding_journal(self):
        c = asymmetric_config()
        expected = F.found(c, [ROUND1, {'b': F.nearest}])
        calls = []

        def decide(f):
            calls.append(f['round'] + 1)
            if len(calls) == 2:
                raise RuntimeError('provider stopped')
            return expected[f['round']]['decisions']
        saved = {'records': []}
        game, state = live.opening(c, saved, [])
        self.assertIsNone(state)
        self.assertEqual(saved['founding'], [])
        saves = []
        quiet = contextlib.redirect_stdout(io.StringIO())
        with quiet, self.assertRaisesRegex(RuntimeError, 'provider stopped'):
            live.run_founding(c, saved['founding'], decide, lambda: saves.append(len(saved['founding'])))
        self.assertEqual((saves, len(saved['founding'])), ([1], 1))
        journal = json.loads(json.dumps(saved))
        game, state = live.opening(c, journal, [])
        self.assertIsNone(state)
        with contextlib.redirect_stdout(io.StringIO()) as out:
            game = live.run_founding(c, journal['founding'], lambda f: expected[f['round']]['decisions'], lambda: None)
        self.assertEqual(out.getvalue(), "Founding round 2: settled=['a', 'b', 'c', 'd'], conflicts=0, fallbacks=0\n")
        self.assertEqual(journal['founding'], expected)
        self.assertEqual(game, e.found(c, expected))
        game2, state2 = live.opening(c, journal, [])
        self.assertEqual((game2, state2), (game, e.start(game)))
        with self.assertRaisesRegex(ValueError, 'Seasons are recorded before the founding choice finished'):
            live.opening(c, {'founding': expected[:1]}, [{'turn': 1}])
        with self.assertRaises(live.TimeCap):
            live.run_founding(c, [], decide, lambda: None, deadline=time.monotonic() - 1)

    def test_changed_history_is_refused(self):
        c = asymmetric_config()
        rounds = F.found(c, [ROUND1, {'b': F.nearest}])
        bent = copy.deepcopy(rounds)
        bent[0]['decisions']['c']['action']['target'] = 't-06-04'
        with self.assertRaisesRegex(ValueError, 'Founding round 1 differs'):
            fc.resume(c, bent)
        with self.assertRaisesRegex(ValueError, 'not complete'):
            e.found(c, rounds[:1])
        with self.assertRaisesRegex(ValueError, 'exactly the seats still choosing'):
            fc.record(c, rounds[0]['after'], rounds[0]['decisions'])
        with self.assertRaisesRegex(ValueError, 'already complete'):
            fc.record(c, rounds[1]['after'], {})
        with self.assertRaisesRegex(ValueError, 'more rounds than the scenario allows'):
            fc.resume(asymmetric_config(rounds=1), rounds)


class ReplayVerification(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.r = json.loads(json.dumps(F.replay(asymmetric_config(), [ROUND1, {'b': F.nearest}])))

    def test_verify_accepts_and_reports_the_recorded_symmetry(self):
        self.assertTrue(e.verify(self.r))
        self.assertEqual(experiment.summarize(self.r)['map_symmetry'], 'asymmetric')
        self.assertEqual(ms.from_replay(self.r), self.r['map_symmetry'])

    def test_tampering_with_the_founding_record_is_caught(self):
        def bent(change):
            r = copy.deepcopy(self.r)
            change(r)
            return redigest(r)
        cases = [
            (lambda r: r['founding']['rounds'][0]['decisions']['c']['action'].update(target='t-06-04'), 'Founding round 1 differs'),
            (lambda r: r['founding']['rounds'][0]['events'][0].update(private_to=['a', 'b']), 'Founding round 1 differs'),
            (lambda r: r['founding']['rounds'][0]['resolution']['conflicts'][0].update(winner='b'), 'Founding round 1 differs'),
            (lambda r: r['founding'].update(sites={**r['founding']['sites'], 'a': 't-06-04'}), 'Recorded homes differ'),
            (lambda r: r['seats']['b'].update(home='t-06-04'), 'Recorded homes differ'),
            (lambda r: r.pop('map_symmetry'), 'Recorded map symmetry differs'),
            (lambda r: r['map_symmetry'].update(status='symmetric'), 'Recorded map symmetry differs'),
            (lambda r: r.pop('founding'), 'lacks its founding-choice record'),
            (lambda r: r['founding']['rounds'].pop(), 'not complete'),
            (lambda r: r['founding']['rounds'][0]['decisions']['a'].update(source='model'), 'Unexpected decision attribution'),
            (lambda r: r['founding']['rounds'][0]['decisions']['a'].update(attempts=[{'input': 'x'}]), 'must not claim inference'),
        ]
        for change, why in cases:
            with self.assertRaisesRegex(ValueError, why):
                e.verify(bent(change))

    def test_legacy_replay_cannot_gain_a_founding_record(self):
        legacy = F.legacy_replay(e.prepare(F.scenario(turns=2)))
        self.assertTrue(e.verify(legacy))
        with self.assertRaisesRegex(ValueError, 'Founding record without founding_choice'):
            e.verify(redigest({**legacy, 'founding': self.r['founding']}))

    def test_model_path_through_live_choose_verifies_and_feeds_mind_report(self):
        c = asymmetric_config(turns=1)
        replies = {'a': ('t-09-02', 'River water', 'Close to the river for water.'),
                   'b': ('t-09-02', 'Timber', 'Forest nearby for timber.'),
                   'c': ('t-06-11', 'Fields', 'Plains for farm fields.'),
                   'd': ('t-17-11', 'Space', 'Far from neighbours.')}

        def reply(seat, target=None):
            t, p, s = replies[seat]
            return json.dumps({'order': 'found_home', 'target': target or t, 'effort': 0, 'farm': 0, 'wood': 0,
                               'priority': p, 'statement': s})
        f = fc.start(c)
        assignments = {s: ('fake', 'fake-local', 100 * (n + 1)) for n, s in enumerate(e.SEATS)}
        stream = []
        for s in fc.waiting(f):
            stream += [{'prompt': 'templated'}, {'content': reply(s)}]
        with patch('live.fetch', side_effect=stream) as provider:
            first = live.founding_decisions(c, f, assignments, {'fake': 'unused'}, time.monotonic() + 10)
        self.assertEqual(provider.call_count, 8)
        self.assertEqual([provider.call_args_list[n][0][2]['seed'] for n in (1, 3, 5, 7)],
                         [100 * k + live.FOUNDING_SEED_STEP for k in (1, 2, 3, 4)])
        row1 = fc.record(c, f, first)
        # The pick event carries the seat's own stated priority and reason, as the viewer shows them.
        picked = {x['seat']: (x['priority'], x['statement']) for x in row1['events'] if x['kind'] == 'founding_pick'}
        self.assertEqual(picked, {s: replies[s][1:] for s in e.SEATS})
        o = fc.observe(c, row1['after'], 'b')
        bad = json.dumps({'order': 'found_home', 'target': 't-09-02', 'effort': 0, 'farm': 0, 'wood': 0,
                          'priority': 'Timber', 'statement': 'Forest.'})
        with patch('live.fetch', side_effect=[{'prompt': 'x'}, {'content': bad}, {'prompt': 'x'}, {'content': reply('b', 't-17-04')}]):
            retried = live.choose('unused', 'fake-local', 7, o, time.monotonic() + 10)
        self.assertEqual((retried['source'], len(retried['attempts']), retried['attempts'][0]['error_kind']),
                         ('model', 2, 'target'))
        row2 = fc.record(c, row1['after'], {'b': retried})
        game = e.found(c, [row1, row2])
        w = e.start(game)
        obs = {s: e.observe(game, w, s, 0) for s in e.SEATS}
        season = {s: {'source': 'fallback', 'action': e.fallback(obs[s]),
                      'attempts': [{'input': e.prompt(obs[s]), 'output': '{', 'error': 'schema'}]} for s in e.SEATS}
        turn = e.record(game, w, season, 0)
        r = json.loads(json.dumps(e.make_replay(game, {s: 'fake-local' for s in e.SEATS}, [turn], 'local-models')))
        self.assertTrue(e.verify(r))
        forged = copy.deepcopy(r)
        forged['founding']['rounds'][0]['decisions']['c']['attempts'][-1]['output'] = reply('c', 't-06-04')
        with self.assertRaisesRegex(ValueError, 'not the accepted model response'):
            e.verify(redigest(forged))
        report = mind_report.analyse(r, use_chain_audit=False)
        found = report['founding']
        self.assertEqual(found['model']['decisions'], 5)
        rows = {(x['round'], x['seat']): x for x in found['rows']}
        a = rows[(1, 'a')]
        self.assertEqual((a['control'], a['result'], a['stated_site_topics']), ('model', 'founded', ['proximity', 'water']))
        water = next(x for x in a['fact_checks'] if x['topic'] == 'water')
        self.assertEqual((water['fact'], water['chosen'], water['rank'], water['offered']),
                         ('river_distance', a['site_facts']['water']['river_distance'], water['rank'], 5))
        self.assertEqual(rows[(1, 'b')]['result'], 'lost_draw')
        self.assertEqual(rows[(2, 'b')]['result'], 'founded')
        self.assertEqual(rows[(1, 'd')]['stated_site_topics'], ['spacing'])
        self.assertEqual(found['map_symmetry'], 'asymmetric')
        self.assertEqual(len(found['conflicts']), 1)
        self.assertEqual(found['model']['topics']['water']['mentions'], 1)


class FactChecks(unittest.TestCase):
    def test_rank_against_the_offered_sites(self):
        def site(tile, river, forest):
            return {'tile': tile, 'water': {'river_distance': river}, 'within_2': {'forest': forest, 'plains': 0, 'ridge': 0},
                    'distance_to_candidates': {'x': 5}, 'distance_from_arrival': 0}
        offered = [site('t1', 3, 1), site('t2', None, 4), site('t3', 1, 2)]
        self.assertEqual(mind_report._fact_check('water', offered[0], offered),
                         {'topic': 'water', 'fact': 'river_distance', 'direction': 'lower', 'chosen': 3,
                          'best_offered': 1, 'rank': 2, 'offered': 3, 'chosen_is_best': False})
        self.assertEqual(mind_report._fact_check('water', offered[1], offered)['rank'], 3)
        self.assertEqual(mind_report._fact_check('timber', offered[1], offered)['chosen_is_best'], True)
        self.assertEqual(mind_report._fact_check('timber', offered[0], offered)['rank'], 3)
        self.assertEqual(mind_report.tag_topics('Near the river, away from rival towns'),
                         {'proximity': ['near'], 'spacing': ['away', 'rival*'], 'water': ['river*']})


class UnchangedWithoutTheFields(unittest.TestCase):
    def test_every_shipped_scenario_prepares_without_new_state(self):
        opted = []
        for path in sorted(e.ROOT.glob('scenario*.json')):
            raw = json.loads(path.read_text())
            if 'founding_choice' in raw or 'map_symmetry' in raw:
                opted.append(path.name)
                continue
            c = e.prepare(raw)
            for k in ('founding_choice', 'map_symmetry', 'founding_outcome'):
                self.assertNotIn(k, c, path.name)
                self.assertNotIn(k, e.scenario_state(c), path.name)
            self.assertEqual(e.founding_sites(c), raw.get('founding_positions') or {s: e.tile_id(*e.HOMES[s]) for s in e.SEATS})
        self.assertEqual(opted, ['scenario-full-smoke-founding-choice-asymmetric.json',
                                 'scenario-full-smoke-founding-choice.json',
                                 'scenario-study-founding-choice-asymmetric-seeded-order.json',
                                 'scenario-study-founding-choice-asymmetric.json',
                                 'scenario-study-founding-choice-symmetric-seeded-order.json',
                                 'scenario-study-founding-choice-symmetric.json',
                                 'scenario-study-optional-rules.json'])

    def test_legacy_replay_prompt_and_orders_carry_nothing_new(self):
        c = e.prepare(F.scenario(turns=2))
        r = F.legacy_replay(c)
        for k in ('founding', 'map_symmetry'):
            self.assertNotIn(k, r)
        o = r['turns'][0]['observations']['a']
        self.assertNotIn('found_home', e.allowed_orders(o))
        self.assertNotIn('Before the first season', e.prompt(o))
        self.assertNotEqual(e.fallback(o)['order'], 'found_home')
        self.assertEqual(experiment.preview(c)['starts'], {s: e.tile_id(*e.HOMES[s]) for s in e.SEATS})

    def test_unresolved_choice_fails_closed_and_bad_settings_are_refused(self):
        c = symmetric_config()
        with self.assertRaisesRegex(ValueError, 'resolve the founding rounds first'):
            e.start(c)
        self.assertEqual(experiment.preview(c)['founding_candidates'], c['founding_choice']['candidates'])
        self.assertIsNone(experiment.preview(c)['starts'])
        self.assertEqual(e.prepare(e.scenario_state(c)), c)
        base = F.scenario()
        for value, why in [
                ({'version': 2}, 'founding_choice must be'), ({'version': 1, 'extra': 1}, 'founding_choice must be'),
                ({'version': 1, 'rounds': 5}, 'rounds must be an integer from 1 to 4'),
                ({'version': 1, 'rounds': 0}, 'rounds must be an integer from 1 to 4'),
                ({'version': 1, 'rounds': True}, 'rounds must be an integer'),
                ({'version': 1, 'candidates': ['t-06-04', 't-06-11', 't-17-04']}, 'must list 4-16 distinct'),
                ({'version': 1, 'candidates': ['t-06-04', 't-06-04', 't-06-11', 't-17-04', 't-17-11']}, 'must list 4-16 distinct'),
                ({'version': 1, 'candidates': ['t-06-04', 't-06-11', 't-17-04', 't-17-11', 't-07-05']}, 't-07-05 must be interior plains'),
                ({'version': 1, 'candidates': ['t-06-04', 't-06-11', 't-17-04', 't-17-11', 't-05-04']}, 'closer than 5 tiles'),
                ({'version': 1, 'candidates': ['t-06-04', 't-06-11', 't-17-04', 't-17-11', 't-10-04']},
                 't-06-04 and t-10-04 are closer than 5 tiles'),
                ({'version': 1, 'candidate_set': 'default', 'candidates': F.ASYMMETRIC}, 'differ from the default set'),
                ({'version': 1, 'candidate_set': 'mine'}, 'candidate_set must be default or listed')]:
            with self.assertRaisesRegex(ValueError, why):
                e.prepare({**base, 'founding_choice': value})
        for other in ('founding_positions', 'economic_play', 'lineage'):
            with self.assertRaisesRegex(ValueError, f'founding_choice cannot be combined with {other}'):
                fc.prepare(e.prepare(base), {'version': 1}, {other: {}})
        with patch.object(fc, 'SECOND_SITES', ((5, 3),)):
            with self.assertRaisesRegex(ValueError, 'no default second founding site'):
                e.prepare({**base, 'founding_choice': {'version': 1}})


if __name__ == '__main__':
    unittest.main()
