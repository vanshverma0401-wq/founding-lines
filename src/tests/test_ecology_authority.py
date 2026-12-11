"""Equal legal authority without removing any independently functioning water policy."""
import copy
import json
import tempfile
import unittest
from pathlib import Path

import ecology
import engine
from orders import interpret, OrderTargetError
from release_acceptance_founding_fairness import audit


class EqualBasinAuthority(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base=engine.scenario_state(engine.load_config(engine.ROOT/'scenario-full-scope-candidate.json'))
        cls.equal={**cls.base,'ecology_authority':'equal_charts'}

    def test_exact_founding_mirrors_and_same_authority(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'scenario.json'
            p.write_text(json.dumps(self.base))
            baseline=audit(p)
            self.assertEqual(baseline['founding_menu_count_mismatches'].get('water_priority'),
                             dict(zip('abcd',(1,1,0,0))))
            p.write_text(json.dumps(self.equal))
            equal=audit(p)
        self.assertTrue(equal['initial_pass_core_mirrors'])
        self.assertEqual(equal['founding_menu_count_mismatches'],{})
        c=engine.prepare(self.equal);w=engine.start(c)
        for s in engine.SEATS:
            b=ecology.for_seat(w,s)
            o=engine.observe(c,w,s,0)
            self.assertEqual(o['ecology']['basin']['authority'],'equal_charts')
            self.assertEqual(o['targets']['water_priority'],[b['id']])
            self.assertEqual(o['targets']['water_share'],[])
            self.assertIn('Both basin governors may request',engine.prompt(o))
            self.assertEqual(interpret({'order':'water_priority','target':b['id']},o)['target'],b['id'])
            other='basin-bd' if b['id']=='basin-ac' else 'basin-ac'
            with self.assertRaises(OrderTargetError):
                interpret({'order':'water_priority','target':other},o)

    def world(self,seed=2):
        return ecology.initialize({'fields':{f'field-{s}':{'id':f'field-{s}','seat':s,'tile':s,'progress':2,'status':'tended'}
                                           for s in engine.SEATS},
                                   'seats':{s:{} for s in engine.SEATS}},seed,ecology.EQUAL_AUTHORITY)

    def step(self,w,i,orders):
        obs={s:ecology.observation(w,s,{'fields':w['fields'],'harvest':1,
                                       'home':s,'turn':i+1,'targets':{'harvest':[f'field-{s}']}})
             for s in engine.SEATS}
        action={s:{'order':k,'target':t,'effort':1 if k=='harvest' else 0} for s,(k,t) in orders.items()}
        out=copy.deepcopy(w);events=[]
        ecology.advance(w,out,action,obs,i,lambda k,s,text,**details:events.append((k,s,details)))
        return out,events

    def test_each_partner_can_realize_priority_and_restore_share(self):
        for s in 'ac':
            with self.subTest(governor=s):
                w=self.world()
                w,claims=self.step(w,0,{s:('water_priority','basin-ac')})
                self.assertEqual(ecology.for_seat(w,s)['priority_seat'],s)
                self.assertEqual(claims[0][2]['private_to'],['a','c'])
                w,_=self.step(w,1,{x:('harvest',f'field-{x}') for x in 'ac'})
                allocation=ecology.for_seat(w,s)['allocations']
                self.assertEqual([x for x,a in allocation.items() if a['approved']],[s])
                credits={x:ecology.field_yield(w,x,f'field-{x}',x,5,lambda *a,**k:None) for x in 'ac'}
                self.assertEqual(credits[s],7)
                self.assertEqual(sum(credits.values()),12)
                w,_=self.step(w,2,{'c' if s=='a' else 'a':('water_share','basin-ac')})
                self.assertEqual((ecology.for_seat(w,s)['rights'],ecology.for_seat(w,s)['priority_seat']),('share',None))

    def test_simultaneous_opposing_claims_have_no_seat_order_bias(self):
        w=self.world();ab={'a':('water_priority','basin-ac'),'c':('water_priority','basin-ac')}
        forward,events=self.step(w,0,ab)
        reverse,r_events=self.step(w,0,dict(reversed(list(ab.items()))))
        self.assertEqual((forward,events),(reverse,r_events))
        self.assertEqual(ecology.for_seat(forward,'a')['rights'],'share')
        self.assertEqual(events[0][0],'water_rights_unchanged')
        # A valid reciprocal share restoration and priority request conflict too.
        w,_=self.step(w,0,{'a':ab['a']})
        out,events=self.step(w,1,{'a':('water_share','basin-ac'),'c':ab['c']})
        self.assertEqual(ecology.for_seat(out,'c')['priority_seat'],'a')
        self.assertEqual(events[0][0],'water_rights_unchanged')

    def test_invalid_profile_does_not_create_independent_water_system(self):
        with self.assertRaisesRegex(ValueError,'with ecology enabled'):
            engine.prepare({**self.equal,'ecology':False})
        with self.assertRaisesRegex(ValueError,'equal_charts'):
            engine.prepare({**self.equal,'ecology_authority':True})


if __name__=='__main__':unittest.main()
