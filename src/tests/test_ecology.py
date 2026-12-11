from copy import deepcopy
import unittest
from unittest.mock import patch

import ecology


class EcologyTest(unittest.TestCase):
    def setUp(self):
        self.events=[]

    def ev(self,k,s,text,**kwargs):
        self.events.append((k,s,kwargs))

    def world(self,seed):
        fields={}
        for s,t in zip('abcd',('t-05-04','t-18-04','t-05-11','t-18-11')):
            fid=f'field-{s}';fields[fid]={'id':fid,'seat':s,'tile':t,'status':'tended'}
        return ecology.initialize({'fields':fields,'seats':{s:{'timber':8,'workers':12} for s in 'abcd'},
                'society':{s:{'cohorts':{s+'-x':{'missing':2},s+'-y':{'missing':0}}} for s in 'abcd'}},seed)

    def observe(self,w,turn,h):
        return {s:ecology.observation(w,s,{'fields':{k:f for k,f in w['fields'].items() if f['seat']==s},
                                          'harvest':h,'turn':turn,'home':'home-'+s,
                                          'targets':{'harvest':['field-'+s]}}) for s in 'abcd'}

    def draw(self,w,i,priority,h=1):
        ecology.for_seat(w,'a')['rights']=priority
        out=deepcopy(w);obs=self.observe(w,i+1,h)
        orders={s:{'order':'harvest','effort':1,'target':'field-'+s} for s in 'ac'}
        ecology.advance(w,out,orders,obs,i,self.ev)
        yield_={}
        for s in 'ac':
            f=w['fields']['field-'+s]
            yield_[s]=ecology.field_yield(out,s,f['id'],f['tile'],6,self.ev)
        return out,yield_

    def test_same_setup_allocation_policy_has_downstream_consequence(self):
        w=self.world(seed=2)  # Turn 1 equitable policy prioritizes downstream.
        one,a=self.draw(w,0,'share')
        two,b=self.draw(w,0,'priority')
        self.assertEqual(a,{'a':6,'c':8})
        self.assertEqual(b,{'a':8,'c':6})
        self.assertEqual(ecology.for_seat(one,'c')['drawn'],1)
        self.assertEqual(ecology.for_seat(two,'c')['drawn'],1)
        self.assertEqual(ecology.for_seat(one,'b')['drawn'],0)
        with self.assertRaisesRegex(ValueError,'already used'):
            ecology.field_yield(one,'c','field-c','t-05-11',6,self.ev)

    def test_held_out_seed_and_normal_supply_never_oversubscribe(self):
        w=self.world(seed=27)
        for i,h in enumerate([3,3,1,2,1,1,3]):
            a,_=self.draw(w,i,'share',h)
            self.assertEqual(a,self.draw(w,i,'share',h)[0])
            b=ecology.for_seat(a,'a')
            self.assertEqual(b['drawn'],b['capacity'])
            w=a
        self.assertEqual(w['ecology']['fields']['field-c']['fertility'],0)

    def test_policy_effect_next_turn_and_target_is_private(self):
        w=self.world(seed=2); out=deepcopy(w);obs=self.observe(w,1,1)
        self.assertEqual(obs['a']['targets']['water_priority'],['basin-ac'])
        self.assertEqual(obs['c']['targets']['water_priority'],[])
        self.assertEqual(set(obs['c']['ecology']['soil']),{'field-c'})
        self.assertNotIn('allocations',obs['c']['ecology']['basin'])
        ecology.advance(w,out,{'a':{'order':'water_priority','target':'basin-ac','effort':0}},obs,0,self.ev)
        self.assertEqual(ecology.for_seat(out,'a')['rights'],'priority')
        final,y=self.draw(out,1,'priority')
        self.assertEqual(y['c'],6)
        self.assertEqual(ecology.for_seat(final,'c')['drawn'],1)

    def test_rest_offsets_depletion(self):
        w=self.world(6)
        for i in range(4):w,_=self.draw(w,i,'priority')
        self.assertEqual(w['ecology']['fields']['field-a']['fertility'],0)
        w['fields']['field-a']['status']='harvested'
        out=deepcopy(w)
        ecology.advance(w,out,{'a':{'order':'rest_field','target':'field-a','effort':1}},
                        self.observe(w,5,1),4,self.ev)
        self.assertEqual(out['ecology']['fields']['field-a']['fertility'],0)
        ecology.advance(w,out,{'a':{'order':'rest_field','target':'field-a','effort':2}},
                        self.observe(w,5,1),4,self.ev)
        self.assertEqual(out['ecology']['fields']['field-a']['fertility'],2)

    @patch('ecology.shock',return_value=True)
    def test_sanitation_buffer_same_fictional_service_event(self,unused):
        w=self.world(11); a=deepcopy(w);b=deepcopy(w)
        ecology.advance(w,b,{'a':{'order':'build_sanitation','target':'home-a','effort':2}},
                        self.observe(w,1,1),0,self.ev)
        self.assertEqual(b['seats']['a']['timber'],4)
        self.assertEqual(ecology.welfare(a,'a',0,self.ev),1)
        self.assertEqual(ecology.welfare(b,'a',0,self.ev),0)
        self.assertEqual((a['seats']['a']['workers'],b['seats']['a']['workers']),(11,12))


if __name__=='__main__':unittest.main()
