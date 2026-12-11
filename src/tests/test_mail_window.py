"""P09 optional mail window, on an authored 30-round game of letters (mail_window_fixture).

The same orders are played with "mail_window": 8 and without the field. Checks:
- the window's boundary rounds, for the sender and the recipient
- the private lapse event
- the full letter kept in the replay
- outsiders never seeing a letter
- a contact made by a letter outliving it
- shorter prompt text over the long game
- exact restart across lapses
- nothing changing when the field is absent
"""
import copy
import json
import unittest
from pathlib import Path

import diplomacy
import engine
import mail_window_fixture as fx
import mind_report
import completion_contract_audit as audit

ROOT = Path(__file__).resolve().parents[1]
N = fx.WINDOW
PARTIES = ('a', 'c')
OUTSIDERS = ('b', 'd')
# note id -> (sent round, sender, recipient)
LETTERS = {fx.note_id(t, s): (t, s, to) for t, (s, to) in fx.NOTES.items()}


def marker(nid):
    sent, sender, _ = LETTERS[nid]
    return f'MW{sent:02d}{sender}'


def obs(r, turn, seat):
    return r['turns'][turn - 1]['observations'][seat]


def mail(r, turn, seat):
    return obs(r, turn, seat)['diplomacy']['mail']


def lapse_round(nid):
    return LETTERS[nid][0] + 1 + N


