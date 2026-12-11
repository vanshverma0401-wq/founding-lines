import unittest
import engine as e


class ScenarioRuleAuthoring(unittest.TestCase):
    def test_applies_start_policy_cost_turns_and_prerequisite_once(self):
        sc=e.scenario_state(e.load_config())
        sc.update(extended=True,society=True,rule_profile={'initial_policy':'reserve_first','reserve_floor':11,
            'technologies':{'soil_study':{'timber':2,'effort':1,'turns':1,'bonus':4},
                            'learning_house':{'requires':['soil_study']}}})
        cfg=e.prepare(sc);w=e.start(cfg);rs=[]
        self.assertEqual(w['society']['a']['policy'],'reserve_first')
        for i,(order,target,effort) in enumerate((('begin_study','learning_house',2),
                ('begin_study','soil_study',1),('work_study','soil_study',1),('none','',0))):
            actions={}
            for s in e.SEATS:
                k,t,work=(order,target,effort) if s=='a' else ('none','',0)
                actions[s]={'source':'scripted','attempts':[],'action':dict(order=k,target=t,effort=work,
                        farm=8,wood=w['seats'][s]['workers']-work-8,priority='Authored draft',statement='Authored test')}
            r=e.record(cfg,w,actions,i);rs.append(r);w=r['after']
        a=rs[0]['observations']['a'];self.assertEqual(a['society']['rules']['private_reserve_floor'],11)
        self.assertNotIn('learning_house',a['targets']['begin_study'])
        self.assertIn('society_deferred',[ev['kind'] for ev in rs[0]['events']])
        self.assertEqual([ev['deltas']['timber'] for t in rs for ev in t['events'] if ev['kind']=='study_started'],[-2])
        self.assertIn('learning_house',rs[3]['observations']['a']['targets']['begin_study'])
        initial=next(ev['food'] for ev in rs[3]['events'] if ev['kind']=='production' and ev['seat']=='a')
        self.assertEqual(initial,20)
        self.assertEqual(e.resume(cfg,rs),w)
    def test_rejects_cycles_and_disconnected_profiles(self):
        sc=e.scenario_state(e.load_config())
        p={'technologies':{'learning_house':{'requires':['soil_study']},'soil_study':{'requires':['learning_house']}}}
        with self.assertRaises(ValueError):e.prepare({**sc,'extended':True,'society':True,'rule_profile':p})
        with self.assertRaises(ValueError):e.prepare({**sc,'rule_profile':{'initial_policy':'reserve_first'}})
