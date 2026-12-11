"""Standalone contract checks for the school-neutral civilian settlement layer."""
from copy import deepcopy
import json
import unittest

import engine as e
import settlement as settle
import society


class SettlementTests(unittest.TestCase):
    def setUp(self):
        raw=e.scenario_state(e.load_config())
        raw.update(extended=True,society=True)
        self.c=e.prepare(raw);self.w=e.start(self.c);settle.initialize(self.w)
        self.events=[]
        self.a='post-t-06-05';self.b='post-t-17-05'
        self.make_site(self.a,'a','t-06-05')
        self.make_site(self.b,'b','t-17-05')

    def ev(self,kind,seat,text,**fields):
        self.events.append(dict(kind=kind,seat=seat,text=text,**fields))

    def make_site(self,id,seat,tile):
        self.w['ownership'][tile]=seat
        self.w['settlements'].append(dict(id=id,seat=seat,tile=tile,name='Example Outpost',level=1,projects=[]))
        e.refresh_visibility(self.c,self.w,self.w['turn'])

    def snapshot(self,s):
        return settle.observation(self.w,s,e.observe(self.c,self.w,s,self.w['turn']))

    def step(self,name,target,effort,s='a',after_plan=None):
        local=settle.observation(self.w,s,e.observe(self.c,self.w,s,self.w['turn']))
        out=deepcopy(self.w)
        if after_plan:after_plan(out)
        self.events=[]
        settle.advance(self.w,out,{s:{'order':name,'target':target,'effort':effort}}, {s:local},self.w['turn'],self.ev)
        out['turn']+=1;e.refresh_visibility(self.c,out,out['turn']);self.w=out

    def establish(self):
        self.step('colonize',self.a+'@a-hearth',3)
        self.step('work_colony',self.a,2)
        self.step('work_colony',self.a,2)

    def test_owned_connected_candidates_and_cohort_eligibility(self):
        abandoned='post-t-06-14'
        self.make_site(abandoned,'a','t-06-14')
        targets=self.snapshot('a')['targets']['colonize']
        self.assertEqual(targets,[self.a+'@a-hearth',self.a+'@a-river'])
        self.assertNotIn(abandoned+'@a-hearth',targets)
        self.assertNotIn(self.b+'@a-hearth',targets)
        self.assertNotIn(self.a+'@b-hearth',targets)
        loc=self.w['society']['a']['cohorts']['a-hearth']
        loc['population']=4
        self.assertNotIn(self.a+'@a-hearth',self.snapshot('a')['targets']['colonize'])

    def test_housing_queue_charges_once_and_location_does_not_mint_residents(self):
        stock=self.w['seats']['a']
        n,free,shelter=stock['population'],stock['workers'],stock['shelter']
        cohort=self.w['society']['a']['cohorts']['a-hearth']
        p=cohort['population'];cohort_shelter=cohort['shelter']
        town=lambda:next(t for t in self.w['settlements'] if t['id']==self.a)
        self.step('colonize',self.a+'@a-hearth',3)
        self.assertEqual(self.events[0]['deltas'],{'food':-4,'timber':-4})
        self.assertEqual(town()['development'],'queued')
        self.assertEqual(town()['level'],1)
        self.assertEqual(self.w['seats']['a']['food'],stock['food']-4)
        self.assertEqual(self.w['seats']['a']['timber'],stock['timber']-4)
        self.assertFalse(settle.is_protected(self.w,town()['tile']))
        self.step('work_colony',self.a,1)
        self.assertEqual(self.events[0]['kind'],'colony_deferred')
        self.assertEqual(self.w['settlement_development']['projects'][self.a]['work_done'],0)
        self.step('work_colony',self.a,2)
        self.assertEqual(self.events[0]['kind'],'colony_worked')
        self.assertEqual(town()['level'],1)
        self.step('work_colony',self.a,2)
        self.assertEqual(self.events[0]['kind'],'colony_founded')
        self.assertEqual(self.events[0]['deltas'],{'shelter':4})
        self.assertEqual(self.w['seats']['a']['population'],n)
        self.assertEqual(self.w['seats']['a']['workers'],free)
        self.assertEqual(self.w['seats']['a']['shelter'],shelter+4)
        self.assertEqual(self.w['seats']['a']['food'],stock['food']-4)
        self.assertEqual(self.w['seats']['a']['timber'],stock['timber']-4)
        actual=self.w['society']['a']['cohorts']['a-hearth']
        self.assertEqual(actual['population'],p)
        self.assertEqual(actual['shelter'],cohort_shelter+4)
        self.assertEqual((town()['id'],town()['level'],town()['population']),(self.a,2,3))
        self.assertTrue(settle.is_protected(self.w,town()['tile']))
        self.assertNotIn(self.a,self.snapshot('a')['targets']['work_colony'])
        self.assertFalse(any(t.startswith(self.a+'@') for t in self.snapshot('a')['targets']['colonize']))

    def test_cancel_and_ownership_change_do_not_copy_private_cohort(self):
        self.step('colonize',self.a+'@a-hearth',3)
        self.step('cancel_colony',self.a,0)
        self.assertEqual(self.events[0]['kind'],'colony_cancelled')
        self.assertNotIn(self.a,self.w['settlement_development']['projects'])
        self.assertEqual(self.w['seats']['a']['timber'],4)
        self.step('colonize',self.a+'@a-hearth',3)
        self.events=[]
        settle.on_transfer(self.w,'t-06-05','b',self.ev)
        self.assertEqual(self.events[0]['kind'],'colony_cancelled')
        self.assertNotIn('cohort',self.events[0])
        self.assertNotIn(self.a,self.w['settlement_development']['projects'])
        self.assertNotIn('development',next(t for t in self.w['settlements'] if t['id']==self.a))
        self.assertEqual(self.snapshot('b')['settlement_development']['projects'],{})

    def test_collapsing_work_or_population_fails_without_new_charges(self):
        start=self.w['seats']['a']['food']
        self.step('colonize',self.a+'@a-hearth',2)
        self.assertEqual(self.w['seats']['a']['food'],start)
        self.step('colonize',self.a+'@a-hearth',3)
        self.step('work_colony',self.a,2)
        self.step('work_colony',self.a,2,after_plan=lambda out: out['society']['a']['cohorts']['a-hearth'].update(population=3))
        self.assertEqual(self.events[0]['kind'],'colony_deferred')
        self.assertEqual(self.w['settlement_development']['projects'][self.a]['work_done'],1)
        self.assertEqual(self.w['seats']['a']['food'],start-4)
        self.assertNotIn(self.a,self.w['settlement_development']['colonies'])

    def test_local_meals_reconcile_with_aggregate_policy_and_preserve_privacy(self):
        self.establish()
        s=self.w['seats']['a'];s['food']=3
        society.feed(self.w,'a',0,self.ev)
        food=s['food']
        settle.after_feed(self.w,'a',4,self.ev)
        loc=self.w['settlement_development']['colonies'][self.a]
        home=next(x for x in self.w['settlements'] if x['id']=='home-a')
        city=next(x for x in self.w['settlements'] if x['id']==self.a)
        self.assertEqual(home['population']+loc['population'],s['population'])
        self.assertEqual(loc['meals_served']+loc['meals_missing'],loc['population'])
        self.assertGreater(loc['meals_missing'],0)
        self.assertEqual(s['food'],food)
        self.assertNotIn('cohort',city)
        self.assertNotIn('meals_missing',city)
        self.assertNotIn(self.a,self.snapshot('b')['settlement_development']['colonies'])
        s['food']=50
        society.feed(self.w,'a',1,self.ev)
        settle.after_feed(self.w,'a',5,self.ev)
        self.assertEqual((loc['meals_served'],loc['meals_missing'],loc['stability']),(3,0,1))

    def test_sorted_roundtrip_and_identity(self):
        self.establish()
        original=deepcopy(self.w)
        restored=json.loads(json.dumps(self.w,sort_keys=True))
        self.assertEqual(restored,original)
        self.assertEqual(e.digest(restored),e.digest(original))
        for state in (restored,original):
            state['seats']['a']['food']=3
            society.feed(state,'a',5,lambda *x,**kw:None)
            settle.after_feed(state,'a',6,lambda *x,**kw:None)
        self.assertEqual(restored,original)

    def test_share_has_exact_total_and_never_exceeds_need(self):
        for size in range(1,15):
            for turn in range(6):
                need={'a':size,'b':2,'c':5}
                for count in range(size+9):
                    served=settle._share(count,need,turn)
                    self.assertEqual(sum(served.values()),min(count,sum(need.values())))
                    self.assertTrue(all(0<=v<=need[k] for k,v in served.items()))

if __name__=='__main__':unittest.main()
