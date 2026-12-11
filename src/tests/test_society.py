from copy import deepcopy
import unittest

import society


class SocietyRules(unittest.TestCase):
    def setUp(self):
        self.w=society.initialize({'seats':{s:{'population':14,'workers':12,'shelter':16,
                 'open_lodging':2,'food':14,'timber':12,'assigned_groups':0,'lodging_used':0,
                 'unfed_total':0} for s in 'ab'}})
        self.events=[]

    def ev(self,kind,seat,text,**payload):
        self.events.append((kind,seat,payload))

    def apply(self,i,kind,target,effort=2):
        obs=society.observation(self.w,'a',{'targets':{}})
        next=deepcopy(self.w)
        society.advance(self.w,next,{'a':{'order':kind,'target':target,'effort':effort}},
                        {'a':obs},i,self.ev)
        self.w=next

    def test_withheld_food_and_public_policy_change(self):
        self.w['civic']={'reserves':{'a':{'food':7,'policy':'hold'}}}
        self.apply(0,'ration_policy','reserve_first')
        society.feed(self.w,'a',0,self.ev)
        local=self.w['society']['a'];seat=self.w['seats']['a']
        self.assertEqual([local['cohorts'][k]['missing'] for k in sorted(local['cohorts'])],[0,7])
        self.assertEqual(seat['food'],7)
        self.assertEqual(self.w['civic']['reserves']['a']['food'],7)
        seat['food']=14
        self.w['civic']['reserves']['a']['policy']='supplement_meals'
        society.feed(self.w,'a',1,self.ev)
        self.assertEqual(local['cohorts']['a-river']['missing'],0)
        self.assertEqual(seat['food'],7)
        self.assertEqual(self.w['civic']['reserves']['a']['food'],0)
        release=[e for e in self.events if e[0]=='household_reserve_release']
        self.assertEqual(release[0][2]['deltas'],{'public_food':-7})

    def test_strain_affects_workers_and_departure_not_assignments(self):
        st=self.w['seats']['a'];st.update(workers=9,assigned_groups=3,lodging_used=1,open_lodging=1)
        for i in range(4):
            st['food']=0;society.feed(self.w,'a',i,self.ev)
            if i==1:self.assertEqual(st['workers'],7)
        self.assertEqual((st['population'],st['workers'],st['assigned_groups']),(12,5,3))
        self.assertEqual(self.w['society']['a']['departures'],2)
        for i in range(4,6):
            st['food']=14;society.feed(self.w,'a',i,self.ev)
        self.assertEqual(st['workers'],7)
        self.assertEqual(st['open_lodging'],3)

    def test_growth_is_constrained_by_available_shelter(self):
        st=self.w['seats']['a'];st.update(workers=9,assigned_groups=3,lodging_used=1,open_lodging=1)
        for i in range(4):
            st['food']=20;society.feed(self.w,'a',i,self.ev)
        self.assertEqual((st['population'],st['open_lodging'],st['workers']),(15,0,10))
        self.assertEqual(self.w['society']['a']['arrivals'],1)

    def test_knowledge_alternatives_have_real_turns_and_effects(self):
        self.apply(0,'begin_study','soil_study')
        self.assertEqual(self.w['seats']['a']['timber'],8)
        self.assertEqual(society.production_bonus(self.w,'a'),0)
        self.apply(1,'begin_study','learning_house')
        self.assertEqual(self.events[-1][0],'society_deferred')
        self.apply(2,'work_study','soil_study',1)
        self.assertEqual(self.w['society']['a']['study']['progress'],0)
        self.apply(3,'work_study','soil_study')
        self.apply(4,'work_study','soil_study')
        self.assertEqual(society.production_bonus(self.w,'a'),2)
        self.assertEqual(self.w['seats']['a']['timber'],8)
        self.apply(5,'begin_study','learning_house')
        for i in range(6,9):self.apply(i,'work_study','learning_house')
        self.assertEqual(self.w['seats']['a']['timber'],3)
        self.assertEqual(sorted(self.w['society']['a']['capabilities']),['learning_house','soil_study'])
        g=self.w['society']['a']['cohorts']['a-hearth'];g['strain']=3
        self.w['seats']['a']['food']=14;society.feed(self.w,'a',10,self.ev)
        self.assertEqual(g['strain'],1)

    def test_observation_only_own_groups_and_detached(self):
        o=society.observation(self.w,'a',{'targets':{}})
        self.assertEqual(set(o['society']['cohorts']),{'a-hearth','a-river'})
        o['society']['cohorts']['a-river']['population']=1
        self.assertEqual(self.w['society']['a']['cohorts']['a-river']['population'],7)
        self.assertEqual(set(o['targets']['begin_study']),set(society.STUDIES))
