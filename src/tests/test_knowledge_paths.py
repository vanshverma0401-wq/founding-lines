"""A08: competing investments in schooling, a skilled migrant and a ceremony, in one town.

In round 11 town c makes one investment; the three arms are otherwise the same game. Each
investment yields its own lasting capability and the others cannot reproduce it:
  school   - c's own artisan adds a timber while she is an adult, then the trade ends with her;
             a schooled trade cannot be taught on or archived.
  migrant  - a's artisan moves to c (a loses the trade), teaches a local adult, the trade is
             archived, and after both artisans age out the archive trains a successor.
  ceremony - a recurring gathering held every four rounds to the end, recording attendance and
             memory, with no production gain.
Records stay with the town that owns them; every stock closes from recorded events.
"""
import json
import unittest

import engine as e
import generations
import knowledge_paths_fixture as f

ROUNDS = range(1, f.TURNS + 1)
LATER = {12: 'teach_occupation', 13: 'teach_occupation', 14: 'schedule_gathering', 15: 'begin_mentorship',
         16: 'work_mentorship', 17: 'work_mentorship', 18: 'preserve_occupation', 28: 'enroll_archive_successor',
         29: 'teach_archive_successor', 30: 'teach_archive_successor'}
GATHERINGS = [15, 19, 23, 27, 31]
QUIET = ('production', 'meals', 'household_meals', 'overflow', 'spoilage', 'resident_aged', 'household_arrival',
         'household_workforce', 'resident_arrived', 'era_advanced')


def events(row, kind=None, seat=None):
    return [x for x in row['events'] if (kind is None or x['kind'] == kind) and (seat is None or x['seat'] == seat)]


def change(x, k):
    """What one recorded event of a seat says about its stock k."""
    if x['kind'] == 'production':
        return x.get(k, 0) if k in ('food', 'timber') else 0
    if x['kind'] == 'meals':
        return -x['food'] if k == 'food' else 0
    if x['kind'] == 'overflow':
        return -x['food_lost'] if k == 'food' else 0
    return (x.get('deltas') or {}).get(k, 0)


def orders(row):
    return {s: {k: v for k, v in d['action'].items() if k not in ('farm', 'wood')} for s, d in row['decisions'].items()}


def trade_bonus(row, s):
    """Timber produced beyond the seat's own wood work and land: the artisan's contribution."""
    [p] = events(row, 'production', s)
    return p['timber'] - row['decisions'][s]['action']['wood'] - p['timber_from_land']


