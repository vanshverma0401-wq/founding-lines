"""A12: early schooling or not, the eras that follow, and what each era can and cannot do.

Same start in two arms (era_capability_fixture), checked on the development condition and on three
held-out seeds with a held-out drought calendar that were declared before the fixture was first run.
"""
import json
import unittest

import engine as e
from era_capability_fixture import CHARTER, CONDITIONS, DEVELOPMENT, HELD_OUT, SPLIT, run
from learning_release_fixture import OUTPOST

GROWER_BONUS = list(range(12, 28))       # first grower graduates in round 11; both growers turn 32 in round 27
ARTISAN_BONUS = [15, 16, 17, 18, 20, 21]  # artisan graduates in round 14, turns 32 in round 21; no wood worked in 19


def events(row, kind, seat='a'):
    return [x for x in row['events'] if x['seat'] == seat and x['kind'] == kind]


def bonuses(cfg, T):
    """Output beyond labour, season, land and study, read from each round's own production record."""
    food, wood = [], []
    for i, row in enumerate(T):
        p, = events(row, 'production')
        food.append(p['food'] - p['farm'] * e.season(cfg, i)[1] - p['food_from_land'] - p['food_from_study'])
        wood.append(p['timber'] - row['decisions']['a']['action']['wood'] - p['timber_from_land'])
    return food, wood


def rounds(values):
    return [i + 1 for i, v in enumerate(values) if v]


