"""P03: every town's households, housing and workforce reconcile through one worker's move into
a destination job, the job's close, and a return that completes, fails or is cancelled.

Uses the portable job fixture (two seeds): resident-a-0001 trains as an artisan at a, moves to c
in round 15, staffs c's toolworks in round 16 and is asked home in round 22. The return arrives
in round 25 ('returned'), fails in a round-25 drought ('interrupted') or is cancelled by a
('refused'); where the worker stays, the job closes in round 27 when the artisan becomes an elder.
Restart through the interruption is covered by test_portable_jobs.
"""
import unittest
from collections import Counter

import engine
from generations import age_group
from portable_jobs_fixture import CASES, FIRST, PERSON, RETURN, SEEDS, run

HOST_COHORT = {FIRST: 'c-hearth', RETURN: 'a-hearth'}


def ledger(row, seat, key):
    return sum((x.get('deltas') or {}).get(key, 0) for x in row['events'] if x['seat'] == seat)


def placements(world):
    return {k: p for k, p in world['guild_placements'].items() if isinstance(p, dict) and 'status' in p}


class HouseholdLedger(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.runs = {(seed, case): run(seed, case) for seed in SEEDS for case in CASES}

    def test_every_town_reconciles_every_round(self):
        for key, r in self.runs.items():
            for row in r['turns']:
                w, b = row['after'], row['before']
                for s in engine.SEATS:
                    st, cohorts = w['seats'][s], w['society'][s]['cohorts']
                    residents = w['generations'][s]['residents']
                    where = (key, row['turn'], s)
                    self.assertEqual(st['population'], sum(g['population'] for g in cohorts.values()), where)
                    self.assertEqual(Counter(p['cohort'] for p in residents.values()),
                                     Counter({k: g['population'] for k, g in cohorts.items() if g['population']}), where)
                    self.assertEqual({p['place'] for p in residents.values()}, {'home-' + s}, where)
                    self.assertEqual(st['shelter'], sum(g['shelter'] for g in cohorts.values()), where)
                    self.assertEqual(st['open_lodging'], max(0, st['shelter'] - st['population'] - st['lodging_used']), where)
                    self.assertLessEqual(st['workers'], sum(g['worker_base'] for g in cohorts.values()) - st['assigned_groups'], where)
                    for k in ('population', 'workers'):   # every change is a recorded event
                        self.assertEqual(st[k] - b['seats'][s][k], ledger(row, s, k), (where, k))

    def test_each_move_carries_one_person_one_worker_and_one_bed(self):
        for key, r in self.runs.items():
            moves = [(row, x) for row in r['turns'] for x in row['events']
                     if x['kind'] in ('migration_departed', 'migration_arrived')]
            expected = [(15, 'a', 'migration_departed', FIRST), (15, 'c', 'migration_arrived', FIRST)]
            if key[1] == 'returned':
                expected += [(25, 'c', 'migration_departed', RETURN), (25, 'a', 'migration_arrived', RETURN)]
            self.assertEqual([(row['turn'], x['seat'], x['kind'], x['request']) for row, x in moves], expected, key)
            for row, x in moves:
                s, sign = x['seat'], (1 if x['kind'] == 'migration_arrived' else -1)
                where = (key, row['turn'], s)
                self.assertEqual((x['resident'], sorted(x['private_to'])), (PERSON, ['a', 'c']), where)
                self.assertEqual((x['deltas']['population'], x['deltas']['workers']), (sign, sign), where)
                before, after = row['before']['seats'][s], row['after']['seats'][s]
                self.assertEqual(after['population'] - before['population'], sign, where)
                self.assertEqual((after['shelter'], after['open_lodging'] - before['open_lodging']), (before['shelter'], -sign), where)
                if sign == 1:
                    p = row['after']['generations'][s]['residents'][PERSON]
                    self.assertEqual((p['place'], p['cohort'], p['occupation']), ('home-' + s, HOST_COHORT[x['request']], 'artisan'), where)
                    self.assertNotIn(PERSON, row['before']['generations'][s]['residents'], where)
                else:
                    self.assertIn(PERSON, row['before']['generations'][s]['residents'], where)
                    self.assertNotIn(PERSON, row['after']['generations'][s]['residents'], where)

    def test_the_job_is_held_only_by_a_resident_and_closes_with_the_move(self):
        for key, r in self.runs.items():
            staffed, ended = [], []
            for row in r['turns']:
                for x in row['events']:
                    if x['kind'] == 'guild_placement_staffed':
                        staffed.append((row['turn'], x['place'], x['resident']))
                    elif x['kind'] == 'guild_placement_ended':
                        ended.append((row['turn'], x['place'], x.get('reason')))
                for place, p in placements(row['after']).items():
                    if p['status'] == 'active':
                        self.assertIn(p['resident'], row['after']['generations'][p['seat']]['residents'], (key, row['turn'], place))
                        self.assertGreaterEqual(p['until'], row['turn'], (key, row['turn'], place))
            self.assertEqual(staffed, [(16, 'home-c', PERSON), (23, 'home-c', PERSON)], key)
            if key[1] == 'returned':
                self.assertEqual(ended, [(23, 'home-c', None), (25, 'home-c', 'resident_relocated')], key)
                closed = placements(r['turns'][24]['after'])['home-c']
                self.assertEqual((closed['status'], closed['end_turn'], closed['end_reason']), ('ended', 25, 'resident_relocated'))
                for row in r['turns'][24:]:
                    self.assertFalse([p for p in placements(row['after']).values()
                                      if p['status'] == 'active' and p['resident'] == PERSON], (key, row['turn']))
            else:   # the worker stays, and the job closes before its term when the artisan retires
                self.assertEqual(ended, [(23, 'home-c', None), (27, 'home-c', None)], key)
                last = placements(r['turns'][25]['after'])['home-c']
                self.assertEqual((last['status'], last['resident']), ('active', PERSON), key)
                self.assertGreater(last['until'], 27, key)
                aged = [age_group(r['turns'][n - 1]['after']['generations']['c']['residents'][PERSON], n) for n in (26, 27)]
                self.assertEqual(aged, ['adult', 'elder'], key)


if __name__ == '__main__':
    unittest.main()
