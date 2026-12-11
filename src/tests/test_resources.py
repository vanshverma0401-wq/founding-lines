import unittest
import engine as e


class WoodConservation(unittest.TestCase):
    def test_stock_conservation_recovery_and_no_unknown_state(self):
        cfg=e.prepare({**e.scenario_state(e.load_config()),'extended':True,'resources':True})
        world=e.start(cfg);first=e.observe(cfg,world,'a',0)
        self.assertFalse(any(k not in first['tiles'] for k in first['resources']['groves']))
        target=first['resources']['usable'][0]
        for i in range(5):
            a={s:{'order':'none','target':'','effort':0,'farm':0,'wood':world['seats'][s]['workers'],
                  'priority':'Authored check','statement':'Authored game test.'} for s in e.SEATS}
            if i==2:a['a'].update(order='restore_grove',target=target,wood=10,effort=2)
            before=world;world,events=e.resolve(cfg,world,a,i)
            got=sum(x['timber'] for x in events if x['kind']=='production')
            self.assertEqual(got,-sum(x['stock_delta'] for x in events if x['kind']=='forest_stock_drawn'))
            self.assertTrue(all(0<=v['stock']<=18 for v in world['resources']['groves'].values()))
            if i==2:
                self.assertIn('grove_restoration_started',[x['kind'] for x in events])
                self.assertIn('grove_stock_regrew',[x['kind'] for x in events])
                self.assertGreater(world['resources']['groves'][target]['rest_until'],i+1)
            self.assertEqual(world['seats']['a']['timber']-before['seats']['a']['timber'],
                             next(v['timber'] for v in events if v['kind']=='production' and v['seat']=='a')-(2 if i==2 else 0))
