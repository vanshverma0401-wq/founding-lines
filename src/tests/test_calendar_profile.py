import copy
import unittest
import engine

class CalendarTest(unittest.TestCase):
    def test_year_and_round_boundaries_deterministic(self):
        legacy=engine.load_config()
        raw=engine.scenario_state(legacy)
        raw['calendar_profile']={'schema_version':1,'rounds_per_season':2}
        raw['turns']=10;raw['drought_turns']=[2]
        c=engine.prepare(raw)
        self.assertEqual(engine.season(c,0),('Spring · Year 1 · Step 1/2',3))
        self.assertEqual(engine.season(c,1),('Spring · Year 1 · Step 2/2',1))
        self.assertEqual(engine.season(c,2),('Summer · Year 1 · Step 1/2',3))
        self.assertEqual(engine.season(c,6),('Winter · Year 1 · Step 1/2',2))
        self.assertEqual(engine.season(c,8),('Spring · Year 2 · Step 1/2',3))
        self.assertIn('"timing_units"',engine.prompt(engine.observe(c,engine.start(c),'a',0)))
        self.assertNotIn('calendar',engine.observe(legacy,engine.start(legacy),'a',0))
        self.assertEqual(engine.scenario_state(c)['calendar_profile'],raw['calendar_profile'])
    def test_input_rejects_invalid_units(self):
        raw=engine.scenario_state(engine.load_config())
        for period in (True,0,5,2.0):
            d=copy.deepcopy(raw);d['calendar_profile']={'schema_version':1,'rounds_per_season':period}
            with self.assertRaisesRegex(ValueError,'1–4'):engine.prepare(d)
