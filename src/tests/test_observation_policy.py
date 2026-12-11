import copy
import unittest
import engine
import observation_policy as p

class ObservationPolicy(unittest.TestCase):
    def test_terms_and_pending_kept_and_closed_bounded(self):
        terms={f'old{i}':{'status':'fulfilled','ended_turn':i} for i in range(20)}
        terms.update(active={'status':'active','due':[24]},held={'status':'offered','created_turn':0,'from':'b','to':'a'})
        mail={f'm-{i}':{'from':'a','to':'c','deliver_turn':i,'body':'history'} for i in range(22)}
        mail['later']={'from':'a','to':'b','deliver_turn':25,'body':'current'}
        o={'turn':23,'seat':'a','targets':{'accept_terms':['held'],'honor_terms':['active']},'diplomacy':{'mail':mail},'politics':{'terms':terms}}
        baseline=copy.deepcopy(o)
        v=p.apply(o,{'schema_version':1,'recent_per_category':3})
        self.assertEqual(v['targets'],baseline['targets'])
        self.assertEqual(v['politics']['terms']['active'],baseline['politics']['terms']['active'])
        self.assertIn('held',v['politics']['terms'])
        self.assertIn('later',v['diplomacy']['mail'])
        self.assertEqual(len(v['politics']['terms']),5)
        self.assertEqual(v['observation_policy']['summaries']['politics.terms']['omitted'],17)
    def test_engine_configuration_pinned(self):
        raw=engine.scenario_state(engine.load_config());baseline=engine.prepare(raw)
        raw['observation_policy']={'schema_version':1,'recent_per_category':8}
        c=engine.prepare(raw)
        self.assertEqual(engine.scenario_state(c)['observation_policy'],raw['observation_policy'])
        old=engine.observe(baseline,engine.start(baseline),'a',0)
        cur=engine.observe(c,engine.start(c),'a',0)
        self.assertEqual(old['targets'],cur['targets'])
        self.assertNotIn('observation_policy',old)
        self.assertIn('"observation_policy"',engine.prompt(cur))
