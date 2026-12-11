from copy import deepcopy
import unittest

import engine
from geography_preflight import audit, demo, HOLDOUTS


class GeographyPreflight(unittest.TestCase):
    def test_exact_repeat_and_distinct_holdout(self):
        a,b=[audit(*demo(seed)) for seed in HOLDOUTS]
        self.assertEqual(a,audit(*demo(HOLDOUTS[0])))
        self.assertNotEqual(a['tiles_sha256'],b['tiles_sha256'])
        self.assertNotEqual(a['verified_authored_opening_replay_sha256'],b['verified_authored_opening_replay_sha256'])
        for r in (a,b):
            self.assertTrue(r['static_geography_pass'])
            self.assertTrue(r['functional_opening_timber_parity'])
            self.assertFalse(r['strict_opening_extraction_path_parity'])
            for seat in 'abcd':
                t=r['seats'][seat]['quote_profile']
                self.assertEqual(t['season:spring:forward']['mirror'],(['transfer','river','transfer'],[1,1,1]))
                self.assertEqual(t['season:spring:reverse']['mirror'],(['transfer','river','transfer'],[1,2,1]))
                self.assertIsNone(t['season:winter:forward']['mirror'])
                self.assertIsNone(t['disruption:2:forward']['mirror'])

    def test_reversed_river_fails_despite_same_undirected_geometry(self):
        d,probe=demo(HOLDOUTS[0])
        x=d['transport']['river_reaches'][1]
        x['from'],x['to']=x['to'],x['from']
        verdict=audit(d,probe)
        self.assertFalse(verdict['static_geography_pass'])
        self.assertTrue(any('directed_river_reaches' in s['mask_differences'] for s in verdict['seats'].values()))
        self.assertTrue(any(not q['matches'] for s in verdict['seats'].values() for q in s['quote_profile'].values()))
        self.assertTrue(all(not s['terrain_mismatch_tiles'] for s in verdict['seats'].values()))

    def test_publication_closure_and_resource_tampering_have_exact_findings(self):
        raw,p=demo(HOLDOUTS[0])
        other=deepcopy(raw)
        other['transport']['public_water_tiles'].remove('t-12-04')
        del other['transport']['disruptions'][1]
        other['terrain_overrides']['t-06-03']='ridge' if engine.byid(engine.prepare(raw))['t-06-03']['terrain']=='forest' else 'forest'
        verdict=audit(other,p)
        self.assertFalse(verdict['static_geography_pass'])
        categories={k for s in verdict['seats'].values() for k in s['mask_differences']}
        self.assertTrue({'public_water_tiles','transport_disruptions','usable_groves'}<=categories)
        self.assertTrue(any(s['terrain_mismatch_tiles'] for s in verdict['seats'].values()))
        # The game can still load deliberate asymmetric ordinary scenarios.
        engine.start(engine.prepare(other))

    def test_custom_study_not_a_prerequisite_for_normal_play(self):
        raw=engine.scenario_state(engine.load_config())
        self.assertNotIn('study_target_order',raw)
        verdict=audit(raw)
        self.assertTrue(verdict['functional_opening_timber_parity'])
        self.assertTrue(all(not t['quote_profile'] for t in verdict['seats'].values()))
