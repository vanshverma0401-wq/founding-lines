from copy import deepcopy
import unittest

import generations as g


class GenerationsTest(unittest.TestCase):
    def setUp(self):
        self.w=g.initialize({'turn':0,'seats':{s:{'population':14,'timber':10} for s in 'ab'},
               'society':{s:{'capabilities':[], 'cohorts':{s+'-hearth':{'population':7},
                          s+'-river':{'population':7}}} for s in 'ab'},
               'settlement_development':{'colonies':{}}})
        self.events=[]

    def ev(self,k,s,text,**payload):
        self.events.append((k,s,payload))

    def step(self,order,target,effort=2):
        prev=self.w;after=deepcopy(prev); i=prev['turn']; now=i+1;after['turn']=now
        o=g.observation(prev,'a',{'targets':{}})
        g.advance(prev,after,{'a':dict(order=order,target=target,effort=effort)}, {'a':o},i,self.ev)
        g.reconcile(after,'a',now,self.ev);self.w=after

    def test_population_ledger_follows_moves_entries_exits_and_aging(self):
        a=self.w['generations']['a']; orig=set(a['residents'])
        self.w['settlement_development']['colonies']['post-one']={'id':'post-one','seat':'a','cohort':'a-river','population':3}
        g.reconcile(self.w,'a',1,self.ev)
        self.assertEqual(set(a['residents']),orig)
        self.assertEqual(sum(p['place']=='post-one' for p in a['residents'].values()),3)
        self.assertEqual(a['moves'],3)
        self.assertIn(('home-a','post-one'),[(x[2]['origin'],x[2]['destination']) for x in self.events if x[0]=='resident_relocated'])
        self.assertTrue(any(x[0]=='resident_aged' and x[2]['age_band']=='elder' for x in self.events))
        local=self.w['society']['a']['cohorts']
        local['a-river']['population']+=1;self.w['seats']['a']['population']+=1
        g.reconcile(self.w,'a',2,self.ev)
        self.assertEqual((len(a['residents']),a['entries']),(15,1))
        local['a-river']['population']-=2;self.w['seats']['a']['population']-=2
        g.reconcile(self.w,'a',3,self.ev)
        self.assertEqual((len(a['residents']),a['exits']),(13,2))
        self.assertEqual(sum(p['place']=='post-one' for p in a['residents'].values()),3)
        self.assertEqual(self.w['seats']['a']['population'],13)

    def test_learning_school_requires_material_turns_and_known_targets(self):
        o=g.observation(self.w,'a',{'targets':{}})
        self.assertEqual(o['targets']['enroll_occupation'],[])
        self.w['society']['a']['capabilities'].append('learning_house')
        unknown='resident-b-0002@grower'
        self.step('enroll_occupation',unknown)
        sid='resident-a-0002'
        self.step('enroll_occupation',sid+'@grower')
        self.assertEqual(self.w['seats']['a']['timber'],7)
        self.step('teach_occupation',sid,1)
        self.assertEqual(self.w['generations']['a']['school']['progress'],0)
        self.step('teach_occupation',sid)
        self.assertEqual(g.production_bonuses(self.w,'a',{'farm':1,'wood':1}),(0,0))
        self.step('teach_occupation',sid)
        self.assertEqual(g.production_bonuses(self.w,'a',{'farm':1,'wood':1}),(1,0))
        self.assertEqual(g.production_bonuses(self.w,'a',{'farm':0,'wood':1}),(0,0))
        self.assertEqual(self.w['generations']['a']['era'],'scholastic')
        self.assertEqual(self.w['seats']['a']['timber'],7)

    def test_networked_requires_three_graduates_two_trades_and_actual_places(self):
        self.w['society']['a']['capabilities'].append('learning_house')
        for num,kind in [(2,'grower'),(3,'artisan'),(9,'artisan')]:
            who=f'resident-a-{num:04d}'
            self.step('enroll_occupation',who+'@'+kind)
            self.step('teach_occupation',who)
            self.step('teach_occupation',who)
        self.assertEqual(g.production_bonuses(self.w,'a',{'farm':1,'wood':1}),(1,1))
        self.assertEqual(self.w['generations']['a']['era'],'scholastic')
        self.w['settlement_development']['colonies']['post-one']={'id':'post-one','seat':'a','cohort':'a-river','population':3}
        self.step('none','')
        self.assertEqual(self.w['generations']['a']['era'],'networked')
        self.assertEqual(len(self.w['generations']['a']['residents']),14)

    def test_paired_migration_stress_reconciles_and_keeps_private_observations(self):
        fresh=deepcopy(self.w); stress=deepcopy(self.w)
        for i in range(1,12):
            if i in (2,4,6,8):
                stress['society']['a']['cohorts']['a-river']['population']-=1
                stress['seats']['a']['population']-=1
            for w in (fresh,stress):g.reconcile(w,'a',i,self.ev)
        self.assertEqual(len(fresh['generations']['a']['residents']),14)
        self.assertEqual(len(stress['generations']['a']['residents']),10)
        self.assertEqual(stress['generations']['a']['exits'],4)
        o=g.observation(stress,'b',{'targets':{}})
        self.assertEqual(set(o['generations']['by_location']),{'home-b'})
        self.assertEqual(o['generations']['exits'],0)
