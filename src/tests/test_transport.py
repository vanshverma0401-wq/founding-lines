"""Assembly tests for physical port freight on actual Founding Lines tile IDs."""
from copy import deepcopy
import json
import unittest

import engine as e
import transport as t


class TransportTests(unittest.TestCase):
    def setUp(self):
        raw=e.scenario_state(e.load_config());raw.update(extended=True,turns=25,drought_turns=[])
        self.c=e.prepare(raw)
        self.options={'sea_tiles':['t-11-04','t-12-04'],
                      'river_reaches':[{'from':'t-11-05','to':'t-11-06'}],
                      'public_water_tiles':['t-11-04','t-12-04'],
                      'public_port_sites':['t-10-04','t-13-04'],
                      'disruptions':[{'turn':11,'edge':'sea:t-11-04@t-12-04'}]}
        self.set_options(self.options)
        self.w=e.start(self.c);t.initialize(self.w)
        self.events=[]
        self.pid_a='port-t-10-04';self.pid_b='port-t-13-04'
        self.path=[('t-07-04','t-16-04'),('t-08-04','t-15-04'),
                   ('t-09-04','t-14-04'),('t-10-04','t-13-04')]

    def set_options(self,options):
        self.cfg={**self.c,'transport':t.prepare(self.c,options)}

    def ev(self,kind,seat,text,**fields):
        self.events.append(dict(kind=kind,seat=seat,text=text,**fields))

    def view(self,s,w=None):
        before=self.w if w is None else w
        return t.observation(self.cfg,before,s,e.observe(self.c,before,s,before['turn']))

    def expand_real_territory(self):
        for i,(a,b) in enumerate(self.path):
            active={}
            for s in e.SEATS:
                n=self.w['seats'][s]['workers']
                loc={'a':a,'b':b}.get(s,'')
                effort=2 if loc else 0
                active[s]=dict(farm=n-effort-3,wood=3,effort=effort,
                               order='expand' if loc else 'none',target=loc,
                               priority='Establish owned coastal corridor',statement='Test actual scenario tile')
            self.w,ev=e.resolve(self.c,self.w,active,i)
            for s,site in [('a',a),('b',b)]:self.assertEqual(self.w['ownership'][site],s)
        self.assertEqual(self.w['turn'],4)

    def tick(self,directives=(),change=None):
        before=self.w;out=deepcopy(before)
        if change:change(out)
        active={s:dict(order=order,target=target,effort=effort) for s,order,target,effort in directives}
        obs={s:self.view(s,before) for s in e.SEATS}
        self.events=[]
        t.advance(self.cfg,before,out,active,obs,before['turn'],self.ev)
        out['turn']=before['turn']+1
        e.refresh_visibility(self.c,out,out['turn'])
        self.w=out
        return self.events

    def build(self):
        self.expand_real_territory()
        self.tick((('a','build_port','t-10-04@t-11-04',3),('b','build_port','t-13-04@t-12-04',3)))
        self.assertEqual(set(self.w['transport']['projects']),{self.pid_a,self.pid_b})
        for _ in range(2):self.tick((('a','work_port',self.pid_a,2),('b','work_port',self.pid_b,2)))
        self.assertEqual(set(self.w['transport']['ports']),{self.pid_a,self.pid_b})
        self.assertEqual(self.w['turn'],7)

    def declare_public_offer(self):
        self.tick((('a','offer_freight',self.pid_a+'@'+self.pid_b,0),))
        return 'freight-008-a'

    def test_build_inventory_authority_and_port_renders_after_two_work_turns(self):
        self.expand_real_territory();before=self.w['seats']['a']
        self.assertIn('t-10-04@t-11-04',self.view('a')['targets']['build_port'])
        self.assertNotIn('t-10-04@t-11-04',self.view('b')['targets']['build_port'])
        self.tick((('a','build_port','t-10-04@t-11-04',3),))
        self.assertEqual(self.events[0]['deltas'],{'timber':-5,'food':-2})
        self.assertEqual(self.w['seats']['a']['food'],before['food']-2)
        self.assertEqual(self.w['seats']['a']['timber'],before['timber']-5)
        self.assertNotIn(self.pid_a,self.view('b')['transport']['projects'])
        self.tick((('a','work_port',self.pid_a,2),))
        self.assertNotIn(self.pid_a,self.w['transport']['ports'])
        self.tick((('a','work_port',self.pid_a,2),))
        self.assertEqual(self.w['transport']['ports'][self.pid_a]['berth'],'t-11-04')
        self.assertEqual(self.w['seats']['a']['food'],before['food']-2)
        self.assertEqual(self.w['seats']['a']['timber'],before['timber']-5)
        self.assertIn(self.pid_a,self.view('d')['transport']['ports'])

    def test_cargo_moves_over_real_tiles_delays_and_credits_once(self):
        self.build()
        before={k:self.w['seats'][k]['food'] for k in ('a','b')}
        fid=self.declare_public_offer()
        self.assertEqual(self.view('a')['transport']['offers'][fid]['food'],4)
        self.assertNotIn(fid,self.view('d')['transport']['offers'])
        self.assertEqual(self.w['seats']['a']['food'],before['a'])
        self.tick((('b','accept_freight',fid,0),('d','accept_freight',fid,0)))
        f=self.w['transport']['freight'][fid]
        self.assertEqual(f['accepted_turn'],9)
        self.assertEqual(f['route']['duration_turns'],5)
        self.assertEqual([step['mode'] for step in f['route']['steps']],['transfer','sea','transfer'])
        self.assertEqual(f['route']['tiles'],['t-10-04','t-11-04','t-12-04','t-13-04'])
        self.assertEqual(f['eta_turn'],14)
        self.assertEqual(f['tile'],'t-10-04')
        self.assertEqual(f['food_reserved'],4)
        self.assertEqual(self.w['seats']['a']['food'],before['a']-4)
        self.assertEqual(self.w['seats']['b']['food'],before['b'])
        self.assertNotIn(fid,self.view('d')['transport']['freight'])
        self.tick()  # Turn 10, first transfer.
        self.assertEqual(self.w['transport']['freight'][fid]['tile'],'t-11-04')
        self.tick()  # Turn 11, closure pauses reserved cargo.
        self.assertEqual(self.w['transport']['freight'][fid]['status'],'held')
        self.assertEqual(self.w['transport']['freight'][fid]['eta_turn'],15)
        self.assertEqual(self.w['transport']['freight'][fid]['food_reserved'],4)
        self.assertEqual(self.w['seats']['b']['food'],before['b'])
        self.assertIn('freight_disruption',[e['kind'] for e in self.events])
        self.assertEqual(self.view('a')['transport']['public_disruptions'],[])
        self.tick();self.tick();self.tick() # Turn 14, sea transit completed.
        self.assertEqual(self.w['transport']['freight'][fid]['tile'],'t-12-04')
        self.assertEqual(self.w['seats']['b']['food'],before['b'])
        self.tick() # Turn 15, final transfer arrived.
        self.assertEqual(self.w['transport']['freight'][fid]['delivered_turn'],15)
        self.assertEqual(self.w['transport']['freight'][fid]['food_reserved'],0)
        self.assertEqual(self.w['seats']['b']['food'],before['b']+4)
        events=self.tick((('b','accept_freight',fid,0),))
        self.assertFalse(any(e['kind']=='freight_delivered' for e in events))
        self.assertEqual(self.w['seats']['b']['food'],before['b']+4)
        self.assertEqual(self.w['seats']['b']['food']+self.w['seats']['a']['food'], sum(before.values()))

    def test_private_channels_cannot_make_a_route_neither_governor_knows(self):
        self.set_options({**self.options,'public_water_tiles':[],'public_port_sites':['t-10-04','t-13-04'],
                          'sea_tiles':['t-11-04','t-12-04','t-11-05','t-12-05'],
                          'river_reaches':[],
                          'disruptions':[]})
        self.build();fid=self.declare_public_offer()
        for s in ('a','b'):
            # Force an observer who knows the published end berths but not the
            # inland sea crossing cell used after the canonical route is closed.
            self.w['memory'][s].pop('t-11-05',None);self.w['memory'][s].pop('t-12-05',None)
        cfg=deepcopy(self.cfg)
        cfg['transport']['disruptions']=[{'turn':9,'edge':'sea:t-11-04@t-12-04'}]
        self.cfg=cfg
        self.tick((('b','accept_freight',fid,0),))
        self.assertFalse(self.w['transport']['freight'])
        self.assertTrue(any(x.get('reason')=='no shared visible civilian route between the named ports' for x in self.events))

    def test_port_transfer_cancels_private_project_and_restoration_reopens_existing_port(self):
        self.expand_real_territory()
        self.tick((('a','build_port','t-10-04@t-11-04',3),))
        self.tick(change=lambda out:out['ownership'].update({'t-10-04':'d'}))
        self.assertNotIn(self.pid_a,self.w['transport']['projects'])
        self.assertIn('port_cancelled',[x['kind'] for x in self.events])
        def restore_and_produce(out):
            out['ownership']['t-10-04']='a'
            out['seats']['a']['timber']+=3
        self.tick(change=restore_and_produce)
        self.tick((('a','build_port','t-10-04@t-11-04',3),))
        self.tick((('a','work_port',self.pid_a,2),));self.tick((('a','work_port',self.pid_a,2),))
        self.tick(change=lambda out:out['ownership'].update({'t-10-04':'d'}))
        self.assertFalse(self.w['transport']['ports'][self.pid_a]['open'])
        self.assertEqual(self.w['transport']['ports'][self.pid_a]['seat'],'a')
        self.tick(change=lambda out:out['ownership'].update({'t-10-04':'a'}))
        self.assertTrue(self.w['transport']['ports'][self.pid_a]['open'])
        self.assertIn('port_reopened',[x['kind'] for x in self.events])

    def test_acceptance_is_deterministic_across_ordered_serialization(self):
        self.build();fid=self.declare_public_offer()
        before=deepcopy(self.w)
        self.tick((('b','accept_freight',fid,0),))
        result=deepcopy(self.w)
        self.w=json.loads(json.dumps(before,sort_keys=True))
        self.tick((('b','accept_freight',fid,0),))
        self.assertEqual(self.w,result)
        self.assertEqual(e.digest(self.w),e.digest(result))

    def test_simultaneous_acceptance_does_not_prefer_low_seat_id(self):
        self.set_options({**self.options,'sea_tiles':['t-11-04','t-12-04','t-12-05'],
                          'public_water_tiles':['t-11-04','t-12-04','t-12-05'],
                          'public_port_sites':['t-10-04','t-13-04','t-13-05']})
        self.build()
        w=self.w;wc=w['transport'];k='port-t-13-05'
        w['ownership']['t-13-05']='c'
        wc['ports'][k]={'seat':'c','tile':'t-13-05','berth':'t-12-05','open':True,'id':k,'opened_turn':7}
        e.refresh_visibility(self.c,w,w['turn'])
        wc['offers']={j:{'id':j,'sender':'a','recipient':s,'origin':self.pid_a,
            'destination':p,'posted':7,'expires':9,'food':4}
            for j,s,p in [('offer-test-b','b',self.pid_b),('offer-test-c','c',k)]}
        w['seats']['a']['food']=5
        self.tick((('b','accept_freight','offer-test-b',0),('c','accept_freight','offer-test-c',0)))
        self.assertEqual([x['seat'] for x in self.events if 'exceed' in x.get('reason','')],['b','c'])
        self.assertFalse(self.w['transport']['freight'])
        self.assertEqual(self.w['seats']['a']['food'],5)

    def test_semantic_checks_guard_mode_geometry(self):
        for patch in ({'sea_tiles':['t-06-04']},{'public_port_sites':['t-06-04']},
                      {'river_reaches':[{'from':'t-11-04','to':'t-12-04'}]},
                      {'disruptions':[{'turn':9,'edge':'road:t-11-04@t-12-04'}]},
                      {'disruptions':[{'turn':26,'edge':'sea:t-11-04@t-12-04'}]}):
            with self.assertRaises(ValueError):t.prepare(self.c,{**self.options,**patch})

if __name__=='__main__':unittest.main()
