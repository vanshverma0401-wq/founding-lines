from copy import deepcopy
import unittest

import mobility as m


class MobilityTest(unittest.TestCase):
    def setUp(self):
        self.w=m.initialize({'turn':0,'seats':{s:{'timber':10} for s in 'ab'},
                  'society':{s:{'cohorts':{s+'-hearth':{'worker_base':6,'missing':0},
                            s+'-river':{'worker_base':6,'missing':0}}} for s in 'ab'}})
        self.events=[]
        self.a=self.w['mobility']['a']
        self.total=m._total(self.a)

    def ev(self,k,s,text,**payload):
        self.events.append((k,s,payload))

    def step(self,order,target,effort=2,food=0,wood=0,act=None):
        old=self.w;after=deepcopy(old);i=old['turn']; after['turn']=i+1
        o=m.observation(old,'a',{'targets':{}})
        act=act or {'farm':0,'wood':0}
        m.wages(old,after,'a',act,food,wood,self.ev)
        m.advance(old,after,{'a':dict(order=order,target=target,effort=effort)}, {'a':o},i,self.ev)
        self.w=after;self.a=after['mobility']['a']
        self.assertEqual(m._total(self.a),self.total)

    def test_eligible_but_low_savings_cohort_mobilized_by_paid_grant(self):
        self.step('apprentice','a-river@grower')
        self.assertEqual(self.events[-1][0],'mobility_deferred')
        self.step('tuition_grant','a-river')
        self.assertEqual(self.a['accounts']['a-river']['savings'],2)
        self.assertEqual(self.a['treasury'],23)
        self.step('apprentice','a-river@grower')
        self.assertEqual(self.a['accounts']['a-river']['savings'],0)
        self.assertEqual(self.w['seats']['a']['timber'],8)
        self.step('train_apprentice','a-river',effort=1)
        self.assertEqual(self.a['accounts']['a-river']['course']['work_done'],0)
        self.step('train_apprentice','a-river')
        self.step('train_apprentice','a-river',food=9,act={'farm':3,'wood':0})
        self.assertEqual(self.a['accounts']['a-river']['credentials'],['grower'])
        self.assertEqual(self.a['accounts']['a-river']['savings'],0)
        self.step('none','',food=9,act={'farm':3,'wood':0})
        self.assertEqual(self.a['accounts']['a-river']['savings'],2)
        self.assertEqual(self.events[-1][2]['band_after'],'buffered')

    def test_wage_policy_changes_distribution_under_matched_production(self):
        self.step('pledge_cooperative','a-hearth')
        self.w['society']['a']['cohorts']['a-river']['missing']=5
        self.step('pledge_cooperative','a-river')
        self.assertEqual(self.a['cooperative']['members'],['a-hearth'])
        self.w['society']['a']['cohorts']['a-river']['missing']=2
        self.step('pledge_cooperative','a-river')
        self.assertEqual(self.a['cooperative']['escrow'],2)
        self.a['accounts']['a-hearth']['credentials']=['grower']
        partial=deepcopy(self.w)
        self.step('wage_policy','hardship_first')
        self.step('none','',food=3,act={'farm':1,'wood':0})
        served=self.a['accounts']['a-river']['wages']
        self.w=partial
        self.step('none','')
        self.step('none','',food=3,act={'farm':1,'wood':0})
        self.assertEqual((served,self.a['accounts']['a-river']['wages']),(2,0))
        self.assertEqual(self.a['accounts']['a-hearth']['wages'],2)

    def test_paid_slots_tied_to_actual_production_and_finite_credits(self):
        for ac in self.a['accounts'].values():ac['credentials']=['grower']
        self.step('none','',food=0,act={'farm':5,'wood':0})
        self.assertEqual(self.a['treasury'],24)
        self.step('none','',food=3,act={'farm':1,'wood':0})
        self.assertEqual(self.a['treasury'],22)
        self.a['treasury']=1
        self.total=m._total(self.a)
        self.step('none','',food=15,act={'farm':5,'wood':0})
        self.assertEqual(self.a['treasury'],0)
        self.assertEqual(sum(k['wages'] for k in self.a['accounts'].values()),3)

    def test_no_cross_seat_private_balance_or_menu(self):
        obs=m.observation(self.w,'b',{'targets':{}})
        self.assertEqual(set(obs['mobility']['accounts']),{'b-hearth','b-river'})
        self.assertNotIn('a-river',obs['targets']['tuition_grant'])
        self.assertEqual(obs['targets']['wage_policy'],[])
