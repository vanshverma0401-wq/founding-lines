"""Map mirror symmetry: report, declaration, replay record and the mirrored fair-start refusal (P01)."""
import copy
import json
import unittest

import engine as e
import experiment
import mirror_symmetry as ms
from study_opening_fairness import Reflection
from study_order import relative_order

MOVED = {'a': 't-09-02', 'b': 't-17-04', 'c': 't-06-11', 'd': 't-17-11'}
MIRRORED = {'a': 't-09-02', 'b': 't-14-02', 'c': 't-09-13', 'd': 't-14-13'}
PREFIX = 'study_target_order requires mirrored_study_v1 and the default extended map/foundings'
LIMIT = 'Mirrored fair-start studies run only on the default symmetric map with the default founding positions'


def scenario(turns=2, **extra):
    raw = json.loads((e.ROOT / 'scenario.json').read_text())
    raw.update(turns=turns, drought_turns=[d for d in raw['drought_turns'] if d <= turns], **extra)
    return raw


def scripted(c):
    w = e.start(c)
    rows = []
    for i in range(c['turns']):
        ds = {}
        for s in e.SEATS:
            a = e.fallback(e.observe(c, w, s, i))
            a.update(priority='Scripted season', statement='Fixed fixture allocation; no model called.')
            ds[s] = {'source': 'scripted', 'attempts': [], 'action': a}
        t = e.record(c, w, ds, i)
        rows.append(t)
        w = t['after']
    return json.loads(json.dumps(e.make_replay(c, {s: 'Scripted symmetry fixture' for s in e.SEATS}, rows, 'scripted')))


def redigest(r):
    r = copy.deepcopy(r)
    r['replay_sha256'] = e.digest({k: v for k, v in r.items() if k != 'replay_sha256'})
    return r


class Report(unittest.TestCase):
    def test_reflection_is_the_mirrored_study_reflection(self):
        c = e.prepare(scenario())
        for s in e.SEATS:
            m = Reflection(c, s).tile
            self.assertEqual({t: ms.reflect(t, s, c['map_width'], c['map_height']) for t in m}, m)
            far = {'seat': s, 'targets': {'scout': sorted(m)}}
            relative_order(far, c['map_width'], c['map_height'])
            self.assertEqual(far['targets']['scout'][0], m['t-00-00'])
        self.assertEqual(ms.reflect('t-03-05', 'd', 24, 16), 't-20-10')

    def test_default_overridden_and_moved_maps(self):
        plain = e.map_symmetry(e.prepare(scenario()))
        self.assertEqual((plain['status'], plain['basis'], plain['terrain']['mismatched_tiles']),
                         ('symmetric', 'map_and_founding_positions', 0))
        self.assertEqual(ms.explain(plain), '')
        bent = e.map_symmetry(e.prepare(scenario(terrain_overrides={'t-03-05': 'river'})))
        self.assertEqual((bent['status'], bent['terrain']['mismatched_tiles'], bent['founding']['status']),
                         ('asymmetric', 3, 'symmetric'))
        self.assertEqual([x['tile'] for x in bent['terrain']['examples']], ['t-03-05', 't-20-05', 't-03-10'])
        self.assertTrue(ms.explain(bent).startswith('3 tiles differ from a mirror image (first: t-03-05 is river'))
        m = e.map_symmetry(e.prepare(scenario(founding_positions=MOVED)))
        self.assertEqual((m['status'], m['terrain']['status']), ('asymmetric', 'symmetric'))
        self.assertEqual(m['founding']['mismatches'],
                         {s: {'expected': ms.reflect('t-09-02', s, 24, 16), 'actual': MOVED[s]} for s in 'bcd'})
        self.assertEqual(ms.explain(m), "founding tile of seat b is t-17-04, the reflection of seat a's is t-14-02")
        self.assertEqual(e.map_symmetry(e.prepare(scenario(founding_positions=MIRRORED)))['status'], 'symmetric')


class Declaration(unittest.TestCase):
    def test_declared_asymmetric_run_is_recorded_and_verified(self):
        c = e.prepare(scenario(founding_positions=MOVED, map_symmetry='asymmetric'))
        self.assertEqual(e.scenario_state(c)['map_symmetry'], 'asymmetric')
        r = scripted(c)
        self.assertEqual((r['map_symmetry']['status'], r['map_symmetry']['declared']), ('asymmetric', 'asymmetric'))
        self.assertEqual(r['map_symmetry'], e.map_symmetry(c))
        self.assertTrue(e.verify(r))
        self.assertEqual(experiment.summarize(r)['map_symmetry'], 'asymmetric')
        for change in (lambda x: x.pop('map_symmetry'), lambda x: x['map_symmetry'].update(status='symmetric'),
                       lambda x: x['map_symmetry']['founding'].update(mismatches={})):
            bent = copy.deepcopy(r)
            change(bent)
            with self.assertRaisesRegex(ValueError, 'Recorded map symmetry differs'):
                e.verify(redigest(bent))

    def test_false_or_malformed_declarations_are_refused(self):
        with self.assertRaisesRegex(ValueError, "map_symmetry declares symmetric, but the map and founding positions are "
                                                "asymmetric under the mirrored reflection: founding tile of seat b is t-17-04"):
            e.prepare(scenario(founding_positions=MOVED, map_symmetry='symmetric'))
        with self.assertRaisesRegex(ValueError, 'map_symmetry declares asymmetric, but the map and founding positions are '
                                                'symmetric under the mirrored reflection$'):
            e.prepare(scenario(map_symmetry='asymmetric'))
        with self.assertRaisesRegex(ValueError, 'map_symmetry declares symmetric, .* 3 tiles differ from a mirror image'):
            e.prepare(scenario(terrain_overrides={'t-03-05': 'river'}, map_symmetry='symmetric'))
        for bad in (True, 'mirrored', None):
            with self.assertRaisesRegex(ValueError, 'map_symmetry must be symmetric or asymmetric'):
                e.prepare(scenario(map_symmetry=bad))


