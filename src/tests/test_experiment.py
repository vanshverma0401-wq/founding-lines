import json
from pathlib import Path
import unittest
import experiment
import engine


class ExperimentTest(unittest.TestCase):
    def test_preview_reproducible(self):
        c=engine.load_config()
        p=experiment.preview(c)
        self.assertEqual(p,experiment.preview(engine.prepare(p['scenario'])))
        self.assertEqual(sum(p['terrain'].values()),384)
        self.assertEqual(len(set(p['starts'].values())),4)

    def test_metrics_are_replay_evidence(self):
        p=Path(__file__).resolve().parents[2]/'v1'/'replays'/'scripted-v1.json'
        if not p.exists():
            self.skipTest('Legacy verification fixture unavailable')
        d=json.loads(p.read_text())
        rows=list(experiment.metric_rows(d))
        self.assertEqual(len(rows),32)
        self.assertTrue(all(row['decision_source']=='scripted' for row in rows))
        self.assertTrue(all(row['population'] is None for row in rows))
        self.assertEqual(experiment.summarize(d)['events']['trade_cleared'],2)

    def test_map_override_warns_about_comparability_and_protects_origins(self):
        cfg=engine.scenario_state(engine.load_config())
        terrain={t['id']:t['terrain'] for t in engine.basin(cfg['seed'])}
        chosen='t-00-00';edited='forest' if terrain[chosen]!='forest' else 'plains'
        prepared=engine.prepare({**cfg,'terrain_overrides':{chosen:edited}})
        self.assertEqual(engine.byid(prepared)[chosen]['terrain'],edited)
        self.assertFalse(experiment.preview(prepared)['matches_mirrored_basin'])
        with self.assertRaises(ValueError):
            engine.prepare({**cfg,'terrain_overrides':{'t-06-04':'river'}})
