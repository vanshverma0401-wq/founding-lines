from copy import deepcopy
from unittest import TestCase
import institutions as council


class LocalCouncil(TestCase):
    def setUp(self):
        self.w={
            'seats':{s:{'timber':10,'population':12,'shelter':13,'lodging_used':0} for s in 'ab'},
            'society':{s:{'cohorts':{f'{s}-hearth':{'population':7,'shelter':7,'strain':0},
                                  f'{s}-river':{'population':5,'shelter':6,'strain':0}}} for s in 'ab'},
        }
        council.initialize(self.w)
        self.events=[]
        self.errors=[]
        self.local=self.w['institutions']['a']
        self.groups=self.w['society']['a']['cohorts']

    def step(self, turn, **orders):
        prior=deepcopy(self.w)
        obs={}
        for s in self.w['institutions']:
            m,t=council.observation(self.w,s,{'turn':turn})
            obs[s]={'institutions':m,'targets':t}
        actions={s:{'order':x[0],'target':x[1],'effort':x[2] if len(x)>2 else 0}
                 for s,x in orders.items()}
        def ev(kind,s,text,**fields): self.events.append((turn,kind,s,fields))
        council.advance(prior,self.w,actions,obs,turn-1,ev,lambda s,x:self.errors.append((s,x)))

    def test_local_mandate_budget_and_group_outcomes(self):
        self.step(1,a=('council_fund','council-a'))
        self.step(2,a=('council_propose','council-a@highest_need'))
        self.assertEqual(self.w['seats']['a']['timber'],6)
        self.assertEqual(self.local['public_timber'],4)
        self.assertEqual(self.groups['a-hearth']['shelter'],7)
        self.assertEqual(self.local['legitimacy'],0)
        self.step(3,a=('council_enact','council-a-002',1))
        self.step(4)
        voted=self.local['active']
        self.assertEqual(voted['status'],'approved')
        self.assertEqual(voted['eligible'],['a-hearth'])
        self.assertEqual(voted['support'],12)
        self.step(5,a=('council_enact','council-a-002',0))
        self.assertEqual(self.local['public_timber'],4)
        self.step(6,a=('council_enact','council-a-002',1))
        self.assertEqual(self.local['public_timber'],2)
        self.assertEqual(self.w['seats']['a']['timber'],6)
        self.assertEqual(self.groups['a-hearth']['shelter'],8)
        self.assertEqual(self.groups['a-river']['shelter'],6)
        self.assertEqual(self.w['seats']['a']['shelter'],14)
        self.assertEqual(self.local['trust'],{'a-hearth':1,'a-river':0})
        self.step(7,a=('council_enact','council-a-002',1))
        self.assertEqual(self.local['public_timber'],2)
        self.assertEqual(sum(e[1]=='council_program_delivered' for e in self.events),1)
        self.assertEqual(len(self.errors),3)

    def test_excluded_majority_rejects_narrow_program(self):
        self.groups['a-river']['strain']=4  # More severe than the larger, crowded Hearth.
        self.step(1,a=('council_propose','council-a@highest_need'))
        self.step(2);self.step(3)
        result=self.local['history'][-1]
        self.assertEqual((result['status'],result['support'],result['residents']),('rejected',5,12))
        self.assertEqual(result['votes'][0]['reason'],'excluded_needy')
        self.assertEqual(self.local['legitimacy'],0)
        self.assertFalse(self.local['active'])

    def test_foreign_request_and_local_one_docket(self):
        self.step(1,a=('council_fund','council-b'),b=('council_propose','council-b@open_access'))
        self.step(2,b=('council_propose','council-b@highest_need'))
        self.assertEqual(len(self.errors),2)
        self.assertEqual(self.w['seats']['a']['timber'],10)
        local,_=council.observation(self.w,'a',{'turn':3})
        self.assertNotIn('council-b',str(local))
        self.step(3);self.step(4,b=('council_withdraw','council-b-001'))
        self.assertEqual(self.w['institutions']['b']['history'][-1]['status'],'withdrawn')

    def test_approval_expires_without_altering_budget(self):
        self.step(1,a=('council_fund','council-a'))
        self.step(2,a=('council_propose','council-a@open_access'))
        self.step(3);self.step(4)
        self.step(5);self.step(6);self.step(7);self.step(8)
        self.assertEqual(self.local['public_timber'],4)
        self.assertEqual(self.local['history'][-1]['status'],'expired')
        self.assertEqual(self.w['seats']['a']['shelter'],13)

    def test_needy_exclusion_affects_trust_after_delivery(self):
        self.groups['a-hearth']['strain']=4
        self.groups['a-river']['strain']=2
        self.step(1,a=('council_fund','council-a'))
        self.step(2,a=('council_propose','council-a@highest_need'))
        self.step(3);self.step(4)
        self.step(5,a=('council_enact','council-a-002',1))
        self.assertEqual(self.local['trust'],{'a-hearth':1,'a-river':-1})
        self.assertEqual(self.local['legitimacy'],0)
        self.assertEqual(self.local['history'][-1]['delivered'][1]['shelter_after'],6)