class EveryReplayStatesIt(unittest.TestCase):
    def test_legacy_replays_stay_byte_identical_and_still_state_symmetry(self):
        plain = scripted(e.prepare(scenario()))
        self.assertNotIn('map_symmetry', plain)
        self.assertTrue(e.verify(plain))
        self.assertEqual(experiment.summarize(plain)['map_symmetry'], 'symmetric')
        moved = scripted(e.prepare(scenario(founding_positions=MOVED)))
        self.assertNotIn('map_symmetry', moved)
        self.assertEqual(experiment.summarize(moved)['map_symmetry'], 'asymmetric')
        self.assertEqual(ms.from_replay(moved), e.map_symmetry(e.prepare(moved['scenario'])))
        for name, status in (('scripted-civic.json', 'symmetric'), ('scripted-earth.json', 'asymmetric')):
            stored = json.loads((e.ROOT / 'replays' / name).read_text())
            self.assertNotIn('map_symmetry', stored)
            self.assertEqual(experiment.summarize(stored)['map_symmetry'], status, name)
        self.assertEqual(experiment.preview(e.prepare(scenario()))['map_symmetry'], 'symmetric')

    def test_a_symmetry_record_on_a_legacy_replay_must_be_exact(self):
        plain = scripted(e.prepare(scenario()))
        with self.assertRaisesRegex(ValueError, 'Recorded map symmetry differs'):
            e.verify(redigest({**plain, 'map_symmetry': {'status': 'symmetric'}}))
        self.assertTrue(e.verify(redigest({**plain, 'map_symmetry': e.map_symmetry(e.prepare(plain['scenario']))})))


class MirroredFairStartRefusal(unittest.TestCase):
    def test_shipped_study_is_symmetric_and_accepts_the_symmetric_declaration(self):
        shipped = json.loads((e.ROOT / 'scenario-study-fair-start.json').read_text())
        self.assertEqual(e.map_symmetry(e.prepare(shipped))['status'], 'symmetric')
        self.assertEqual(e.prepare({**shipped, 'map_symmetry': 'symmetric'})['map_symmetry'], 'symmetric')

    def test_asymmetric_starts_are_refused_with_the_reason_and_the_limit(self):
        # The shipped study charters routes between the default homes, so its own economic
        # rules refuse moved homes first; a bare study scenario reaches the study check.
        study = scenario(extended=True, study_target_order='mirrored_study_v1')
        self.assertEqual(e.prepare(study)['study_target_order'], 'mirrored_study_v1')
        bent = {'t-03-05': 'river'}
        for raw, why in [
                ({**study, 'founding_positions': MOVED},
                 ": this scenario edits founding_positions (asymmetric under the mirrored reflection: founding tile of seat b "
                 "is t-17-04, the reflection of seat a's is t-14-02)."),
                ({**study, 'founding_positions': MIRRORED},
                 ': this scenario edits founding_positions (symmetric under the mirrored reflection).'),
                ({**study, 'founding_positions': MOVED, 'map_symmetry': 'asymmetric'},
                 ': this scenario edits founding_positions (asymmetric'),
                ({**study, 'terrain_overrides': bent, 'map_symmetry': 'asymmetric'},
                 ': the scenario declares map_symmetry asymmetric (asymmetric under the mirrored reflection: 3 tiles differ')]:
            with self.assertRaises(ValueError) as caught:
                e.prepare(raw)
            text = str(caught.exception)
            self.assertTrue(text.startswith(PREFIX + why), text)
            self.assertTrue(text.endswith(LIMIT + '; run this scenario without study_target_order and declare map_symmetry instead'), text)
        for raw, why in [({**study, 'study_target_order': 'other'}, ': use the value mirrored_study_v1'),
                         ({**study, 'extended': False}, ': extended rules are off')]:
            with self.assertRaisesRegex(ValueError, '^' + PREFIX + why + '$'):
                e.prepare(raw)
        # Existing behaviour kept: the mode alone does not inspect terrain overrides.
        self.assertEqual(e.prepare({**study, 'terrain_overrides': bent})['study_target_order'], 'mirrored_study_v1')
        with self.assertRaisesRegex(ValueError, 'map_symmetry declares symmetric'):
            e.prepare({**study, 'terrain_overrides': bent, 'map_symmetry': 'symmetric'})
        unstudied = {k: v for k, v in study.items() if k != 'study_target_order'}
        self.assertEqual(e.prepare({**unstudied, 'founding_positions': MOVED, 'map_symmetry': 'asymmetric'})['map_symmetry'],
                         'asymmetric')


if __name__ == '__main__':
    unittest.main()
