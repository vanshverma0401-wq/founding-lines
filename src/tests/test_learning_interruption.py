"""P08: an interrupted school keeps its progress, is paid for once, and every later option it
unlocks moves by exactly the length of the interruption.

Branches of learning_release_fixture from the same scenario and start: 'domestic' builds soil
study then the learning house; 'interrupted' is the same plan with school work stopped in rounds
7 and 8, after one round of school work. The comparison with the received-archive branch ('diffusion') is in test_learning_release.
"""
import json
import unittest

import engine as e
import learning_release_fixture as f

SHIFT = len(f.PAUSE)


def turns_of(r, kind, seat='a'):
    return [t['turn'] for t in r['turns'] for x in t['events'] if x['kind'] == kind and x['seat'] == seat]


def first_offer(r, order):
    return next(t['turn'] for t in r['turns'] if t['observations']['a']['targets'].get(order))


class LearningInterruption(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plain = f.run('domestic')
        cls.paused = f.run('interrupted')

    def test_identical_until_the_pause(self):
        P, Q = self.plain['turns'], self.paused['turns']
        start = f.PAUSE[0]
        self.assertEqual(P[:start - 1], Q[:start - 1])
        self.assertEqual({s for s in e.SEATS if P[start - 1]['decisions'][s] != Q[start - 1]['decisions'][s]}, {'a'})
        self.assertEqual(Q[start - 1]['decisions']['a']['action']['order'], 'none')

    def test_paused_school_keeps_its_progress_and_is_paid_once(self):
        Q = self.paused['turns']
        held = Q[f.PAUSE[0] - 2]['after']['society']['a']['study']
        self.assertEqual((held['id'], held['progress']), (f.SCHOOL, 1))
        for n in f.PAUSE:
            row = Q[n - 1]
            self.assertEqual(row['observations']['a']['targets']['work_study'], [f.SCHOOL], n)
            self.assertEqual(row['after']['society']['a']['study'], held, n)
            self.assertFalse([x for x in row['events'] if x['seat'] == 'a' and x['kind'].startswith('study_')], n)
        for r in (self.plain, self.paused):
            started = [(t['turn'], x['study'], x['deltas']) for t in r['turns'] for x in t['events']
                       if x['seat'] == 'a' and x['kind'] == 'study_started']
            self.assertEqual(started, [(2, 'soil_study', {'timber': -4}), (5, f.SCHOOL, {'timber': -5})])
            self.assertEqual(r['turns'][-1]['after']['society']['a']['capabilities'], ['learning_house', 'soil_study'])
        self.assertEqual([t for t in turns_of(self.paused, 'study_worked')], [3, 6, 9])
        # Study rounds and the paused rounds move timber only by recorded production and event deltas.
        for r in (self.plain, self.paused):
            for row in r['turns'][:12]:
                seen = sum(x['timber'] if x['kind'] == 'production' else (x.get('deltas') or {}).get('timber', 0)
                           for x in row['events'] if x['seat'] == 'a')
                self.assertEqual(row['after']['seats']['a']['timber'] - row['before']['seats']['a']['timber'], seen, row['turn'])
        self.assertEqual((turns_of(self.plain, 'study_completed'), turns_of(self.paused, 'study_completed')), ([4, 8], [4, 10]))

    def test_every_later_option_moves_by_exactly_the_pause(self):
        plain, paused = self.plain, self.paused
        self.assertEqual((first_offer(plain, 'enroll_occupation'), first_offer(paused, 'enroll_occupation')), (9, 9 + SHIFT))
        # The option is lawful only once the school exists: in round 9 one town has it and the other does not.
        self.assertEqual(paused['turns'][8]['observations']['a']['targets']['enroll_occupation'], [])
        for kind in ('occupation_enrolled', 'occupation_completed', 'era_advanced', 'colony_founded'):
            self.assertEqual([n + SHIFT for n in turns_of(plain, kind)], turns_of(paused, kind), kind)
        self.assertEqual(turns_of(plain, 'occupation_completed'), [11, 14, 17])
        a, b = f.summarize(plain), f.summarize(paused)
        for k in ('final_era', 'completed_studies', 'graduations_still_recorded', 'final_population', 'premature_actions'):
            self.assertEqual(a[k], b[k], k)

    def test_exact_restart_inside_the_pause(self):
        cfg = e.prepare(self.paused['scenario'])
        cut = f.PAUSE[0]
        rows = self.paused['turns']
        w = e.resume(cfg, json.loads(json.dumps(rows[:cut])))
        self.assertEqual(w, rows[cut]['before'])
        for row in rows[cut:cut + 6]:
            out = e.record(cfg, w, row['decisions'], row['turn'] - 1)
            self.assertEqual(out, row)
            w = out['after']


if __name__ == '__main__':
    unittest.main()
