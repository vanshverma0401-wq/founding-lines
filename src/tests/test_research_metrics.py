from pathlib import Path
import unittest
import experiment
import research_metrics

ROOT=Path(__file__).resolve().parents[1]
def fixture(n):return experiment.verify_replay(ROOT/'replays'/f'scripted-{n}.json')

class ResearchMetrics(unittest.TestCase):
    def test_resolved_duties_separate_from_dates_at_signature(self):
        r=research_metrics.summarize(fixture('politics'))
        a=r['seats']['a']
        self.assertEqual(a['first_geographic_contact_turn'],2)
        self.assertEqual(a['retired_turn'],18)
        self.assertEqual(a['dated_duties'],{'scheduled_at_signature':3,'fulfilled':1,'breached':1,
                         'resolved_due':2,'open_future_at_endpoint':0})
    def test_abstract_crown_retirement_and_unmatched_runs(self):
        r=research_metrics.compare([fixture('politics'),fixture('crown-loss')])
        self.assertFalse(r['matched_scenario'])
        seats=r['runs'][1]['seats']
        self.assertEqual(seats['a']['retired_turn'],14)
        self.assertFalse(seats['a']['no_recorded_conflict'])
        self.assertIsNone(seats['c']['retired_turn'])
