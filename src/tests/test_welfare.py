from copy import deepcopy
import unittest

import welfare as f


class WelfareTest(unittest.TestCase):
    def setUp(self):
        self.w=f.initialize({'turn':0,'seats':{s:{'workers':12,'timber':8,'food':7} for s in 'ab'},
                  'society':{s:{'cohorts':{s+'-hearth':{'fed':7,'missing':0},
                            s+'-river':{'fed':7,'missing':0}}} for s in 'ab'}})
        self.events=[]

    def ev(self,k,s,txt,**kwargs):self.events.append((k,s,kwargs))

    def step(self,order='none',target='',effort=0,drought=False):
        w=self.w;out=deepcopy(w);i=w['turn'];out['turn']=i+1
        obs={s:f.observation(w,s,{'home':f't-{s}-home','harvest':1 if drought else 3,
                                   'targets':{}}) for s in 'ab'}
        active={s:dict(order=order if s=='a' else 'none',target=target,effort=effort) for s in 'ab'}
        f.advance(w,out,active,obs,i,self.ev)
        self.w=out

    def grow(self,drought=False):
        home='t-a-home'
        self.step('establish_garden',home,2)
        self.step('tend_garden',home,2)
        self.step('tend_garden',home,2,drought=drought)

    def test_harvest_and_distribute_marker_inventory_once_without_adding_food(self):
        self.grow()
        self.assertEqual(self.w['seats']['a']['timber'],6)
        stock=self.w['welfare']['a']
        self.assertEqual(f._balance(stock),4)
        f.after_feed(self.w,'a',3,self.ev)
        self.assertEqual(f._balance(stock),2)
        self.assertEqual(stock['cohorts']['a-hearth']['variety'],1)
        self.assertEqual(stock['cohorts']['a-river']['variety'],1)
        self.assertEqual(self.w['seats']['a']['food'],7)
        with self.assertRaisesRegex(ValueError,'already settled'):
            f.after_feed(self.w,'a',3,self.ev)

    def test_matched_equal_meals_different_variety_or_sanitation(self):
        self.grow(drought=True)
        common=deepcopy(self.w)
        fresh=deepcopy(common); lacking=deepcopy(common); buffered=deepcopy(common)
        lacking['welfare']['a']['stock']=[]
        buffered['welfare']['a']['stock']=[]
        buffered['ecology']={'services':{'a':{'sanitation':True,'last_work_loss':0}}}
        for w in (fresh,lacking,buffered):
            w['welfare']['a']['cohorts']['a-hearth']['strain']=3
            before=deepcopy(w['society']['a'])
            f.after_feed(w,'a',3,self.ev)
            self.assertEqual(w['society']['a'],before)
            self.assertEqual(w['seats']['a']['food'],7)
        self.assertEqual([w['welfare']['a']['cohorts']['a-hearth']['strain']
                          for w in (fresh,lacking,buffered)],[2,4,3])
        self.assertEqual([w['seats']['a']['workers'] for w in (fresh,lacking,buffered)],[12,11,12])

    def test_storage_expiry_and_rights_hold_or_release(self):
        self.grow()
        self.step('variety_policy','hold')
        f.after_feed(self.w,'a',4,self.ev)
        self.assertEqual(f._balance(self.w['welfare']['a']),4)
        self.step(); self.step(); self.step()
        self.assertEqual(f._balance(self.w['welfare']['a']),0)
        self.assertTrue(any(k=='variety_spoiled' and e['variety_delta']==-4 for k,s,e in self.events))
        ob=f.observation(self.w,'b',{'home':'t-b-home','targets':{}})
        self.assertFalse(ob['welfare']['gardens'])
        self.assertNotIn('t-a-home',ob['targets']['establish_garden'])

    def test_lower_access_distribution_not_extra_meal_or_a_double_labor_penalty(self):
        self.grow()
        self.w['welfare']['a']['stock'][0]['stock']=1
        self.step('variety_policy','lower_access_first')
        self.w['society']['a']['cohorts']['a-river'].update(fed=2,missing=5)
        self.w['ecology']={'services':{'a':{'sanitation':False,'last_work_loss':1}}}
        self.w['welfare']['a']['cohorts']['a-river']['strain']=4
        x=f.after_feed(self.w,'a',4,self.ev)
        self.assertEqual(x,0)
        self.assertEqual(self.w['welfare']['a']['cohorts']['a-river']['variety'],1)
        self.assertEqual(self.w['welfare']['a']['cohorts']['a-hearth']['variety'],0)
        self.assertEqual(self.w['society']['a']['cohorts']['a-river']['fed'],2)

    def test_unfed_household_no_variety_credit(self):
        self.grow()
        self.w['society']['a']['cohorts']['a-river'].update(fed=0,missing=7)
        f.after_feed(self.w,'a',3,self.ev)
        self.assertEqual(self.w['welfare']['a']['cohorts']['a-river']['variety'],0)
        self.assertEqual(f._balance(self.w['welfare']['a']),3)
