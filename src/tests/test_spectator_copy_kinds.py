"""The spectator copy keeps the public map events and statuses the engine actually records.

Its allowlist named road_built, settlement_founded, settlement_grown and project_started, which this engine
never records, so a finished road or a founded colony never reached a spectator copy."""
import copy
import json
from pathlib import Path
import tempfile
import unittest

import event_privacy
import release_acceptance_archive as checker
import replay_archive as r

ROOT = Path(__file__).resolve().parents[1]
PUBLIC_KEYS = {'kind', 'seat', 'target_seat', 'tile', 'target_tile'}


def replay(name):
    return json.loads((ROOT / 'replays' / name).read_text())


def events(data, kind):
    return [(t['turn'], e) for t in data['turns'] for e in t['events'] if e['kind'] == kind]


def statuses(turns, table, status):
    total = 0
    for t in turns:
        rows = t['after'].get(table, {})
        total += sum(1 for v in (rows.values() if isinstance(rows, dict) else rows) if v.get('status') == status)
    return total


class SpectatorCopyKinds(unittest.TestCase):
    def test_the_added_kinds_are_ones_any_town_can_see_on_the_map(self):
        self.assertEqual(r.ENGINE_MAP_EVENTS, {'road_completed', 'road_worn', 'colony_founded', 'group_guarding',
                                               'group_disbanded', 'port_closed', 'port_reopened'})
        self.assertLessEqual(r.ENGINE_MAP_EVENTS, r.PUBLIC_EVENTS)
        self.assertLessEqual(r.ENGINE_MAP_EVENTS, event_privacy.PUBLIC)
        # The earlier names stay allowed, so a copy of an older record is unchanged.
        self.assertLessEqual({'road_built', 'settlement_founded', 'settlement_grown', 'project_started'}, r.PUBLIC_EVENTS)

    def test_the_whole_list_is_pinned_and_holds_no_kind_that_is_one_towns_own_business(self):
        self.assertEqual(r.PUBLIC_EVENTS, {
            'field_planted', 'field_tended', 'field_harvested', 'project_completed', 'project_started',
            'cargo_dispatched', 'cargo_delivered', 'freight_dispatched', 'freight_delivered',
            'group_moved', 'group_recruited', 'group_trained', 'contested', 'contest_defended', 'expanded',
            'road_built', 'port_opened', 'settlement_founded', 'settlement_grown', 'scout_moved',
            'road_completed', 'road_worn', 'colony_founded', 'group_guarding', 'group_disbanded', 'port_closed', 'port_reopened'})
        self.assertEqual(r.PUBLIC_EVENTS & event_privacy.SELF, set())
        self.assertEqual(r.PUBLIC_EVENTS & event_privacy.BASIN, set())

    def test_finished_and_worn_roads_founded_colonies_and_guarding_groups_reach_the_copy(self):
        cases = (('scripted-civic.json', 'road_completed'), ('scripted-civic.json', 'road_worn'),
                 ('scripted-infrastructure.json', 'colony_founded'), ('scripted-completion.json', 'group_guarding'))
        for name, kind in cases:
            with self.subTest(name=name, kind=kind):
                data = replay(name)
                source = events(data, kind)
                self.assertTrue(source)
                _, turns = r.public_projection(data)
                copied = [(t['turn'], e) for t in turns for e in t['events'] if e['kind'] == kind]
                self.assertEqual(len(copied), len(source))
                for (turn, e), (turn0, e0) in zip(copied, source):
                    self.assertEqual(turn, turn0)
                    self.assertLessEqual(set(e), PUBLIC_KEYS)          # no text, deltas, ids or names
                    self.assertEqual((e['seat'], e['tile']), (e0['seat'], e0['tile']))
                    if kind.startswith('road_'):
                        self.assertEqual(e['target_tile'], e0['target_tile'])   # both ends, so it can be placed
                        self.assertNotIn('edge', e)

    def test_a_tended_field_and_a_guarding_group_keep_their_status(self):
        data = replay('scripted-completion.json')
        _, turns = r.public_projection(data)
        for table, status in (('fields', 'tended'), ('units', 'guarding')):
            with self.subTest(status=status):
                before = statuses(data['turns'], table, status)
                self.assertGreater(before, 0)
                self.assertEqual(statuses(turns, table, status), before)
        # Every field and group in the copy now has a status; none is silently blank.
        for t in turns:
            for table in ('fields', 'units'):
                for row in t['after'][table]:
                    self.assertIn('status', row, (t['turn'], table, row))
        # A status that is not one of the engine's words is still dropped, not copied.
        worded = r._board_state({'fields': {'f': {'tile': 't-01-01', 'seat': 'a', 'status': 'secret words'}}})['fields']
        self.assertEqual(worded, [{'tile': 't-01-01', 'seat': 'a'}])

    def test_a_tagged_or_worded_event_of_an_added_kind_is_still_left_out_or_stripped(self):
        canary = 'AUTHORED-REPLAY-SECRET'
        for kind in sorted(r.ENGINE_MAP_EVENTS):
            with self.subTest(kind=kind):
                plain = {'kind': kind, 'seat': 'a', 'tile': 't-01-01', 'target_tile': 't-01-02', 'text': canary, 'edge': canary,
                         'settlement': canary, 'unit': canary, 'deltas': {'shelter': 4}, 'id': canary, 'relocated': 3}
                self.assertEqual(r._public_event(plain), {'kind': kind, 'seat': 'a', 'tile': 't-01-01', 'target_tile': 't-01-02'})
                for tag in ({'private_to': ['a']}, {'visible_to': ['a', 'b']}, {'participants': ['a', 'b']}, {'audience': ['a']},
                            {'recipient': 'b'}, {'privacy': 'participants'}, {'visibility': 'private'}):
                    self.assertIsNone(r._public_event({**plain, **tag}), tag)
                self.assertEqual(r._public_event({**plain, 'tile': canary, 'seat': 'z'}), {'kind': kind, 'target_tile': 't-01-02'})

    def test_a_written_spectator_archive_carries_them_and_no_private_key(self):
        data = replay('scripted-infrastructure.json')
        with tempfile.TemporaryDirectory() as t:
            out = Path(t) / 'public'
            manifest = r.write(data, out, public=True)
            self.assertEqual(manifest['classification'], 'public-map-only')
            copy = r.verify(out)
        kinds = {e['kind'] for t in copy['turns'] for e in t['events']}
        self.assertLessEqual({'road_completed', 'colony_founded'}, kinds)
        self.assertLessEqual(kinds, r.PUBLIC_EVENTS)
        for t in copy['turns']:
            self.assertEqual(set(t), {'turn', 'season', 'after', 'events'})
            for e in t['events']:
                self.assertLessEqual(set(e), PUBLIC_KEYS)

    def test_the_independent_archive_checker_keeps_the_same_lists_by_hand_and_passes_fresh_copies(self):
        self.assertEqual(checker.KINDS, r.PUBLIC_EVENTS)
        self.assertEqual(checker.STATUSES, {'planted', 'growing', 'ready', 'harvested', 'fallow', 'training', 'moving',
                                            'dry', 'irrigated', 'watered', 'tended', 'guarding'})
        for name in ('scripted-civic.json', 'scripted-infrastructure.json', 'scripted-completion.json', 'scripted-transport.json'):
            with self.subTest(name=name):
                with tempfile.TemporaryDirectory() as t:
                    out = Path(t) / 'public'
                    r.write(replay(name), out, public=True)
                    _, data = checker.read_bundle(out, 'public-map-only')
                    checker.audit_public(data)
        # The checker still refuses what it should: an unlisted kind, an extra key, a worded status.
        with tempfile.TemporaryDirectory() as t:
            out = Path(t) / 'public'
            r.write(replay('scripted-civic.json'), out, public=True)
            _, data = checker.read_bundle(out, 'public-map-only')
        first = next(t for t in data['turns'] if t['events'])
        for change, message in ((lambda e: e.update(kind='scouted'), 'Private/custom event fields survived redaction'),
                                (lambda e: e.update(text='x'), 'Private/custom event fields survived redaction'),
                                (lambda e: e.update(edge='t-01-01@t-01-02'), 'Private/custom event fields survived redaction')):
            damaged = copy.deepcopy(data)
            change(next(t for t in damaged['turns'] if t['turn'] == first['turn'])['events'][0])
            with self.assertRaisesRegex(ValueError, message):
                checker.audit_public(damaged)
        with tempfile.TemporaryDirectory() as t:
            out = Path(t) / 'public'
            r.write(replay('scripted-completion.json'), out, public=True)
            _, damaged = checker.read_bundle(out, 'public-map-only')
        checker.audit_public(damaged)
        row = next(f for t in damaged['turns'] for f in t['after']['fields'])
        row['status'] = 'secret words'
        with self.assertRaisesRegex(ValueError, 'Unvetted entity data survived'):
            checker.audit_public(damaged)


if __name__ == '__main__':
    unittest.main()
