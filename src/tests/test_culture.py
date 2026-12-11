from copy import deepcopy
import unittest

import culture


class CultureTest(unittest.TestCase):
    def setUp(self):
        self.w=culture.initialize({'turn':0,'seats':{s:{'food':16,'timber':16} for s in 'abc'},
                 'society':{s:{'cohorts':{s+'-hearth':{'population':7,'missing':0},
                            s+'-river':{'population':7,'missing':0}}} for s in 'abc'}})
        self.events=[]

    def ev(self,k,s,text,**payload):
        self.events.append((k,s,payload))

    def obs(self,s,contacts=None):
        return culture.observation(self.w,s,{'turn':self.w['turn']+1,
               'contacts':{k:k.upper() for k in 'ab' if k!=s} if contacts is None else contacts,
               'targets':{}})

    def step(self,orders):
        prev=self.w; out=deepcopy(prev); i=prev['turn']; out['turn']=i+1
        obs={s:self.obs(s) for s in 'abc'}
        active={s:dict(order=k,target=t,effort=e) for s,(k,t,e) in orders.items()}
        culture.advance(prev,out,active,obs,i,self.ev)
        self.w=out

    def test_exchange_requires_archive_contacts_and_delay(self):
        self.assertEqual(self.obs('a')['targets']['share_practice'],[])
        self.step({'a':('archive_practice','practice-a-hearth',2)})
        self.assertEqual(self.obs('a',{})['targets']['share_practice'],[])
        self.step({'a':('share_practice','practice-a-hearth@b',1)})
        key='practice-x-a-b-002'
        self.assertIn(key,self.obs('a')['culture']['exchanges'])
        self.assertNotIn(key,self.obs('b')['culture']['exchanges'])
        self.assertEqual(self.events[-1][2]['private_to'],['a'])
        self.step({'b':('study_import',key,2)}) # turn 3 too early
        self.assertNotIn(key,self.obs('b')['culture']['exchanges'])
        self.step({'b':('study_import',key,2)}) # turn 4 arrives after decision snapshot
        self.assertEqual(self.obs('b')['targets']['study_import'],[key])
        self.assertEqual(self.obs('b')['culture']['education_points'],0)
        self.assertNotIn(key,self.obs('c')['culture']['exchanges'])
        self.assertEqual(self.w['seats']['a']['timber'],12)
        self.assertEqual(self.w['seats']['b']['timber'],16)

    def test_study_learns_peer_practice_without_replacing_local_identity(self):
        prior=deepcopy(self.obs('b')['culture']['traditions'])
        self.step({'a':('archive_practice','practice-a-hearth',2)})
        self.step({'a':('share_practice','practice-a-hearth@b',1)})
        self.step({});self.step({})
        before=self.obs('b')
        self.assertEqual(culture.production_bonus(self.w,'b',{'farm':3,'wood':3}),(0,0))
        self.step({'b':('study_import',before['targets']['study_import'][0],2)})
        new=self.obs('b')['culture']
        self.assertEqual(prior,new['traditions'])
        self.assertEqual(new['education_points'],2)
        record=new['studied']['practice-a-hearth']['copy']
        self.assertEqual((record['origin_seat'],record['origin_cohort'],record['version']),('a','a-hearth',1))
        self.assertEqual(self.w['seats']['b']['timber'],14)
        self.assertEqual(culture.production_bonus(self.w,'b',{'farm':3,'wood':3}),(1,0))
        self.assertEqual(culture.production_bonus(self.w,'b',{'farm':0,'wood':3}),(0,0))
        self.step({'b':('study_import',before['targets']['study_import'][0],2)})
        self.assertEqual(self.w['seats']['b']['timber'],14)

    def test_festival_participation_is_local_and_never_double_charged(self):
        self.step({'a':('archive_practice','practice-a-river',2)})
        self.w['society']['a']['cohorts']['a-river']['missing']=5
        self.step({'a':('festival','practice-a-river',2)})
        r=self.obs('a')['culture']['traditions']['practice-a-river']
        self.assertEqual((r['attendance_total'],r['wellbeing']),(2,2))
        self.assertEqual(self.obs('a')['culture']['traditions']['practice-a-hearth']['wellbeing'],0)
        self.assertEqual(self.w['seats']['a']['food'],13)
        self.step({'a':('festival','practice-a-river',2)})
        self.assertEqual(self.w['seats']['a']['food'],13)
        self.assertEqual(self.events[-1][0],'culture_deferred')
        self.assertEqual(set(self.obs('c')['culture']['traditions']),{'practice-c-hearth','practice-c-river'})

    def test_unchanged_exchange_replay_deterministic(self):
        init=deepcopy(self.w)
        sequence=[{'b':('archive_practice','practice-b-river',2)},
                  {'b':('share_practice','practice-b-river@a',1)},{},{},
                  {'a':('study_import','practice-x-b-a-002',2)}]
        for r in sequence:self.step(r)
        expected=(self.w,self.events)
        self.w=init;self.events=[]
        for r in sequence:self.step(r)
        self.assertEqual((self.w,self.events),expected)
        self.assertEqual(culture.production_bonus(self.w,'a',{'farm':3,'wood':3}),(0,1))
