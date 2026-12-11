import copy
import json
import unittest
import branching
import engine

def mock_parent():
    cfg=engine.scenario_state(engine.load_config())
    cfg.update(turns=8,drought_turns=[2])
    c=engine.prepare(cfg)
    w=engine.start(c); turns=[]
    for i in range(8):
        d={}
        for s in engine.SEATS:
            o=engine.observe(c,w,s,i);a={'order':'none','target':'','farm':4,'wood':o['own']['workers']-4,'effort':0,
                                          'priority':'Mock branch test','statement':'Scripted legal envelope; no live inference.'}
            d[s]={'source':'model','action':a,'raw_action':a,'attempts':[{'input':engine.prompt(o),'output':json.dumps(a)}]}
        r=engine.record(c,w,d,i)
        turns.append(r);w=r['after']
    return engine.make_replay(c,{s:'Mock fixture' for s in engine.SEATS},turns,'local-models',{'engineering_mock':True})

class FutureFork(unittest.TestCase):
    def test_exact_prefix_and_measured_future_divergence(self):
        r=mock_parent();frozen=copy.deepcopy(r)
        d,prefix=branching.branch(r,4,future={'drought_turns':[5]})
        self.assertEqual(prefix,r['turns'][:4])
        self.assertEqual(d['drought_turns'],[2,5])
        self.assertEqual(d['lineage']['parent_checkpoint'],r['turns'][3]['checkpoint_sha256'])
        c=engine.prepare(d);w=engine.resume(c,prefix)
        child=engine.record(c,w,r['turns'][4]['decisions'],4)
        self.assertEqual(child['harvest'],1)
        self.assertLess(child['after']['seats']['a']['food'],r['turns'][4]['after']['seats']['a']['food'])
        self.assertEqual(r,frozen)
    def test_reject_backdated_or_other_change(self):
        r=mock_parent()
        for bad in ({'drought_turns':[4]},{'seed':[6]},{'route_disruptions':[{'turn':2}]}):
            with self.assertRaises(ValueError):branching.branch(r,4,future=bad)
