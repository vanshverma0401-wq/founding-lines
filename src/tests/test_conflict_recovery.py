"""A10: one contest taken or defended, then displacement, ratified peace and restored civilian service.

Same game in three arms (conflict_recovery_fixture): taken and defended differ only in whether a's
group guards t-06-06 in round 11; taken and one_sided differ only in c's round-14 pact confirmation.
"""
import json
import unittest

import engine as e
from conflict_recovery_fixture import (CLIENT, CONFIRM, CONTEST, GUARD, HOME, LATER, OTHER, RAID, SITE, run)

PACT = 'pact-ac'


def events(row, seat, kind):
    return [x for x in row['events'] if x['seat'] == seat and x['kind'] == kind]


def site(row):
    z = row['after']['recovery']['sites'][SITE]
    return z['owner'], z['administration'], z['status'], z['delegates_location']


def client(row, s='a'):
    return row['observations'][s]['service_continuity']['clients'].get(CLIENT)


class ConflictRecovery(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.runs = {arm: run(arm) for arm in ('taken', 'defended', 'one_sided')}
        cls.taken = cls.runs['taken'][1]['turns']
        cls.held = cls.runs['defended'][1]['turns']
        cls.lone = cls.runs['one_sided'][1]['turns']
        cls.cost = cls.runs['taken'][0]['rules']['cost_effort_timber']['contest'][1]

    def test_the_arms_split_on_one_order_each(self):
        self.assertEqual(self.taken[:CONTEST - 1], self.held[:CONTEST - 1])
        d1, d2 = self.taken[CONTEST - 1]['decisions'], self.held[CONTEST - 1]['decisions']
        self.assertEqual({s for s in e.SEATS if d1[s] != d2[s]}, {'a'})
        self.assertEqual((d1['a']['action']['order'], d2['a']['action']['order']), ('none', 'guard'))
        self.assertEqual(self.taken[:CONFIRM - 1], self.lone[:CONFIRM - 1])
        d1, d2 = self.taken[CONFIRM - 1]['decisions'], self.lone[CONFIRM - 1]['decisions']
        self.assertEqual({s for s in e.SEATS if d1[s] != d2[s]}, {'c'})
        # Before the contest a's group stands on the outpost it is about to lose or keep.
        before = self.taken[CONTEST - 1]['before']
        self.assertEqual((before['units'][GUARD]['tile'], before['units'][GUARD]['status']), (SITE, 'ready'))
        self.assertEqual(before['ownership'][SITE], 'a')
        self.assertEqual(site(self.taken[CONTEST - 2]), ('a', 'a', 'served', SITE))

    def test_the_same_contest_is_won_unguarded_and_defended_under_guard(self):
        won, held = self.taken[CONTEST - 1], self.held[CONTEST - 1]
        taken, = events(won, 'c', 'contested')
        self.assertEqual((taken['owner_before'], taken['owner_after'], taken['unit']), ('a', 'c', RAID))
        self.assertEqual(won['after']['ownership'][SITE], 'c')
        guard, = events(held, 'a', 'group_guarding')
        self.assertEqual(guard['unit'], GUARD)
        stopped, = events(held, 'c', 'contest_defended')
        self.assertEqual((stopped['target_tile'], stopped['score'], stopped['defense'], stopped['deltas']), (SITE, 6, 9, {}))
        self.assertFalse(events(held, 'c', 'contested'))
        # Only the successful claim is charged; the defended one moves no land or timber.
        self.assertEqual(won['before']['seats']['c'], held['before']['seats']['c'])
        self.assertEqual(held['after']['seats']['c']['timber'] - won['after']['seats']['c']['timber'], self.cost)
        for row in self.held[6:]:
            self.assertEqual(row['after']['ownership'][SITE], 'a', row['turn'])
            self.assertFalse([x for x in row['events'] if x['kind'].startswith(('civic_', 'civilian_', 'recovery_'))
                              and x['kind'] != 'civilian_delegation_assigned'], row['turn'])
        for row in self.held[CONTEST - 1:]:
            self.assertEqual(site(row), ('a', 'a', 'served', SITE), row['turn'])
        # The capture neither removes nor converts a's group standing on the tile.
        self.assertEqual(won['after']['units'][GUARD]['seat'], 'a')
        self.assertEqual(won['after']['units'][GUARD]['tile'], SITE)

    def test_capture_splits_ownership_from_administration_and_sends_the_delegation_home(self):
        T = self.taken
        t = T[CONTEST - 1]
        suspended, = events(t, 'c', 'civic_administration_suspended')
        self.assertEqual((suspended['target_seat'], suspended['former_status']), ('a', 'served'))
        moved, = events(t, 'a', 'civilian_delegation_relocated')
        self.assertEqual((moved['tile'], moved['target_tile'], moved['people']), (SITE, HOME, 2))
        # Relocation records where the existing delegation is; it creates or removes no one.
        for s in 'ac':
            self.assertEqual(t['after']['seats'][s]['population'], t['before']['seats'][s]['population'], s)
        self.assertEqual([site(r) for r in T[CONTEST - 1:15]],
                         [('c', None, 'suspended', HOME)] * 2 + [('c', None, 'restoring', HOME)] * 2 + [('c', 'c', 'reopened', HOME)])
        funded, = events(T[12], 'c', 'civic_recovery_funded')
        self.assertEqual((funded['completion'], funded['deltas']), (15, {'food': -3, 'timber': -2}))
        reopened, = events(T[14], 'c', 'civic_services_reopened')
        self.assertEqual(reopened['tile'], SITE)
        for row in T[14:]:
            self.assertEqual(site(row), ('c', 'c', 'reopened', HOME), row['turn'])
        # The displaced household keeps its record and sees who controls and who administers.
        for n, admin, access in ((12, None, False), (13, None, False), (16, 'c', False), (17, 'c', True), (20, 'c', True)):
            rec = client(T[n - 1])
            self.assertEqual((rec['status'], rec['current_controller'], rec['effective_administrator'], rec['access_available']),
                             ('registered', 'c', admin, access), n)
        self.assertEqual(client(T[CONTEST - 1])['seat'], 'a')
        # Outsiders, who never surveyed the tile, see neither the site nor the client record.
        for row in T:
            for s in 'bd':
                self.assertEqual(row['observations'][s]['service_continuity']['clients'], {}, (row['turn'], s))
                self.assertEqual(row['observations'][s]['recovery']['sites'], {}, (row['turn'], s))

    def test_peace_needs_both_confirmations_and_then_bars_the_next_contest(self):
        T = self.taken
        first, = events(T[12], 'a', 'recovery_pact_confirmed')
        self.assertEqual(first['pact'], PACT)
        self.assertEqual(T[12]['after']['recovery']['pacts'][PACT]['confirmed'], ['a'])
        self.assertNotIn('ratified_turn', T[12]['after']['recovery']['pacts'][PACT])
        self.assertEqual(T[12]['after']['treaties'], [])
        self.assertEqual(T[13]['observations']['c']['targets']['contest'], [RAID + '@' + OTHER])
        t = T[CONFIRM - 1]
        second, = events(t, 'c', 'recovery_pact_confirmed')
        ratified, = events(t, 'a', 'recovery_pact_ratified')
        self.assertEqual((second['pact'], ratified['pact'], ratified['target_seat']), (PACT, PACT, 'c'))
        self.assertEqual(t['after']['recovery']['pacts'][PACT], {'id': PACT, 'parties': ['a', 'c'], 'confirmed': ['a', 'c'],
                                                                'created_turn': 13, 'ratified_turn': CONFIRM})
        self.assertEqual(t['after']['treaties'], [{'id': PACT, 'parties': ['a', 'c'], 'start_turn': CONFIRM}])
        for row in T[CONFIRM:]:
            self.assertEqual(row['observations']['c']['targets']['contest'], [], row['turn'])
            self.assertEqual(row['after']['treaties'], t['after']['treaties'], row['turn'])
        late = T[LATER - 1]
        self.assertEqual(late['decisions']['c']['action']['target'], RAID + '@' + OTHER)
        refused, = events(late, 'c', 'order_deferred')
        self.assertEqual(refused['order'], 'contest')
        self.assertEqual(late['after']['ownership'][OTHER], 'a')
        self.assertEqual(late['after']['seats']['c']['timber'] - late['before']['seats']['c']['timber'],
                         events(late, 'c', 'production')[0]['timber'])
        # One confirmation is not a peace: the same order then takes a's second outpost.
        L = self.lone
        self.assertEqual(L[-1]['after']['recovery']['pacts'][PACT]['confirmed'], ['a'])
        self.assertFalse([r['turn'] for r in L if r['after']['treaties']])
        self.assertIn(RAID + '@' + OTHER, L[LATER - 1]['observations']['c']['targets']['contest'])
        taken, = events(L[LATER - 1], 'c', 'contested')
        self.assertEqual((taken['target_tile'], taken['owner_before'], taken['owner_after']), (OTHER, 'a', 'c'))
        # In the defended arm a plain treaty does the same job.
        H = self.held
        signed, = events(H[12], 'a', 'treaty_signed')
        self.assertEqual(signed['offer'], 'offer-012-c')
        self.assertEqual(H[11]['observations']['c']['targets']['contest'], [RAID + '@' + SITE])
        self.assertEqual(H[13]['observations']['c']['targets']['contest'], [])
        self.assertEqual(events(H[LATER - 1], 'c', 'order_deferred')[0]['order'], 'contest')
        self.assertEqual(H[-1]['after']['ownership'][SITE], 'a')

    def test_service_returns_only_through_the_ratified_peace(self):
        T, L, H = self.taken, self.lone, self.held
        passed, = events(T[15], 'c', 'service_pass_authorized')
        self.assertEqual((passed['client'], passed['private_to']), (CLIENT, ['a', 'c']))
        self.assertEqual(T[15]['observations']['c']['targets']['authorize_service_pass'], [CLIENT])
        grant, = events(T[16], 'c', 'service_grant_delivered')
        self.assertEqual((grant['receipt']['admin'], grant['receipt']['recipient'], grant['receipt']['term']), ('c', 'a', CONTEST))
        self.assertEqual(grant['transfers'], {'c': {'timber': -2}, 'a': {'shelter': 1}})
        self.assertEqual(T[16]['after']['seats']['a']['shelter'] - T[16]['before']['seats']['a']['shelter'], 1)
        # Without c's confirmation the same orders are refused and a's household is never served again.
        self.assertEqual(L[15]['observations']['c']['targets']['authorize_service_pass'], [])
        for n in (16, 17):
            refused, = events(L[n - 1], 'c', 'service_continuity_deferred')
            self.assertEqual((refused['private_to'], refused['deltas']), (['c'], {}), n)
        self.assertFalse([r['turn'] for r in L[CONTEST:] if client(r)['access_available']])
        self.assertEqual([g['admin'] for g in L[-1]['after']['service_continuity']['grants']], ['a'])
        self.assertEqual([(g['turn'], g['admin']) for g in T[-1]['after']['service_continuity']['grants']], [(10, 'a'), (17, 'c')])
        self.assertEqual([(g['turn'], g['admin']) for g in H[-1]['after']['service_continuity']['grants']], [(10, 'a'), (14, 'a')])
        # The extra shelter is lived in: a ends one resident larger where the service came back.
        end = {arm: r[1]['turns'][-1]['after']['seats']['a'] for arm, r in self.runs.items()}
        self.assertEqual({arm: (x['shelter'], x['population']) for arm, x in end.items()},
                         {'taken': (18, 17), 'defended': (18, 17), 'one_sided': (17, 16)})
        for arm, (_, r) in self.runs.items():
            for row in r['turns']:
                for s in e.SEATS:
                    st = row['after']
                    self.assertEqual(len(st['generations'][s]['residents']), st['seats'][s]['population'], (arm, row['turn'], s))

    def test_restart_reproduces_owners_access_and_obligations(self):
        for arm, (cfg, r) in self.runs.items():
            for cut in (CONTEST - 1, CONFIRM - 1, 16):
                w = e.resume(cfg, json.loads(json.dumps(r['turns'][:cut])))
                self.assertEqual(w, r['turns'][cut]['before'], (arm, cut))
                for row in r['turns'][cut:]:
                    out = e.record(cfg, w, row['decisions'], row['turn'] - 1)
                    self.assertEqual(out, row, (arm, row['turn']))
                    w = out['after']
        self.assertEqual(run('taken', resume_at=CONFIRM - 1)[1]['turns'], self.taken)


if __name__ == '__main__':
    unittest.main()
