"""Infrastructure cascade assembled from actual colony, civic and market rules."""
from copy import deepcopy
import json
import unittest

import engine as e
import infrastructure as infra


class InfrastructureTests(unittest.TestCase):
    home='home-a'
    colony='post-t-06-05'
    road='t-06-04@t-06-05'

    def setUp(self):
        raw=e.scenario_state(e.load_config())
        raw.update(extended=True,society=True,civic=True,colonies=True,market=True,turns=30,drought_turns=[])
        self.c=e.prepare(raw)
        self.cfg={**self.c,'infrastructure':infra.prepare(self.c,{'shock_turns':[21]})}
        self.w=e.start(self.c);infra.initialize(self.w)
        self.events=[]

    def ev(self,kind,seat,text,**kw):
        self.events.append(dict(kind=kind,seat=seat,text=text,**kw))

    def baseturn(self,order,target,effort):
        a={}
        for s,own in self.w['seats'].items():
            n=own['workers'];local=effort if s=='a' else 0
            wood=min(n-local,4)
            a[s]=dict(farm=n-local-wood,wood=wood,effort=local,
                      order=order if s=='a' else 'none',target=target if s=='a' else '',
                      priority='Assembly',statement='Authored economic qualification fixture.')
        self.w,events=e.resolve(self.c,self.w,a,self.w['turn'])
        return events

    def ready_region(self):
        orders=[('expand','t-06-05',2),('colonize',self.colony+'@a-hearth',3),
                ('work_colony',self.colony,2),('work_colony',self.colony,2),
                ('build_road',self.road,2),('work_road',self.road,2),('work_road',self.road,2)]
        for k,x,y in orders:self.baseturn(k,x,y)
        for _ in range(4):
            self.baseturn('make_fuel','t-06-04',2)
            self.baseturn('make_tools','t-06-04',3)
        self.baseturn('make_fuel','t-06-04',2)
        self.baseturn('maintain_road',self.road,1)
        self.assertEqual(self.w['turn'],17)
        self.assertEqual(self.w['market']['workshops']['a']['fuel'],6)
        self.assertEqual(self.w['market']['workshops']['a']['tools'],4)
        self.assertEqual(self.w['civic']['roads'][self.road]['condition'],'open')
        self.assertGreater(next(i for i in self.w['settlements'] if i['id']==self.colony)['population'],0)

    def observation(self,s):
        return infra.observation(self.cfg,self.w,s,e.observe(self.c,self.w,s,self.w['turn']))

    def tick(self,order=None,target='',effort=0,change=None):
        before=self.w;out=deepcopy(before)
        if change:change(out)
        boundary=deepcopy(out)
        act={'a':dict(order=order,target=target,effort=effort)} if order else {}
        obs={s:self.observation(s) for s in e.SEATS}
        self.events=[]
        infra.advance(self.cfg,before,out,act,obs,before['turn'],self.ev)
        self.assertTrue(infra.audit_transition(boundary,out,self.events))
        out['turn']+=1;e.refresh_visibility(self.c,out,out['turn']);self.w=out
        return boundary

    def install_chain(self):
        self.ready_region()
        self.tick('install_hub',self.home,3)
        self.tick('install_mill',self.colony,2)
        self.tick('install_joinery',self.colony,2)
        self.assertEqual(self.w['turn'],20)

    def stock(self):
        return {**self.w['market']['workshops']['a'],'boards':self.w['infrastructure']['a']['boards'],
                'timber':self.w['seats']['a']['timber']}

    def kinds(self):
        return [x['kind'] for x in self.events]

    def test_real_board_to_tool_cascade_and_shock_to_repair(self):
        self.install_chain()
        assets=self.w['infrastructure']['a']
        self.assertTrue(all(assets[k]['online'] for k in ('hub','mill','joinery')))
        self.assertEqual(assets['mill']['road_edges'],[self.road])
        self.assertEqual(self.stock()['fuel'],4)
        self.assertEqual(self.stock()['tools'],2)
        self.assertEqual(self.stock()['boards'],1)
        self.assertEqual(self.kinds().count('service_paid'),1)
        self.assertIn('mill_produced',self.kinds())
        self.assertIn('joinery_produced',self.kinds())

        before=self.stock()
        self.assertTrue(self.observation('b')['infrastructure']['shock_now'])
        self.tick()
        self.assertEqual(self.stock(),before)
        self.assertTrue(all(not self.w['infrastructure']['a'][k]['online'] for k in ('hub','mill','joinery')))
        self.assertIn('service_fault',self.kinds())
        self.assertIn('service_off',self.kinds())
        self.assertEqual(self.kinds().count('workshop_off'),2)
        self.assertEqual(self.observation('a')['targets']['repair_hub'],['hub-a'])

        self.tick('repair_hub','hub-a',2)
        self.assertEqual(self.stock()['fuel'],before['fuel']-1)
        # One existing tool was consumed for repair; connected production paid it back.
        self.assertEqual(self.stock()['tools'],before['tools'])
        self.assertEqual(next(x['deltas'] for x in self.events if x['kind']=='service_repaired'),{'tools':-1})
        self.assertEqual(self.kinds().count('workshop_on'),2)
        self.assertIn('service_on',self.kinds())

    def test_road_loss_halts_both_and_fuel_is_not_zeroed(self):
        self.install_chain()
        self.cfg['infrastructure']={'shock_turns':[]}
        have=self.stock()
        self.tick(change=lambda out:out['civic']['roads'][self.road].update(condition='worn'))
        self.assertEqual(self.stock(),have)
        self.assertEqual(self.w['infrastructure']['a']['mill']['road_edges'],[])
        self.assertEqual(self.kinds().count('workshop_off'),2)
        self.assertNotIn('service_paid',self.kinds())
        self.tick(change=lambda out:out['civic']['roads'][self.road].update(condition='open'))
        self.assertEqual(self.stock()['fuel'],have['fuel']-1)
        self.assertEqual(self.kinds().count('workshop_on'),2)

    def test_finite_buffer_and_manual_pause(self):
        self.ready_region()
        self.cfg['infrastructure']={'shock_turns':[]}
        self.tick('install_hub',self.home,3)
        self.assertNotIn('service_paid',self.kinds())
        self.tick('install_mill',self.colony,2);self.tick();self.tick()
        self.assertEqual(self.stock()['boards'],3)
        before=self.stock()
        self.tick()
        self.assertEqual(self.stock(),before)
        self.assertIn('service_off',self.kinds())
        self.tick('install_joinery',self.colony,2)
        self.assertEqual(self.stock()['boards'],3) # Drained and replaced, never exceeds capacity.
        self.assertEqual(self.stock()['fuel'],before['fuel']-1)
        have=self.stock()
        self.tick('pause_hub','hub-a')
        self.assertEqual(self.stock(),have)
        self.assertIn('service_off',self.kinds())
        self.tick('resume_hub','hub-a')
        self.assertEqual(self.stock()['fuel'],have['fuel']-1)

    def test_actual_tools_required_and_fuel_empty(self):
        self.ready_region()
        self.tick('install_hub',self.home,3,change=lambda out:out['market']['workshops']['a'].update(tools=0))
        self.assertIn('infrastructure_deferred',self.kinds())
        self.assertIsNone(self.w['infrastructure']['a']['hub'])
        self.tick('install_hub',self.home,3,change=lambda out:out['market']['workshops']['a'].update(tools=2))
        self.tick('install_mill',self.colony,2,change=lambda out:out['market']['workshops']['a'].update(fuel=0))
        self.assertEqual(self.stock()['boards'],0)
        self.assertNotIn('service_paid',self.kinds())
        self.assertFalse(self.w['infrastructure']['a']['mill']['online'])

    def test_map_and_stock_visibility_stays_owner_side(self):
        self.install_chain()
        b=self.observation('b')
        self.assertFalse(b['infrastructure']['hub'])
        self.assertFalse(b['infrastructure']['mill'])
        self.assertEqual(b['targets']['install_mill'],[])
        self.assertNotIn('a-hearth',json.dumps(b['infrastructure']))
        a=self.observation('a')
        self.assertEqual(a['infrastructure']['joinery']['tile'],'t-06-05')
        self.assertEqual(a['infrastructure']['boards'],1)

    def test_restart_replays_stable_and_tamper_rejected(self):
        self.install_chain()
        saved=deepcopy(self.w)
        boundary=self.tick() # configured impact modifies state, not stock
        outcome=deepcopy(self.w);events=deepcopy(self.events)
        self.w=json.loads(json.dumps(saved,sort_keys=True))
        self.tick()
        self.assertEqual(self.w,outcome)
        self.assertEqual(self.events,events)
        self.assertEqual(e.digest(self.w),e.digest(outcome))
        self.w['market']['workshops']['a']['tools']+=1
        with self.assertRaises(ValueError):infra.audit_transition(boundary,self.w,events)

    def test_scenario_validation_equal_costs_and_no_future_schedule_disclosure(self):
        self.assertTrue(any('shock_turns' in k for k in self.cfg['infrastructure']))
        self.assertFalse(self.observation('b')['infrastructure']['shock_now'])
        self.assertNotIn('shock_turns',self.observation('b')['infrastructure'])
        for x in (0,31,True):
            with self.assertRaises(ValueError):infra.prepare(self.c,{'shock_turns':[x]})
        with self.assertRaises(ValueError):infra.prepare(self.c,{'shock_turns':[1,1]})

if __name__=='__main__':unittest.main()