class KnowledgePaths(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.r = {arm: f.run(arm) for arm in f.ARMS}

    def row(self, arm, n):
        return self.r[arm]['turns'][n - 1]

    def after(self, arm, n=f.TURNS):
        return self.row(arm, n)['after']

    def bonus(self, arm, s='c'):
        return [trade_bonus(self.row(arm, n), s) for n in ROUNDS]

    def adult_artisans(self, arm, n=f.TURNS):
        people = self.after(arm, n)['generations']['c']['residents']
        return sorted(k for k, p in people.items() if p['occupation'] == 'artisan' and generations.age_group(p, n) == 'adult')

    def c_kinds(self, arm, n):
        return [x['kind'] for x in events(self.row(arm, n), seat='c')
                if x['kind'] not in QUIET and not x['kind'].startswith('migration_')]

    def test_arms_differ_by_one_decision(self):
        S = self.r['school']['turns']
        for arm in ('migrant', 'ceremony'):
            X = self.r[arm]['turns']
            self.assertEqual(X[:f.FORK - 1], S[:f.FORK - 1], arm)
            self.assertEqual({s for s in e.SEATS if X[f.FORK - 1]['decisions'][s] != S[f.FORK - 1]['decisions'][s]}, {'c'})
            # Later orders are the same; only the farm and wood split follows each town's workforce.
            for n in range(f.FORK + 1, f.TURNS + 1):
                self.assertEqual(orders(X[n - 1]), orders(S[n - 1]), (arm, n))
        # All three investments are on c's menu at once, in the same observation.
        o = self.row('school', f.FORK)['observations']['c']
        for arm, (order, target, _) in f.INVEST.items():
            self.assertIn(target, o['targets'][order], arm)
            self.assertEqual(self.row(arm, f.FORK)['decisions']['c']['action']['order'], order)
        # Room for a newcomer came from council shelter (round 9). One missed meal per household the
        # same round, from c's own reduced farm work, kept the households from filling it at once.
        [built] = events(self.row('school', 9), 'council_program_delivered', 'c')
        self.assertEqual(built['deltas'], {'council_timber': -4, 'shelter': 2})
        self.assertEqual([x['unfed'] for x in events(self.row('school', 9), 'meals', 'c')], [2])
        self.assertEqual({k: g['missing'] for k, g in self.after('school', 9)['society']['c']['cohorts'].items()},
                         {'c-hearth': 1, 'c-river': 1})

    def test_each_later_order_works_only_where_its_investment_was_made(self):
        done = {
            'school': {12: ['occupation_learned'], 13: ['occupation_completed']},
            'migrant': {15: ['mentorship_started'], 16: ['mentorship_lesson'], 17: ['mentorship_completed'],
                        18: ['archive_succession_preserved'], 28: ['archive_succession_enrolled'],
                        29: ['archive_succession_lesson'],
                        30: ['archive_succession_lesson', 'archive_succession_completed']},
            'ceremony': {14: ['ceremonial_calendar_added'], 15: ['ceremonial_gathering_held']},
        }
        refused = {'teach_occupation': 'education_deferred', 'schedule_gathering': 'heritage_deferred',
                   'begin_mentorship': 'mentorship_deferred', 'work_mentorship': 'mentorship_deferred',
                   'preserve_occupation': 'archive_succession_deferred',
                   'enroll_archive_successor': 'archive_succession_deferred',
                   'teach_archive_successor': 'archive_succession_deferred'}
        for arm in f.ARMS:
            for n, order in LATER.items():
                self.assertEqual(self.row(arm, n)['decisions']['c']['action']['order'], order)
                kinds = [k for k in self.c_kinds(arm, n) if k != 'ceremonial_gathering_held' or n == 15]
                want = done[arm].get(n) or [refused[order]]
                if arm == 'ceremony' and n == 15:
                    want = ['mentorship_deferred', 'ceremonial_gathering_held']
                self.assertEqual(kinds, want, (arm, n))

    def test_school_gives_a_local_trade_that_ends_with_its_holder(self):
        arm = 'school'
        [enrolled] = events(self.row(arm, f.FORK), 'occupation_enrolled', 'c')
        self.assertEqual((enrolled['resident'], enrolled['occupation'], enrolled['deltas']), (f.PUPIL, 'artisan', {'timber': -3}))
        [done] = events(self.row(arm, 13), 'occupation_completed', 'c')
        self.assertEqual(done['resident'], f.PUPIL)
        pupil = self.after(arm)['generations']['c']['residents'][f.PUPIL]
        self.assertEqual((pupil['occupation'], pupil['cohort']), ('artisan', 'c-hearth'))
        self.assertNotIn('occupation_provenance', pupil); self.assertNotIn('migration_lineage', pupil)
        # One timber more each round while she is an adult (rounds 14-27); nothing after she ages out.
        self.assertEqual(self.bonus(arm), [0] * 13 + [1] * 14 + [0] * 5)
        self.assertEqual(generations.age_group(pupil, 27), 'elder')
        # A schooled trade cannot be taught on or archived, so nothing replaces her.
        for n in ROUNDS:
            t = self.row(arm, n)['observations']['c']['targets']
            self.assertEqual((t['begin_mentorship'], t['preserve_occupation'], t['enroll_archive_successor']), ([], [], []), n)
        self.assertEqual(self.after(arm)['archive_succession']['c']['records'], {})
        self.assertEqual(self.adult_artisans(arm), [])
        self.assertEqual([self.after(arm, n)['generations']['c']['era'] for n in (12, 13, f.TURNS)],
                         ['founding', 'scholastic', 'scholastic'])

    def test_a_migrant_moves_the_trade_and_the_archive_keeps_it_past_its_people(self):
        arm = 'migrant'
        [offer] = events(self.row(arm, 10), 'migration_proposed', 'a')
        self.assertEqual((offer['resident'], offer['request'], offer['deltas']), (f.MIGRANT, f.MOVE, {'timber': -1}))
        [left] = events(self.row(arm, 12), 'migration_departed', 'a')
        [came] = events(self.row(arm, 12), 'migration_arrived', 'c')
        self.assertEqual(left['deltas']['population'], -1)
        self.assertEqual((came['deltas']['population'], came['deltas']['food']), (1, -2))
        # a loses its artisan's timber when she leaves; in the other arms a keeps it until she ages out.
        self.assertEqual(self.bonus(arm, 'a'), [0] * 9 + [1] * 3 + [0] * 20)
        for other in ('school', 'ceremony'):
            self.assertEqual(self.bonus(other, 'a'), [0] * 9 + [1] * 18 + [0] * 5, other)
            [back] = events(self.row(other, 14), 'migration_expired', 'a')
            self.assertEqual(back['deltas'], {'timber': 1})
        # She joins a c household and keeps her own heritage; c's household languages do not change.
        her = self.after(arm)['generations']['c']['residents'][f.MIGRANT]
        self.assertEqual((her['cohort'], her['origin_seat'], her['origin_heritage']),
                         ('c-hearth', 'a', {'identity': 'heritage-a-hearth', 'language': 'Rill Notes'}))
        self.assertNotIn(f.MIGRANT, self.after(arm)['generations']['a']['residents'])
        for later in f.ARMS:
            self.assertEqual({k: (g['identity'], g['language']) for k, g in self.after(later)['heritage']['c']['groups'].items()},
                             {'c-hearth': ('heritage-c-hearth', 'Seed Speech'), 'c-river': ('heritage-c-river', 'Lantern Signs')})
        # She teaches resident-c-0001, and that taught trade is archived with its lineage.
        pupil = self.after(arm)['generations']['c']['residents'][f.PUPIL]
        self.assertEqual(pupil['occupation_provenance'],
                         {'id': f.MENTORSHIP, 'mentor': f.MIGRANT, 'place': 'home-c', 'source_move': f.MOVE})
        self.assertEqual([x['deltas'] for x in events(self.row(arm, 15), 'mentorship_started', 'c')], [{'timber': -3}])
        record = self.after(arm)['archive_succession']['c']['records'][f.ARCHIVE]
        self.assertEqual({k: record[k] for k in ('author', 'occupation', 'sealed', 'source_mentor', 'source_course',
                                                 'source_move', 'identity', 'language')},
                         {'author': f.PUPIL, 'occupation': 'artisan', 'sealed': 18, 'source_mentor': f.MIGRANT,
                          'source_course': f.MENTORSHIP, 'source_move': f.MOVE, 'identity': 'heritage-c-hearth',
                          'language': 'Seed Speech'})
        # Both artisans turn elder in round 27. Only then does the archive offer a successor (until
        # one is enrolled), who keeps her own household and heritage.
        offered = [n for n in ROUNDS if self.row(arm, n)['observations']['c']['targets']['enroll_archive_successor']]
        self.assertEqual(offered, [27, 28])
        self.assertEqual([self.adult_artisans(arm, n) for n in (26, 27)], [[f.MIGRANT, f.PUPIL], []])
        heir = self.after(arm)['generations']['c']['residents'][f.SUCCESSOR]
        self.assertEqual((heir['occupation'], heir['cohort'], heir['entered_turn']), ('artisan', 'c-river', 13))
        self.assertEqual(heir['archive_occupation_provenance'], {'archive': f.ARCHIVE, 'author': f.PUPIL, 'finished': 30})
        self.assertEqual(self.adult_artisans(arm), [f.SUCCESSOR])
        # c's extra timber: from the migrant's arrival, a gap after the age-out, back from the archive.
        self.assertEqual(self.bonus(arm), [0] * 12 + [1] * 15 + [0] * 3 + [1] * 2)

    def test_a_ceremony_keeps_a_standing_gathering_without_a_trade(self):
        arm = 'ceremony'
        [work] = events(self.row(arm, f.FORK), 'expressive_work_created', 'c')
        [calendar] = events(self.row(arm, 14), 'ceremonial_calendar_added', 'c')
        self.assertEqual((work['work'], work['deltas']), (f.WORK, {'timber': -2}))
        self.assertEqual(calendar['deltas'], {'food': -2})
        held = [(n, x['attendance'], x['next_turn'], x['deltas']) for n in ROUNDS
                for x in events(self.row(arm, n), 'ceremonial_gathering_held', 'c')]
        self.assertEqual(held, [(n, {'c-hearth': 3, 'c-river': 3}, n + 4, {'food': -1}) for n in GATHERINGS])
        h = self.after(arm)['heritage']['c']
        self.assertEqual(list(h['calendars']), [f.WORK])
        self.assertEqual(h['calendars'][f.WORK]['occurrences'], len(GATHERINGS))
        self.assertEqual({k: g['attendance'] for k, g in h['groups'].items()}, {'c-hearth': 15, 'c-river': 15})
        self.assertEqual([m['kind'] for m in h['memory']],
                         ['expressive_work_created', 'ceremonial_calendar_added'] + ['ceremonial_gathering_held'] * 5)
        self.assertEqual(self.bonus(arm), [0] * f.TURNS)
        self.assertEqual(self.after(arm)['generations']['c']['era'], 'founding')
        for other in ('school', 'migrant'):
            self.assertEqual(self.after(other)['heritage']['c']['calendars'], {}, other)
            self.assertEqual(self.after(other)['heritage']['c']['memory'], [], other)

    def test_end_state_shows_three_different_capabilities(self):
        def summary(arm):
            w = self.after(arm); h = w['heritage']['c']
            return {'adult_artisans': self.adult_artisans(arm), 'archive': sorted(w['archive_succession']['c']['records']),
                    'gatherings': {k: q['occurrences'] for k, q in h['calendars'].items()},
                    'era': w['generations']['c']['era'], 'extra_timber': trade_bonus(self.row(arm, f.TURNS), 'c'),
                    'a_keeps_its_artisan': f.MIGRANT in w['generations']['a']['residents']}
        self.assertEqual({arm: summary(arm) for arm in f.ARMS}, {
            'school': {'adult_artisans': [], 'archive': [], 'gatherings': {}, 'era': 'scholastic', 'extra_timber': 0,
                       'a_keeps_its_artisan': True},
            'migrant': {'adult_artisans': [f.SUCCESSOR], 'archive': [f.ARCHIVE], 'gatherings': {}, 'era': 'scholastic',
                        'extra_timber': 1, 'a_keeps_its_artisan': False},
            'ceremony': {'adult_artisans': [], 'archive': [], 'gatherings': {f.WORK: 5}, 'era': 'founding',
                         'extra_timber': 0, 'a_keeps_its_artisan': True}})

    def test_records_stay_with_the_towns_that_own_them(self):
        c_only = (f.MENTORSHIP, f.ARCHIVE, f.WORK, f.COURSE, f.PUPIL, f.SUCCESSOR, f.COUNCIL)
        for arm in f.ARMS:
            for row in self.r[arm]['turns']:
                n = row['turn']
                for s in ('b', 'd'):
                    seen = json.dumps(row['observations'][s])
                    for needle in c_only + (f.MOVE, f.MIGRANT, 'c-hearth'):
                        self.assertNotIn(needle, seen, (arm, n, s))
                seen = json.dumps(row['observations']['a'])
                for needle in c_only:
                    self.assertNotIn(needle, seen, (arm, n, 'a'))
                for x in row['events']:
                    k = x['kind']
                    if k.startswith('migration_'):
                        self.assertEqual(x['private_to'], ['a', 'c'], (arm, n, k))
                    if k.startswith(('mentorship_', 'archive_succession_', 'heritage_', 'ceremonial_', 'expressive_')):
                        self.assertEqual(x['private_to'], [x['seat']], (arm, n, k))
        # a, the other party to the move, sees its own request and where its resident went, nothing more.
        req = self.row('migrant', 13)['observations']['a']['migration']['requests'][f.MOVE]
        self.assertEqual((req['status'], req['host_cohort'], req['resident']), ('completed', 'c-hearth', f.MIGRANT))
        # c sees its own records.
        o = self.row('migrant', f.TURNS)['observations']['c']
        self.assertIn(f.ARCHIVE, o['archive_succession']['records'])
        self.assertIn(f.WORK, self.row('ceremony', f.TURNS)['observations']['c']['heritage']['calendars'])

    def test_stocks_change_only_through_recorded_events(self):
        for arm in f.ARMS:
            for row in self.r[arm]['turns']:
                for s in ('a', 'c'):
                    mine = events(row, seat=s)
                    for k in ('food', 'timber', 'population', 'shelter', 'workers'):
                        self.assertEqual(row['after']['seats'][s][k] - row['before']['seats'][s][k],
                                         sum(change(x, k) for x in mine), (arm, row['turn'], s, k))
                    self.assertEqual(len(row['after']['generations'][s]['residents']), row['after']['seats'][s]['population'])
            # Nobody is created or lost by the move: a and c together hold the same people in every arm.
            self.assertEqual(sum(self.after(arm)['seats'][s]['population'] for s in 'ac'), 34, arm)

    def test_exact_restart_around_the_fork_the_move_and_the_age_out(self):
        for arm in f.ARMS:
            r = self.r[arm]; cfg = e.prepare(r['scenario']); rows = r['turns']
            for cut in (f.FORK - 1, f.FORK, 14, 17, 27, 29):
                w = e.resume(cfg, json.loads(json.dumps(rows[:cut])))
                self.assertEqual(w, rows[cut]['before'], (arm, cut))
                for row in rows[cut:cut + 2]:
                    out = e.record(cfg, w, row['decisions'], row['turn'] - 1)
                    self.assertEqual(out, row, (arm, cut, row['turn']))
                    w = out['after']
            self.assertEqual(f.run(arm, 27)['replay_sha256'], r['replay_sha256'], arm)


if __name__ == '__main__':
    unittest.main()
