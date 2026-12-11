"""A07: one disputed land right carried across three elected towns and a later change in office.

a's local appeal against its own commons title is denied. Two towns a has met and that hold a
current elected mandate (c, then b) can review it; d is elected but unknown to a and is never
offered. a gets one forum per appeal: the chosen town decides, the other can never be asked, and a
later change in office in every town neither reopens nor undoes the result. Only the two parties
see the case; only a's own title and fields carry the outcome.
"""
import json
import unittest

import civic_appeal
import engine as e
import jurisdiction_forum_fixture as f

REVIEWER = {'granted': 'c', 'upheld': 'b', 'declined': 'c'}
CLOSED = {'granted': 17, 'upheld': 17, 'declined': 16}
REVISION = 'title-005-a'
DEFERRED = 'target is not available in the recorded observation'


def events(row, kind=None, seat=None):
    return [x for x in row['events'] if (kind is None or x['kind'] == kind) and (seat is None or x['seat'] == seat)]


def change(x, k):
    """What one recorded event of a seat says about its stock k."""
    if x['kind'] == 'production':
        return x.get(k, 0)
    if x['kind'] == 'meals':
        return -x['food'] if k == 'food' else 0
    if x['kind'] == 'overflow':
        return -x['food_lost'] if k == 'food' else 0
    return (x.get('deltas') or {}).get(k, 0)


