"""A04 paired control: the relocation-turn shortage with and without town services.

The existing A04 test runs the shortage only with sanitation and variety distribution
both on. This pairs every service arm (sanitation on/off x distribution on/off) with
the same arm under the round-8 shortage, so the shortage's effect is measured against a
matched calm run, including the arm with no services at all. Fictional game indices only.
"""
import itertools
import json
import unittest

import engine
from a04_quality_fixture import COHORTS, REQUEST, SEEDS, fixture
from household_stress_fixture import MIGRANT

ARMS = list(itertools.product((1, 0), (1, 0)))  # (sanitation, distribute)
CAP = 12


def select(t, kind, seat='c'):
    return [x for x in t['events'] if x['kind'] == kind and x['seat'] == seat]


def strain(r, turn):
    return [r['turns'][turn - 1]['after']['welfare']['c']['cohorts'][g]['strain'] for g in COHORTS]


class ShortageControl(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.runs = {(seed, san, dist, dry): fixture(seed, bool(san), bool(dist), shortage=bool(dry))
                    for seed in SEEDS for san, dist in ARMS for dry in (0, 1)}

    def pairs(self):
        for seed in SEEDS:
            for san, dist in ARMS:
                yield (seed, san, dist), self.runs[seed, san, dist, 0], self.runs[seed, san, dist, 1]

    def test_paired_arms_share_history_until_the_shortage(self):
        for key, calm, dry in self.pairs():
            self.assertEqual(calm['turns'][:7], dry['turns'][:7], key)
            self.assertNotEqual(calm['turns'][7]['events'], dry['turns'][7]['events'], key)

    def test_shortage_fails_the_relocation_whatever_the_services(self):
        for key, calm, dry in self.pairs():
            for r, failed in ((calm, False), (dry, True)):
                t8 = r['turns'][7]
                m, = select(t8, 'meals')
                q = t8['after']['migration']['requests'][REQUEST]
                if failed:
                    self.assertEqual((m['unfed'], q['status']), (2, 'failed'), key)
                    self.assertEqual(q['failure_codes'], ['household_meals_unmet', 'private_arrival_stock'], key)
                    self.assertEqual(select(t8, 'migration_failed', 'a')[0]['deltas'], {'timber': 1}, key)
                    self.assertNotIn(MIGRANT, t8['after']['generations']['c']['residents'], key)
                else:
                    self.assertEqual((m['unfed'], q['status']), (0, 'completed'), key)
                    self.assertIn(MIGRANT, t8['after']['generations']['c']['residents'], key)

    def test_only_the_host_cohort_differs_in_size(self):
        for key, calm, dry in self.pairs():
            sizes = {}
            for name, r in (('calm', calm), ('dry', dry)):
                t8 = r['turns'][7]
                cohorts = t8['after']['society']['c']['cohorts']
                people = t8['after']['generations']['c']['residents'].values()
                for g in COHORTS:
                    self.assertEqual(sum(p['cohort'] == g for p in people), cohorts[g]['population'], key)
                sizes[name] = {g: (cohorts[g]['population'], cohorts[g]['missing']) for g in COHORTS}
            self.assertEqual(sizes['calm'], {'c-hearth': (9, 0), 'c-river': (9, 0)}, key)
            self.assertEqual(sizes['dry'], {'c-hearth': (8, 1), 'c-river': (9, 1)}, key)

    def test_shortage_adds_one_strain_point_in_every_arm(self):
        for (seed, san, dist), calm, dry in self.pairs():
            before = strain(calm, 7)
            self.assertEqual(strain(dry, 7), before)
            self.assertEqual([d - c for c, d in zip(strain(calm, 8), strain(dry, 8))], [1, 1], (seed, san, dist))
            events = {x['cohort']: x for x in select(dry['turns'][7], 'household_variety_strain')}
            self.assertEqual(sorted(events), sorted(COHORTS))
            for g, prior in zip(COHORTS, before):
                x = events[g]
                self.assertEqual((x['strain_before'], x['sanitation_buffer']), (prior, bool(san)), (seed, san, dist, g))
            self.assertEqual([events[g]['regular_meals'] for g in COHORTS], [7, 8])

    def test_sanitation_keeps_the_gap_while_the_cap_hides_it(self):
        for (seed, san, dist), calm, dry in self.pairs():
            end_calm, end_dry = strain(calm, 18), strain(dry, 18)
            if san:
                self.assertEqual([d - c for c, d in zip(end_calm, end_dry)], [1, 1], (seed, dist))
                self.assertTrue(all(v < CAP for v in end_dry))
            else:
                self.assertEqual((end_calm, end_dry), ([CAP, CAP], [CAP, CAP]), (seed, dist))
                first = lambda r: next(n for n in range(8, 19) if strain(r, n) == [CAP, CAP])
                self.assertEqual(first(dry), 10, (seed, dist))
                self.assertGreater(first(calm), first(dry), (seed, dist))

    def test_town_service_strain_rises_on_the_shortage_turn_only_without_sanitation(self):
        for (seed, san, dist), calm, dry in self.pairs():
            for r, short in ((calm, False), (dry, True)):
                t8, t9 = r['turns'][7:9]
                hits = select(t8, 'public_service_strain')
                if short and not san:
                    x, = hits
                    self.assertEqual((x['strain_before'], x['strain_after'], x['sanitation']), (0, 1, False))
                    y, = select(t9, 'public_service_strain')
                    self.assertEqual((y['strain_before'], y['strain_after']), (1, 0))
                else:
                    self.assertEqual(hits, [], (seed, san, dist, short))

    def test_unserviced_shortage_arm_restarts_exactly(self):
        for seed in SEEDS:
            r = self.runs[seed, 0, 0, 1]
            c = engine.prepare(r['scenario'])
            for n in (7, 8):
                w = json.loads(json.dumps(engine.resume(c, r['turns'][:n])))
                for old in r['turns'][n:]:
                    new = engine.record(c, w, old['decisions'], old['turn'] - 1)
                    self.assertEqual(new, old)
                    w = new['after']


if __name__ == '__main__':
    unittest.main()
