import unittest

import engine as e
from group_contest_fixture import FRONT, GID, HOME, TARGET, run


def seat_events(row, kind, seat):
    return [x for x in row['events'] if x.get('seat') == seat and x['kind'] == kind]


class GroupContestChain(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cfg, cls.capture = run('capture')
        _, cls.ceasefire = run('ceasefire')

    def menu(self, replay, turn):
        """Contest targets seat a is offered when choosing in the given round."""
        return replay['turns'][turn - 1]['observations']['a']['targets']['contest']

    def test_shared_history_until_the_contest(self):
        for x, y in zip(self.capture['turns'][:6], self.ceasefire['turns'][:6]):
            self.assertEqual(x['checkpoint_sha256'], y['checkpoint_sha256'])

    def test_recruit_and_training_cost_labor_time_and_provisions(self):
        t = self.capture['turns']
        recruited = seat_events(t[0], 'group_recruited', 'a')
        self.assertEqual(recruited[0]['deltas'], {'food': -4, 'timber': -3, 'workers': -3})
        self.assertEqual(t[0]['after']['seats']['a']['workers'], t[0]['before']['seats']['a']['workers'] - 3)
        self.assertEqual([r['after']['units'][GID]['status'] for r in t[:4]], ['training', 'training', 'training', 'ready'])
        self.assertEqual([r['turn'] for r in t if seat_events(r, 'group_trained', 'a')], [3, 4])
        upkeep = [r['turn'] for r in t if seat_events(r, 'group_upkeep', 'a')]
        self.assertEqual(upkeep, list(range(4, 12)))
        for r in t[3:]:
            self.assertEqual(seat_events(r, 'group_upkeep', 'a')[0]['deltas'], {'food': -1})

    def test_group_is_on_the_map_and_marches(self):
        t = self.capture['turns']
        self.assertIn(GID, t[1]['observations']['a']['units'])
        moves = [(r['turn'], m['tile'], m['target_tile']) for r in t for m in seat_events(r, 'group_moved', 'a')]
        self.assertEqual(moves, [(5, HOME, 't-06-05'), (6, 't-06-05', 't-06-06')])
        self.assertEqual(t[5]['after']['units'][GID]['tile'], 't-06-06')
        for r in t:
            for s in 'bd':
                self.assertNotIn(GID, r['observations'][s]['units'], (r['turn'], s))

    def test_contest_is_offered_only_once_the_group_is_beside_the_outpost(self):
        self.assertEqual(self.capture['turns'][3]['after']['ownership'][FRONT], 'c')
        for turn in range(1, 7):
            self.assertEqual(self.menu(self.capture, turn), [], turn)
        self.assertEqual(self.menu(self.capture, 7), [TARGET])

    def test_capture_changes_territory(self):
        row = self.capture['turns'][6]
        self.assertEqual((row['before']['ownership'][FRONT], row['after']['ownership'][FRONT]), ('c', 'a'))
        self.assertEqual([x['unit'] for x in seat_events(row, 'contested', 'a')], [GID])
        after = self.capture['turns'][7]['observations']
        self.assertIn(FRONT, after['a']['own_tiles'])
        self.assertNotIn(FRONT, after['c']['own_tiles'])

    def test_ceasefire_blocks_the_attack_and_changes_legal_actions(self):
        t = self.ceasefire['turns']
        row = t[6]
        self.assertEqual(row['after']['ownership'][FRONT], 'c')
        self.assertEqual(seat_events(row, 'contested', 'a'), [])
        self.assertEqual(len(seat_events(row, 'ceasefire', 'c')), 1)
        self.assertEqual(len(seat_events(row, 'order_deferred', 'a')), 1)
        self.assertEqual([self.menu(self.ceasefire, n) for n in (8, 9, 10)], [[], [], [TARGET]])
        self.assertEqual([r['after']['ownership'][FRONT] for r in t[6:10]], ['c', 'c', 'c', 'a'])
        self.assertEqual([x['unit'] for x in seat_events(t[9], 'contested', 'a')], [GID])

    def test_exact_restart_before_the_contest(self):
        for replay in (self.capture, self.ceasefire):
            rows = replay['turns']
            self.assertEqual(e.resume(self.cfg, rows[:6]), rows[5]['after'])
            self.assertEqual(e.resume(self.cfg, rows), rows[-1]['after'])


if __name__ == '__main__':
    unittest.main()
