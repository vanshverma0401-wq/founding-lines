import copy
import json
from pathlib import Path
import unittest
import engine

ROOT=Path(__file__).resolve().parents[1]
class FoundingPositions(unittest.TestCase):
    def _case(self):
        raw=json.loads((ROOT/'scenario-completion.json').read_text())
        c=engine.prepare(raw)
        base=engine.founding_sites(c)
        t=engine.byid(c)
        candidates=[k for k,v in t.items() if v['terrain']=='plains' and 2<=v['x']<engine.WIDTH-2 and 2<=v['y']<engine.HEIGHT-2
                    and all(abs(t[a]['x']-v['x'])+abs(t[a]['y']-v['y'])>=5 for a in base.values())]
        self.assertTrue(candidates)
        raw['founding_positions']={**base,'a':candidates[0]}
        return raw,base

    def test_position_changes_real_state_visibility_and_pins(self):
        raw,base=self._case()
        c=engine.prepare(raw)
        w=engine.start(c)
        loc=raw['founding_positions']['a']
        self.assertEqual(w['ownership'][loc],'a')
        self.assertNotIn(base['a'],w['ownership'])
        self.assertEqual(engine.observe(c,w,'a',0)['home'],loc)
        self.assertEqual(next(x for x in w['settlements'] if x['seat']=='a')['tile'],loc)
        self.assertEqual(engine.scenario_state(c)['founding_positions'],raw['founding_positions'])
        q=engine.make_replay(c,{s:s for s in engine.SEATS},[],'scripted')
        self.assertEqual(q['seats']['a']['home'],loc)
        engine.verify(q)

    def test_invalid_placement(self):
        raw,base=self._case()
        for place in ('garbage','t-00-00',base['b']):
            case=copy.deepcopy(raw);case['founding_positions']['a']=place
            with self.assertRaises(ValueError):engine.prepare(case)
