"""A03: residents born during the run grow up, join the work-age band and become movable adults.

Uses the existing 61-round life-course fixture (both seeds, no withdrawal). Earlier
tests only checked that births happen; these follow each newborn to adulthood.
"""
import unittest
from collections import Counter

import generations
import vital_records
from a03_life_course_fixture import base, fixture

YOUNG_SEASONS = 8  # the young_until rule every seat observes in generations.rules


def births(replay):
    return [(t['turn'], x['seat'], x['resident']) for t in replay['turns'] for x in t['events'] if x['kind'] == 'vital_birth']


class ComingOfAge(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.runs = {seed: fixture(seed, False) for seed in base.SEEDS}

    def test_rule_seats_observe(self):
        for r in self.runs.values():
            for s, o in r['turns'][0]['observations'].items():
                self.assertEqual(o['generations']['rules']['young_until'], YOUNG_SEASONS, s)

    def test_newborns_grow_up_on_schedule(self):
        for seed, r in self.runs.items():
            T = r['turns']
            grown = 0
            for born, s, pid in births(r):
                first = T[born - 1]['after']['generations'][s]['residents'][pid]
                self.assertEqual((first['entered_from'], first['birth_index'], first['entered_turn']), ('born-in-map', born, born))
                if born + YOUNG_SEASONS > len(T):
                    continue
                for t in T[born - 1:born + YOUNG_SEASONS]:
                    p = t['after']['generations'][s]['residents'][pid]
                    expected = 'young' if t['turn'] < born + YOUNG_SEASONS else 'adult'
                    self.assertEqual(generations.age_group(p, t['after']['turn']), expected, (seed, pid, t['turn']))
                grown += 1
            self.assertGreaterEqual(grown, 25, seed)

    def test_coming_of_age_adds_one_working_place_unless_an_elder_retires(self):
        for seed, r in self.runs.items():
            T = r['turns']
            added = offset = 0
            for born, s, pid in births(r):
                turn = born + YOUNG_SEASONS
                if turn > len(T):
                    continue
                row = T[turn - 1]
                cohort = row['after']['generations'][s]['residents'][pid]['cohort']
                people = [q for q in row['after']['generations'][s]['residents'].values() if q['cohort'] == cohort]
                retiring = [q for q in people if generations.age(q, turn) == vital_records.RULES['retirement_index']]
                changes = [(x['previous'], x['capacity']) for x in row['events']
                           if x.get('seat') == s and x['kind'] == 'vital_work_age_changed' and x['cohort'] == cohort]
                if retiring:
                    self.assertTrue(all(cap <= prev for prev, cap in changes), (seed, pid))
                    offset += 1
                else:
                    self.assertEqual(len(changes), 1, (seed, pid, turn))
                    self.assertEqual(changes[0][1], changes[0][0] + 1, (seed, pid, turn))
                    added += 1
            self.assertGreaterEqual(added, 25, seed)
            self.assertGreaterEqual(offset, 1, seed)

    def test_children_are_never_offered_and_grown_newborns_are(self):
        for seed, r in self.runs.items():
            born = {pid: (s, t) for t, s, pid in births(r)}
            young = grown = 0
            for t in r['turns']:
                for s, o in t['observations'].items():
                    listed = {i.split('@')[0] for v in o['targets'].values() for i in v
                              if isinstance(i, str) and i.startswith('resident-')}
                    for pid in listed & {p for p, (seat, _) in born.items() if seat == s}:
                        person = t['before']['generations'][s]['residents'][pid]
                        if generations.age_group(person, t['before']['turn']) == 'young':
                            young += 1
                        else:
                            grown += 1
            self.assertEqual(young, 0, seed)
            self.assertGreater(grown, 0, seed)

    def test_arrivals_from_outside_the_map_reconcile_with_household_growth(self):
        for seed, r in self.runs.items():
            T = r['turns']
            per_seat = Counter()
            for t in T:
                arrived = Counter((x['seat'], x['cohort']) for x in t['events'] if x['kind'] == 'resident_arrived')
                grown = Counter()
                for x in t['events']:
                    if x['kind'] == 'household_arrival':
                        grown[x['seat'], x['cohort']] += x['deltas']['population']
                self.assertEqual(arrived, grown, (seed, t['turn']))
                for x in t['events']:
                    if x['kind'] != 'resident_arrived':
                        continue
                    s = x['seat']
                    self.assertEqual((x['origin'], x['destination'], x['deltas']), ('outside-map', f'home-{s}', {}))
                    self.assertNotIn(x['resident'], t['before']['generations'][s]['residents'])
                    p = t['after']['generations'][s]['residents'][x['resident']]
                    self.assertEqual((p['entered_from'], p['entered_turn'], p['place'], p['cohort']),
                                     ('outside-map', t['turn'], f'home-{s}', x['cohort']))
                    self.assertEqual(generations.age(p, t['turn']), YOUNG_SEASONS, (seed, x['resident']))
                    per_seat[s] += 1
            self.assertGreater(sum(per_seat.values()), 40, seed)
            self.assertEqual({s: T[-1]['after']['generations'][s]['entries'] for s in per_seat}, dict(per_seat), seed)


if __name__ == '__main__':
    unittest.main()