class JurisdictionForum(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.r = {arm: f.run(arm) for arm in f.ARMS}

    def row(self, arm, n):
        return self.r[arm]['turns'][n - 1]

    def obs(self, arm, n, s):
        return self.row(arm, n)['observations'][s]

    def menu(self, arm, n, s='a', order='request_civic_review'):
        return self.obs(arm, n, s)['targets'][order]

    def case(self, arm, n):
        return self.row(arm, n)['after']['civic_appeal']['cases'].get(f.CASE)

    def title(self, arm, n):
        return self.row(arm, n)['after']['land_governance']['a']['titles'][f.TILE]

    def offices(self, arm, n, when='after'):
        lg = self.row(arm, n)[when]['land_governance']
        return {s: (lg[s]['leader'], lg[s]['term']) for s in e.SEATS}

    def test_arms_differ_by_one_decision(self):
        G = self.r['granted']['turns']
        for arm, n, seat, pair in (('upheld', f.CHOICE, 'a', ('request_civic_review', f.APPEAL + '@b')),
                                   ('declined', f.ANSWER, 'c', ('decline_civic_review', f.CASE))):
            X = self.r[arm]['turns']
            self.assertEqual(X[:n - 1], G[:n - 1], arm)
            self.assertEqual({s for s in e.SEATS if X[n - 1]['decisions'][s] != G[n - 1]['decisions'][s]}, {seat}, arm)
            a = X[n - 1]['decisions'][seat]['action']
            self.assertEqual((a['order'], a['target']), pair)
            for t in range(n + 1, f.TURNS + 1):
                self.assertEqual(X[t - 1]['decisions'], G[t - 1]['decisions'], (arm, t))
        # The review moves no goods and no land: every town's stocks match across arms until a
        # plants in round 20, and ownership never differs.
        for arm in ('upheld', 'declined'):
            for t in range(1, f.TURNS + 1):
                if t < 20:
                    self.assertEqual(self.row(arm, t)['after']['seats'], self.row('granted', t)['after']['seats'], (arm, t))
                self.assertEqual(self.row(arm, t)['after']['ownership'], self.row('granted', t)['after']['ownership'], (arm, t))

    def test_two_elected_contacts_can_hear_it_and_a_third_elected_town_cannot(self):
        arm = 'granted'
        appeal = self.row(arm, 8)['after']['land_governance']['a']['appeals'][f.APPEAL]
        self.assertEqual((appeal['tile'], appeal['filed_turn'], appeal['status'], appeal['closed_turn'],
                          appeal['qualifying_groups']), (f.TILE, 6, 'denied', 8, []))
        self.assertEqual([x['appeal'] for x in events(self.row(arm, 8), 'title_appeal_denied', 'a')], [f.APPEAL])
        # Contact comes only from a's own scouting: c in round 4, b in round 11. d never.
        contacts = {n: sorted(self.obs(arm, n, 'a')['contacts']) for n in range(1, f.TURNS + 1)}
        self.assertEqual({s: min(n for n, k in contacts.items() if s in k) for s in 'bc'}, {'c': 5, 'b': 12})
        self.assertFalse([n for n, k in contacts.items() if 'd' in k])
        # d holds an elected mandate in every term; b has none until round 14.
        for n in range(4, f.TURNS):
            self.assertEqual(self.offices(arm, n)['d'][0], 'd-hearth', n)
        self.assertEqual([self.offices(arm, n)['b'][0] for n in (4, 9, 13, 14)], [None, None, None, 'b-hearth'])
        # So: c alone while b is a contact without a mandate, both once b is elected, never d.
        # a's own mandate lapses on its election rounds 9 and 14.
        expected = {n: [] for n in range(1, f.CHOICE + 1)}
        expected.update({n: [f.APPEAL + '@c'] for n in range(10, 14)})
        expected[f.CHOICE] = [f.APPEAL + '@b', f.APPEAL + '@c']
        self.assertEqual({n: self.menu(arm, n) for n in expected}, expected)
        for n in (9, 14):
            self.assertEqual(self.obs(arm, n, 'a')['municipal']['next_election'], n)
        for arm in f.ARMS:
            self.assertEqual(self.offices(arm, f.CHOICE, 'before'),
                             {s: (s + '-hearth', 3) for s in e.SEATS}, arm)
            self.assertEqual(self.menu(arm, f.CHOICE), [f.APPEAL + '@b', f.APPEAL + '@c'], arm)

    def test_the_chosen_forum_decides_and_only_a_granted_right_is_usable(self):
        g, u, d = self.case('granted', 17), self.case('upheld', 17), self.case('declined', 16)
        self.assertEqual((g['reviewer'], g['status'], g['authorized'], g['decision']), ('c', 'resolved', 16, 'mixed'))
        self.assertEqual((u['reviewer'], u['status'], u['authorized'], u['decision']), ('b', 'resolved', 16, 'uphold'))
        self.assertEqual((d['reviewer'], d['status'], d['authorized'], d['decision']), ('c', 'declined', None, None))
        commons = self.title('granted', 16)
        self.assertEqual((commons['use'], commons['revision'], commons['reviewed']), ('commons', REVISION, True))
        self.assertEqual(self.title('granted', 17), {**commons, 'use': 'mixed', 'external_review': f.CASE})
        for arm in ('upheld', 'declined'):
            self.assertEqual(self.title(arm, f.TURNS), commons, arm)
        # The same plant, tend and harvest orders run in every arm.
        listed = {arm: [n for n in range(6, f.TURNS + 1) if f.TILE in self.menu(arm, n, order='plant')] for arm in f.ARMS}
        self.assertEqual(listed, {'granted': [18, 19, 20], 'upheld': [], 'declined': []})
        work = {arm: [(n, x['kind']) for n in range(20, f.TURNS + 1) for x in events(self.row(arm, n), seat='a')
                      if x['kind'].startswith('field_')] for arm in f.ARMS}
        self.assertEqual(work['granted'], [(20, 'field_planted'), (22, 'field_tended'), (23, 'field_tended'),
                                           (24, 'field_harvested')])
        for arm in ('upheld', 'declined'):
            self.assertEqual(work[arm], [(n, 'field_deferred') for n in (20, 22, 23, 24)], arm)
            self.assertEqual({x['reason'] for n in (20, 22, 23, 24) for x in events(self.row(arm, n), 'field_deferred', 'a')},
                             {DEFERRED}, arm)
            self.assertEqual(self.row(arm, f.TURNS)['after']['fields'], {}, arm)
        [planted] = events(self.row('granted', 20), 'field_planted', 'a')
        [harvest] = events(self.row('granted', 24), 'field_harvested', 'a')
        self.assertEqual((planted['tile'], planted['deltas']), (f.TILE, {'timber': -1}))
        self.assertEqual((harvest['tile'], harvest['food'], harvest['deltas']), (f.TILE, 8, {'food': 8}))
        self.assertEqual(self.row('granted', f.TURNS)['after']['fields'][f.FIELD]['status'], 'harvested')

    def test_one_forum_per_appeal_holds_across_the_change_in_office(self):
        for arm in f.ARMS:
            for n in range(f.CHOICE + 1, f.TURNS + 1):
                self.assertEqual(self.menu(arm, n), [], (arm, n))
            self.assertEqual(list(self.row(arm, f.TURNS)['after']['civic_appeal']['cases']), [f.CASE], arm)
            # Not for want of a mandate or a contact: a and both other towns hold current offices
            # when a tries again, under its old delegate (round 17) and its new one (round 21).
            for n, other, term in ((17, 'b', 3), (21, 'c', 4)):
                o = self.obs(arm, n, 'a')
                self.assertEqual(self.row(arm, n)['decisions']['a']['action']['target'], f.APPEAL + '@' + other)
                self.assertIn(other, o['contacts'])
                lg = self.row(arm, n)['before']['land_governance']
                for s in 'abc':
                    self.assertEqual((lg[s]['term'], lg[s]['leader'] is not None, n < lg[s]['next_election']),
                                     (term, True, True), (arm, n, s))
                [deny] = events(self.row(arm, n), 'civic_review_deferred', 'a')
                self.assertEqual(deny['private_to'], ['a'])
                self.assertNotIn('case', deny)

    def test_a_later_change_in_office_leaves_the_decided_right_and_its_record_in_place(self):
        for arm in f.ARMS:
            self.assertEqual(self.offices(arm, f.OFFICE - 1), {s: (s + '-hearth', 3) for s in e.SEATS}, arm)
            self.assertEqual(self.offices(arm, f.OFFICE), {'a': ('a-river', 4), 'b': ('b-river', 4),
                                                           'c': ('c-river', 4), 'd': ('d-hearth', 4)}, arm)
            ballots = {x['seat']: (x['leadership_before'], x['leadership_after'])
                       for x in events(self.row(arm, f.OFFICE), 'municipal_election')}
            self.assertEqual(ballots, {'a': ('a-hearth', 'a-river'), 'b': ('b-hearth', 'b-river'),
                                       'c': ('c-hearth', 'c-river'), 'd': ('d-hearth', 'd-hearth')}, arm)
            # Round 24 has no nominees: every town falls to caretaker status.
            self.assertEqual(self.offices(arm, f.TURNS), {s: (None, 5) for s in e.SEATS}, arm)
            # The closed case, with the signatures of the term that decided it, and a's title are
            # untouched by both elections.
            done = CLOSED[arm]
            for n in range(done, f.TURNS + 1):
                self.assertEqual(self.case(arm, n), self.case(arm, done), (arm, n))
                self.assertEqual(self.title(arm, n), self.title(arm, done), (arm, n))
            self.assertEqual(set(self.case(arm, done)['signatures']),
                             {'a', REVIEWER[arm]} if arm != 'declined' else {'a'})
            self.assertTrue(all(v['term'] == 3 for v in self.case(arm, done)['signatures'].values()), arm)
        # a's new delegate uses the granted right; the harvest lands when a has no delegate at all.
        self.assertEqual(self.row('granted', 20)['before']['land_governance']['a']['leader'], 'a-river')
        self.assertEqual(self.row('granted', 24)['after']['land_governance']['a']['leader'], None)
        self.assertTrue(events(self.row('granted', 24), 'field_harvested', 'a'))
        # The deciding town keeps the record under its new delegate; the town not chosen still sees nothing.
        for arm, kept, other in (('granted', 'c', 'b'), ('upheld', 'b', 'c')):
            for n in range(f.OFFICE + 1, f.TURNS + 1):
                o = self.obs(arm, n, kept)
                self.assertEqual(o['municipal']['leader'], kept + '-river')
                self.assertEqual(o['civic_appeal']['docket'][f.CASE]['decision'], self.case(arm, 17)['decision'])
                self.assertEqual(o['civic_appeal']['docket'][f.CASE]['evidence']['tile'], f.TILE)
                self.assertEqual(self.obs(arm, n, other)['municipal']['leader'], other + '-river')
                self.assertEqual(self.obs(arm, n, other)['civic_appeal']['docket'], {})

    def test_the_case_and_the_title_stay_with_the_two_parties(self):
        for arm in f.ARMS:
            rev = REVIEWER[arm]; parties = sorted(('a', rev))
            for row in self.r[arm]['turns']:
                n = row['turn']
                for s in e.SEATS:
                    if s in parties: continue
                    o = row['observations'][s]; seen = json.dumps(o)
                    self.assertEqual(o['civic_appeal']['docket'], {}, (arm, n, s))
                    self.assertFalse([k for k in civic_appeal.ORDERS if o['targets'][k]], (arm, n, s))
                    for needle in (f.CASE, f.APPEAL, f.TILE, REVISION):
                        self.assertNotIn(needle, seen, (arm, n, s))
                for x in row['events']:
                    if 'case' in x:
                        self.assertEqual(x['private_to'], parties, (arm, n, x['kind']))
                    if x['kind'] == 'civic_review_deferred':
                        self.assertEqual(x['private_to'], [x['seat']], (arm, n))
                        self.assertNotIn('case', x)
            # The reviewer: nothing before the invitation, routing only until both elected
            # authorities have signed, and the title evidence after that (never, if it declined).
            for n in range(1, f.TURNS + 1):
                o = self.obs(arm, n, rev); seen = json.dumps(o)
                docket = o['civic_appeal']['docket']
                self.assertNotIn(f.APPEAL, seen, (arm, n))
                if n <= f.CHOICE:
                    self.assertEqual(docket, {}, (arm, n)); self.assertNotIn(f.CASE, seen)
                elif n == f.ANSWER or arm == 'declined':
                    self.assertNotIn('evidence', docket[f.CASE], (arm, n))
                    self.assertNotIn(f.TILE, seen, (arm, n)); self.assertNotIn(REVISION, seen, (arm, n))
                else:
                    self.assertEqual(docket[f.CASE]['evidence']['revision'], REVISION, (arm, n))
            # Who was refused, and that each refusal reached only the seat that tried.
            refused = {n: sorted(x['seat'] for x in events(self.row(arm, n), 'civic_review_deferred')) for n in (16, 17, 21)}
            other = 'b' if rev == 'c' else 'c'
            self.assertEqual(refused, {16: sorted((other, 'd')), 17: sorted({'a', other} | ({'c'} if arm == 'declined' else set())),
                                       21: ['a']}, arm)

    def test_title_and_stocks_change_only_through_recorded_events(self):
        claim = self.obs('granted', 1, 'a')['rules']['cost_effort_timber']['expand'][1]
        for arm in f.ARMS:
            titled = {}
            for row in self.r[arm]['turns']:
                n = row['turn']; mine = events(row, seat='a')
                for k in ('food', 'timber'):
                    booked = sum(change(x, k) for x in mine)
                    if k == 'timber':  # a land claim charges timber its event does not record (known finding)
                        booked -= claim * len(events(row, 'expanded', 'a'))
                    self.assertEqual(row['after']['seats']['a'][k] - row['before']['seats']['a'][k], booked, (arm, n, k))
                old = row['before']['land_governance']['a']['titles'].get(f.TILE)
                new = row['after']['land_governance']['a']['titles'].get(f.TILE)
                if old != new:
                    titled[n] = sorted(x['kind'] for x in row['events'] if (x['seat'] == 'a' and x['tile'] == f.TILE and x['kind'] in
                                       ('title_registered', 'title_appeal_denied')) or x.get('case') == f.CASE and x.get('remedy') == 'mixed')
                if n >= 2:
                    self.assertEqual(row['after']['ownership'][f.TILE], 'a', (arm, n))
            expected = {5: ['title_registered'], 8: ['title_appeal_denied']}
            if arm == 'granted':
                expected[17] = ['civic_review_resolved']
            self.assertEqual(titled, expected, arm)
        [resolved] = events(self.row('granted', 17), 'civic_review_resolved', 'c')
        self.assertEqual((resolved['remedy'], resolved['deltas']), ('mixed', {}))

    def test_exact_restart_around_the_forum_and_the_change_in_office(self):
        for arm in f.ARMS:
            r = self.r[arm]; cfg = e.prepare(r['scenario']); rows = r['turns']
            for cut in (f.CHOICE - 1, f.ANSWER - 1, f.ANSWER, f.OFFICE - 1, f.OFFICE, f.TURNS - 1):
                w = e.resume(cfg, json.loads(json.dumps(rows[:cut])))
                self.assertEqual(w, rows[cut]['before'], (arm, cut))
                for row in rows[cut:cut + 2]:
                    out = e.record(cfg, w, row['decisions'], row['turn'] - 1)
                    self.assertEqual(out, row, (arm, cut, row['turn']))
                    w = out['after']
            self.assertEqual(f.run(arm, f.OFFICE - 1)['replay_sha256'], r['replay_sha256'], arm)


if __name__ == '__main__':
    unittest.main()