class MailWindowGame(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.r = fx.game()
        cls.r0 = fx.game(None)
        cls.c = engine.prepare(cls.r['scenario'])

    def test_fixture_is_the_intended_game(self):
        self.assertEqual(self.r['scenario']['mail_window'], 8)
        self.assertNotIn('mail_window', self.r0['scenario'])
        self.assertEqual(len(self.r['turns']), fx.TURNS)
        self.assertTrue(self.r['complete'])
        # Six letters lapse inside the game, so every party/boundary pair below is exercised.
        self.assertEqual(sorted(n for n in LETTERS if lapse_round(n) <= fx.TURNS),
                         ['note-003-a', 'note-005-c', 'note-013-c', 'note-016-a', 'note-018-c', 'note-020-a'])

    def test_field_is_checked_and_stored(self):
        base = fx.spec(None)
        for bad in (0, -1, 101, True, False, 8.0, '8', None, [8]):
            with self.subTest(bad=bad):
                with self.assertRaisesRegex(ValueError, 'mail_window must be a whole number of rounds from 1 to 100'):
                    engine.prepare({**base, 'mail_window': bad})
        for off in ({k: v for k, v in base.items() if k != 'diplomacy'}, {**base, 'diplomacy': False}):
            with self.assertRaisesRegex(ValueError, 'mail_window requires diplomacy'):
                engine.prepare({**off, 'mail_window': 8})
        for good in (1, 8, 100):
            c = engine.prepare({**base, 'mail_window': good})
            self.assertEqual((c['mail_window'], engine.scenario_state(c)['mail_window']), (good, good))
        self.assertIn('mail_window', engine.SCENARIO_FIELDS)
        self.assertNotIn('mail_window', engine.prepare(base))
        self.assertNotIn('mail_window', engine.scenario_state(engine.prepare(base)))

    def test_letter_is_shown_from_delivery_to_delivery_plus_n_minus_1_for_both_parties(self):
        final = self.r['turns'][-1]['after']['diplomacy']['mail']
        boundaries = 0
        for nid, (sent, sender, to) in LETTERS.items():
            delivered = sent + 1
            self.assertEqual(final[nid]['deliver_turn'], delivered)
            for seat in (sender, to):
                self.assertNotIn(nid, mail(self.r, sent, seat), (nid, seat))
                for turn in range(delivered, min(delivered + N, fx.TURNS + 1)):
                    self.assertEqual(mail(self.r, turn, seat).get(nid), final[nid], (nid, seat, turn))
                    self.assertIn(marker(nid), engine.prompt(obs(self.r, turn, seat)))
                for turn in range(delivered + N, fx.TURNS + 1):
                    self.assertNotIn(nid, mail(self.r, turn, seat), (nid, seat, turn))
                    text = engine.prompt(obs(self.r, turn, seat))
                    self.assertNotIn(marker(nid), text, (nid, seat, turn))
                    self.assertNotIn(nid, text, (nid, seat, turn))
                if delivered + N <= fx.TURNS:
                    boundaries += 1
        self.assertEqual(boundaries, 12)
        for seat in PARTIES:  # the first letter, spelled out: delivered round 4, last shown 11, gone 12
            self.assertIn('note-003-a', mail(self.r, 4, seat))
            self.assertIn('note-003-a', mail(self.r, 11, seat))
            self.assertNotIn('note-003-a', mail(self.r, 12, seat))

    def test_each_lapse_is_one_event_private_to_the_two_parties(self):
        seen = {}
        for t in self.r['turns']:
            for e in t['events']:
                if e['kind'] != 'note_lapsed':
                    continue
                self.assertNotIn(e['note'], seen)
                seen[e['note']] = t['turn']
                rec = t['before']['diplomacy']['mail'][e['note']]
                self.assertEqual((e['seat'], e['target_seat']), (rec['to'], rec['from']))
                self.assertEqual(e['private_to'], sorted({rec['from'], rec['to']}))
        self.assertEqual(seen, {n: lapse_round(n) for n in LETTERS if lapse_round(n) <= fx.TURNS})
        self.assertFalse([e for t in self.r0['turns'] for e in t['events'] if e['kind'] == 'note_lapsed'])

    def test_replay_keeps_every_full_letter(self):
        final = self.r['turns'][-1]['after']['diplomacy']['mail']
        self.assertEqual(final, self.r0['turns'][-1]['after']['diplomacy']['mail'])
        self.assertEqual(sorted(final), sorted(LETTERS))
        for nid, (sent, sender, to) in LETTERS.items():
            self.assertEqual((final[nid]['from'], final[nid]['to'], final[nid]['body']),
                             (sender, to, fx.body(sent, sender)))
        self.assertTrue(engine.verify(json.loads(json.dumps(self.r))))

    def test_outsiders_never_see_a_letter_or_its_lapse(self):
        for t in self.r['turns']:
            for seat in OUTSIDERS:
                o = t['observations'][seat]
                self.assertEqual(o['diplomacy']['mail'], {})
                text = engine.prompt(o)
                for nid in LETTERS:
                    self.assertNotIn(nid, text)
                    self.assertNotIn(marker(nid), text)
            for e in t['events']:
                if 'note' in e:
                    self.assertEqual(e['private_to'], list(PARTIES))

    def test_contact_made_by_a_letter_outlives_the_letter(self):
        names = self.c['names']
        for t in self.r['turns']:  # Copperford never finds Alderbank on the map
            self.assertNotIn('a', t['before']['diplomacy']['contacts']['c'])
            self.assertNotIn('a', t['observations']['c']['diplomacy']['contacts'])
        self.assertEqual(obs(self.r, 3, 'c')['contacts'], {})
        for turn in range(12, 17):  # no letter from Alderbank in Copperford's view
            o = obs(self.r, turn, 'c')
            self.assertFalse([m for m in o['diplomacy']['mail'].values() if m['from'] == 'a'], turn)
            self.assertEqual(o['contacts'], {'a': names['a']}, turn)
            for kind in ('contact', 'send_note', 'offer_covenant', 'offer_food', 'offer_timber', 'offer_treaty', 'peace'):
                self.assertIn('a', o['targets'][kind], (turn, kind))
        sent = [(e['kind'], e.get('note')) for e in self.r['turns'][12]['events']]
        arrived = [(e['kind'], e.get('note')) for e in self.r['turns'][13]['events']]
        self.assertIn(('note_sent', 'note-013-c'), sent)
        self.assertIn(('note_arrived', 'note-013-c'), arrived)

    def test_window_changes_only_what_old_letters_show(self):
        def plain(events):
            return [{k: v for k, v in e.items() if k != 'id'} for e in events if e['kind'] != 'note_lapsed']
        self.assertEqual(len(self.r['turns']), len(self.r0['turns']))
        for t, t0 in zip(self.r['turns'], self.r0['turns']):
            self.assertEqual((t['before'], t['after'], t['checkpoint_sha256'], t['decisions']),
                             (t0['before'], t0['after'], t0['checkpoint_sha256'], t0['decisions']))
            self.assertEqual(plain(t['events']), plain(t0['events']))
            for s in engine.SEATS:
                o, o0 = copy.deepcopy(t['observations'][s]), copy.deepcopy(t0['observations'][s])
                self.assertEqual(o['diplomacy']['rules'].pop('mail_window'), N)
                shown = {k: v for k, v in o0['diplomacy'].pop('mail').items() if t['turn'] < v['deliver_turn'] + N}
                self.assertEqual(o['diplomacy'].pop('mail'), shown, (t['turn'], s))
                self.assertEqual(o, o0, (t['turn'], s))

    def test_prompt_text_is_shorter_over_a_long_game(self):
        def lengths(r, seat):
            return [len(engine.prompt(t['observations'][seat])) for t in r['turns']]
        rule = {lengths(self.r, s)[i] - lengths(self.r0, s)[i] for s in OUTSIDERS for i in range(fx.TURNS)}
        self.assertEqual(len(rule), 1)  # outsiders pay only the constant cost of stating the rule
        cost = rule.pop()
        self.assertGreater(cost, 0)
        for s in PARTIES:
            on, off = lengths(self.r, s), lengths(self.r0, s)
            self.assertEqual([x - y for x, y in zip(on[:11], off[:11])], [cost] * 11)  # nothing lapsed yet
            self.assertTrue(all(x < y for x, y in zip(on[11:], off[11:])), (s, on, off))
            self.assertLess(sum(on), sum(off))
            self.assertLess(on[-1], off[-1])
            self.assertEqual((len(mail(self.r, fx.TURNS, s)), len(mail(self.r0, fx.TURNS, s))), (4, len(LETTERS)))

    def test_prompt_states_the_window_only_when_set(self):
        on, off = obs(self.r, 1, 'a'), obs(self.r0, 1, 'a')
        self.assertIn(diplomacy.window_prompt(N), engine.prompt(on))
        self.assertIn('for 8 rounds, counting its delivery round', diplomacy.window_prompt(8))
        self.assertIn('for 1 round, counting', diplomacy.window_prompt(1))
        self.assertNotIn('leaves both records', engine.prompt(off))
        self.assertEqual(off['diplomacy']['rules'], diplomacy.RULES)
        self.assertEqual(on['diplomacy']['rules'], {**diplomacy.RULES, 'mail_window': N})

    def test_exact_restart_across_the_lapse(self):
        for k in (11, 12, 13, 14):  # checkpoints around the round-12 and round-14 lapses
            with self.subTest(checkpoint=k):
                held = json.loads(json.dumps(self.r['turns'][:k]))
                w = engine.resume(self.c, held)
                again = fx.play(self.c, w, held)
                self.assertEqual(again, self.r['turns'])
                r2 = engine.make_replay(self.c, {s: 'Authored fixture' for s in engine.SEATS}, again,
                                        'scripted', self.r['runtime'])
                self.assertEqual(r2['replay_sha256'], self.r['replay_sha256'])

    def test_replay_check_rejects_a_missing_lapse_or_a_lapsed_letter_still_shown(self):
        def resealed(r):
            r['replay_sha256'] = engine.digest({k: v for k, v in r.items() if k != 'replay_sha256'})
            return r
        dropped = json.loads(json.dumps(self.r))
        dropped['turns'][11]['events'] = [e for e in dropped['turns'][11]['events'] if e['kind'] != 'note_lapsed']
        with self.assertRaisesRegex(ValueError, 'differs from deterministic resolution at turn 12'):
            engine.verify(resealed(dropped))
        shown = json.loads(json.dumps(self.r))
        late = shown['turns'][11]
        late['observations']['c']['diplomacy']['mail']['note-003-a'] = late['before']['diplomacy']['mail']['note-003-a']
        with self.assertRaisesRegex(ValueError, 'differs from deterministic resolution at turn 12'):
            engine.verify(resealed(shown))
        tiles = {t['id'] for t in self.r['tiles']}
        with self.assertRaisesRegex(ValueError, 'message shown after its mail window'):
            audit.check_observation(late['observations']['c'], late['before'], 'c', tiles, N)
        with self.assertRaisesRegex(ValueError, 'a party still saw the note in the round it lapsed'):
            audit.check_diplomacy_transitions(late)
        swapped = json.loads(json.dumps(self.r['turns'][11]))
        e = next(x for x in swapped['events'] if x['kind'] == 'note_lapsed')
        e['seat'], e['target_seat'] = e['target_seat'], e['seat']
        with self.assertRaisesRegex(ValueError, 'lapsed note has inconsistent timing or peer'):
            audit.check_diplomacy_transitions(swapped)
        audit.check_diplomacy_transitions(self.r['turns'][11])

    def test_whole_run_audit_finds_a_leak_on_its_own(self):
        """With engine re-resolution switched off, the audit's own window check still finds the leak."""
        class Unverified:
            def __getattr__(self, name):
                return getattr(engine, name)

            def verify(self, r):
                return True
        leaked = json.loads(json.dumps(self.r))
        late = leaked['turns'][11]
        late['observations']['c']['diplomacy']['mail']['note-003-a'] = late['before']['diplomacy']['mail']['note-003-a']
        leaked['replay_sha256'] = engine.digest({k: v for k, v in leaked.items() if k != 'replay_sha256'})
        self.assertTrue(audit.replay(json.loads(json.dumps(self.r)), Unverified()))
        with self.assertRaisesRegex(ValueError, 'c: message shown after its mail window'):
            audit.replay(leaked, Unverified())

    def test_whole_run_audit_and_mind_report(self):
        for r in (self.r, self.r0):
            self.assertTrue(audit.replay(r, engine))
        on, off = mind_report.analyse(self.r), mind_report.analyse(self.r0)
        self.assertEqual(sorted(on), sorted(off))
        for k in on:
            if k not in ('replay_sha256', 'scenario_sha256'):
                self.assertEqual(on[k], off[k], k)
        row = next(x for x in on['rows'] if (x['round'], x['seat']) == (13, 'c'))
        self.assertEqual((row['order'], row['target'], row['target_listed'], row['outcome']),
                         ('send_note', 'a', True, 'completed'))

    def test_absent_field_keeps_every_letter_in_view(self):
        for seat in PARTIES:
            self.assertEqual(sorted(mail(self.r0, fx.TURNS, seat)), sorted(LETTERS))
        for name in ('scripted-society.json', 'scripted-covenant-terms.json'):
            with self.subTest(replay=name):
                stored = json.loads((ROOT / 'replays' / name).read_text())
                self.assertNotIn('mail_window', stored['scenario'])
                self.assertTrue(any(e['kind'] == 'note_arrived' for t in stored['turns'] for e in t['events']))
                self.assertTrue(engine.verify(stored))


class MailWindowEdges(unittest.TestCase):
    def test_one_round_window_shows_a_letter_only_in_its_delivery_round(self):
        r = fx.game(1)
        for nid, (sent, sender, to) in LETTERS.items():
            for seat in (sender, to):
                shown = [t['turn'] for t in r['turns'] if nid in t['observations'][seat]['diplomacy']['mail']]
                self.assertEqual(shown, [sent + 1], (nid, seat))
            lapsed = [t['turn'] for t in r['turns'] for e in t['events'] if e['kind'] == 'note_lapsed' and e['note'] == nid]
            self.assertEqual(lapsed, [sent + 2] if sent + 2 <= fx.TURNS else [])
        self.assertTrue(audit.replay(r, engine))

    def test_window_with_the_recent_history_policy(self):
        spec = {**fx.spec(2), 'observation_policy': {'schema_version': 1, 'recent_per_category': 2}}
        c = engine.prepare(spec)
        rs = fx.play(c, engine.start(c), [])
        for t in rs:
            for s in engine.SEATS:
                for nid, m in t['observations'][s]['diplomacy']['mail'].items():
                    self.assertLess(t['turn'], m['deliver_turn'] + 2, (t['turn'], s, nid))
        r = engine.make_replay(c, {s: 'Authored fixture' for s in engine.SEATS}, rs, 'scripted')
        self.assertTrue(engine.verify(r))


if __name__ == '__main__':
    unittest.main()