class EraCapability(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.runs = {(seed, arm): run(arm, seed, droughts) for seed, droughts in CONDITIONS
                    for arm in ('schooled', 'unschooled')}

    def each(self):
        for seed, _ in CONDITIONS:
            yield seed, self.runs[seed, 'schooled'], self.runs[seed, 'unschooled']

    def test_held_out_conditions_are_declared_distinct_and_differ_in_play(self):
        self.assertEqual(len(HELD_OUT), 3)
        dev_seed, dev_droughts = DEVELOPMENT[0]
        dev_cfg, dev = self.runs[dev_seed, 'schooled']
        for seed, droughts in HELD_OUT:
            cfg, r = self.runs[seed, 'schooled']
            self.assertNotEqual(seed, dev_seed)
            self.assertNotEqual(set(droughts), set(dev_droughts))
            self.assertTrue(r['runtime']['held_out'])
            self.assertGreater(sum(a != b for a, b in zip(cfg['tiles'], dev_cfg['tiles'])), 100, seed)
            self.assertNotEqual([t['after']['seats']['a']['food'] for t in r['turns']],
                                [t['after']['seats']['a']['food'] for t in dev['turns']], seed)
        self.assertFalse(dev['runtime']['held_out'])

    def test_arms_share_the_start_and_split_only_on_schooling(self):
        for seed, (_, s), (_, u) in self.each():
            self.assertEqual(s['turns'][:SPLIT - 1], u['turns'][:SPLIT - 1], seed)
            d1, d2 = s['turns'][SPLIT - 1]['decisions'], u['turns'][SPLIT - 1]['decisions']
            self.assertEqual({k for k in e.SEATS if d1[k] != d2[k]}, {'a'}, seed)
            self.assertEqual((d1['a']['action']['order'], d2['a']['action']['order']), ('enroll_occupation', 'none'), seed)

    def test_schooling_moves_the_era_and_two_towns_alone_do_not(self):
        for seed, (_, s), (_, u) in self.each():
            S, U = s['turns'], u['turns']
            grads = [(r['turn'], x['occupation']) for r in S for x in events(r, 'occupation_completed')]
            self.assertEqual(grads, [(11, 'grower'), (14, 'artisan'), (17, 'grower')], seed)
            eras = [(r['turn'], x['prior_era'], x['era']) for r in S for x in events(r, 'era_advanced')]
            self.assertEqual(eras, [(11, 'founding', 'scholastic'), (21, 'scholastic', 'networked')], seed)
            for T in (S, U):
                self.assertEqual([r['turn'] for r in T if events(r, 'colony_founded')], [21], seed)
            self.assertFalse([r['turn'] for r in U if events(r, 'era_advanced')], seed)
            self.assertEqual({r['after']['generations']['a']['era'] for r in U}, {'founding'}, seed)
            self.assertEqual(len({p['place'] for p in U[-1]['after']['generations']['a']['residents'].values()}), 2, seed)

    def test_only_the_networked_era_can_charter_an_institution(self):
        for seed, (_, s), (_, u) in self.each():
            S, U = s['turns'][CHARTER - 1], u['turns'][CHARTER - 1]
            self.assertEqual(S['observations']['a']['targets']['charter_network_site'],
                             [OUTPOST + '@provisions_club', OUTPOST + '@reading_room'], seed)
            self.assertEqual(U['observations']['a']['targets']['charter_network_site'], [], seed)
            self.assertEqual(S['decisions']['a'], U['decisions']['a'], seed)
            opened, = events(S, 'network_service_chartered')
            self.assertEqual((opened['institution'], opened['service'], opened['maintained_until'], opened['deltas']),
                             (OUTPOST, 'reading_room', 27, {'timber': -3}), seed)
            refused, = events(U, 'network_service_deferred')
            self.assertEqual((refused['order'], refused['private_to'], refused['deltas']), ('charter_network_site', ['a'], {}), seed)
            self.assertEqual(U['after']['civic_network']['charters'], {}, seed)
            self.assertEqual(U['after']['seats']['a']['timber'] - U['before']['seats']['a']['timber'],
                             events(U, 'production')[0]['timber'], seed)

    def test_trained_adults_raise_output_until_they_become_elders(self):
        for seed, (cfg, s), (_, u) in self.each():
            food, wood = bonuses(cfg, s['turns'])
            self.assertEqual((rounds(food), set(food)), (GROWER_BONUS, {0, 1}), seed)
            self.assertEqual((rounds(wood), set(wood)), (ARTISAN_BONUS, {0, 1}), seed)
            self.assertEqual(bonuses(cfg, u['turns']), ([0] * 30, [0] * 30), seed)
            # The bonus stops exactly when the last adult of the trade turns 32; the era label does not.
            for trade, last in (('grower', GROWER_BONUS[-1]), ('artisan', ARTISAN_BONUS[-1])):
                for n, expect in ((last, True), (last + 1, False)):
                    before = s['turns'][n - 1]['before']
                    ages = [before['turn'] - p['birth_index'] for p in before['generations']['a']['residents'].values()
                            if p['occupation'] == trade]
                    self.assertEqual(any(8 <= x < 32 for x in ages), expect, (seed, trade, n, ages))
            end = s['turns'][-1]['after']['generations']['a']
            self.assertEqual(end['era'], 'networked', seed)
            self.assertEqual(sorted(p['occupation'] for p in end['residents'].values() if p['occupation']),
                             ['artisan', 'grower', 'grower'], seed)

    def test_the_two_investments_pay_off_differently(self):
        for seed, (_, s), (_, u) in self.each():
            total = lambda T, k: sum(events(r, 'production')[0][k] for r in T)
            self.assertEqual(total(s['turns'], 'food') - total(u['turns'], 'food'), len(GROWER_BONUS), seed)
            # Unschooled labour cut 2 more timber a round through schooling; the artisan gave 6 back.
            self.assertEqual(total(u['turns'], 'timber') - total(s['turns'], 'timber'), 2 * 9 - len(ARTISAN_BONUS), seed)
            fees = sum(-x['deltas'].get('timber', 0) for r in s['turns'] for x in r['events'] if x['seat'] == 'a'
                       and x['kind'] in ('occupation_enrolled', 'network_service_chartered'))
            self.assertEqual(fees, 3 * 3 + 3, seed)
            self.assertEqual(u['turns'][-1]['after']['seats']['a']['timber'] - s['turns'][-1]['after']['seats']['a']['timber'],
                             2 * 9 - len(ARTISAN_BONUS) + fees, seed)
            self.assertEqual(s['turns'][-1]['after']['seats']['a']['population'],
                             u['turns'][-1]['after']['seats']['a']['population'], seed)

    def test_exact_restart_on_development_and_held_out_conditions(self):
        for seed, droughts in (DEVELOPMENT[0], HELD_OUT[0]):
            for arm in ('schooled', 'unschooled'):
                cfg, r = self.runs[seed, arm]
                for cut in (SPLIT - 1, CHARTER - 1):
                    w = e.resume(cfg, json.loads(json.dumps(r['turns'][:cut])))
                    self.assertEqual(w, r['turns'][cut]['before'], (seed, arm, cut))
                self.assertEqual(run(arm, seed, droughts, resume_at=CHARTER - 1)[1]['turns'], r['turns'], (seed, arm))


if __name__ == '__main__':
    unittest.main()
