from copy import deepcopy
from unittest import TestCase
import market
import revenue


class RevenueTest(TestCase):
    def setUp(self):
        self.home={'a':'t-01-01','b':'t-01-02'}
        self.w=revenue.initialize(market.initialize({
            'seats':{s:{'food':10,'timber':10} for s in self.home},
            'settlements':[{'id':f'home-{s}','seat':s,'tile':t} for s,t in self.home.items()],
            'ownership':{t:s for s,t in self.home.items()},
            'transport':{'freight':{}},'civic':{'cargo':{}},'shipments':[],
        }))
        self.a=self.w['revenue']['local']['a']
        self.b=self.w['revenue']['local']['b']
        self.events=[]
        self.failures=[]

    def observed(self,seat,t):
        return revenue.observation(self.w,seat,{'turn':t})

    def step(self,t,mutate=None,duplicate=False,**orders):
        before=deepcopy(self.w)
        obs={s:{'targets':self.observed(s,t)[1]} for s in self.home}
        active={s:{'order':x[0],'target':x[1]} for s,x in orders.items()}
        def ev(kind,s,summary,**data): self.events.append((t,kind,s,data))
        def fail(s,msg): self.failures.append((t,s,msg))
        if mutate:mutate(self.w)
        revenue.advance(before,self.w,active,obs,t-1,ev,fail)
        if duplicate:revenue.advance(before,self.w,{},obs,t-1,ev,fail)
        tokens=sum(x['tokens'] for x in self.w['market']['workshops'].values())
        taxes=sum(x['treasury']['tokens'] for x in self.w['revenue']['local'].values())
        self.assertEqual(tokens+taxes,24)

    def test_dated_dues_no_overdraw_and_no_double_charge(self):
        self.step(3,a=('set_public_dues','dues-2'))
        self.assertEqual(self.a['treasury']['tokens'],0)
        self.assertEqual(self.a['rates']['dues'],0)
        self.assertEqual(self.observed('a',4)[0]['active_today']['dues'],2)
        self.step(4);self.step(5)
        wa=self.w['market']['workshops']['a']
        wb=self.w['market']['workshops']['b']
        wb['tokens']+=wa['tokens']-3;wa['tokens']=3
        self.step(6,duplicate=True)
        self.assertEqual(wa['tokens'],2)
        self.assertEqual(self.a['treasury']['tokens'],1)
        self.step(9,duplicate=True)
        self.assertEqual(wa['tokens'],2)
        self.assertEqual([x['collected'] for x in self.w['revenue']['assessments'].values()],[1,0])

    def test_customs_of_actual_civic_payloads_once_and_separately(self):
        self.step(1,a=('set_customs','customs-50'),b=('set_customs','customs-25'))
        self.step(2)
        self.w['civic']['cargo']['c']={'seller':'a','buyer':'b','food':4,'timber':2,'status':'traveling',
                                         'food_tile':self.home['a'],'timber_tile':self.home['b']}
        def deliver(w):
            w['seats']['b']['food']+=4;w['seats']['a']['timber']+=2
            w['civic']['cargo']['c'].update(status='delivered',settled_turn=3,
                                            food_tile=self.home['b'],timber_tile=self.home['a'])
        self.step(3,mutate=deliver,duplicate=True)
        self.step(4)
        self.assertEqual((self.a['treasury']['timber'],self.b['treasury']['food']),(1,1))
        self.assertEqual((self.w['seats']['a']['timber'],self.w['seats']['b']['food']),(11,13))
        self.assertEqual(sum(kind=='customs_assessed' for _,kind,_,_ in self.events),2)
        self.assertNotIn('civic:c:b:food',self.observed('a',5)[0]['history'])
        self.assertIn('civic:c:b:food',self.observed('b',5)[0]['history'])

    def test_held_freight_and_fixture_shipment_do_not_trigger_customs(self):
        self.step(1,b=('set_customs','customs-50'))
        self.w['transport']['freight']['shipment']={'sender':'a','recipient':'b','status':'traveling',
                                                     'food_reserved':6,'tile':self.home['a']}
        self.w['shipments']=[{'id':'spot','kind':'instant_exchange','to':self.home['b'],'food':10,'cleared_turn':2}]
        def hold(w):w['transport']['freight']['shipment']['status']='held'
        self.step(2,mutate=hold)
        self.assertEqual(self.b['treasury']['food'],0)
        def arrival(w):
            w['seats']['b']['food']+=6
            w['transport']['freight']['shipment'].update(status='delivered',delivered_turn=3,
                                                          food_reserved=0,tile=self.home['b'])
        self.step(3,mutate=arrival)
        self.assertEqual(self.b['treasury']['food'],3)
        self.assertEqual(self.w['seats']['b']['food'],13)
        self.step(4)
        self.assertEqual(len(self.w['revenue']['assessments']),1)

    def test_failed_barter_and_fake_completed_record_are_not_taxable(self):
        self.step(1,b=('set_customs','customs-50'))
        self.w['civic']['cargo']['failure']={'seller':'a','buyer':'b','food':4,'timber':2,
                                              'status':'traveling','food_tile':self.home['a'],'timber_tile':self.home['b']}
        def change(w):
            w['civic']['cargo']['failure'].update(status='failed',settled_turn=2)
            w['transport']['freight']['fabricated']={'sender':'a','recipient':'b','food_reserved':0,
                                                     'status':'delivered','delivered_turn':2,'tile':self.home['b']}
        self.step(2,mutate=change)
        self.assertEqual(self.w['revenue']['assessments'],{})
        self.assertEqual(self.b['treasury']['food'],0)

    def test_lost_authority_cannot_enact_or_collect(self):
        self.step(1,a=('set_public_dues','dues-2'))
        self.step(2)
        self.w['ownership'][self.home['a']]='b'
        self.assertEqual(self.observed('a',3)[1]['set_public_dues'],[])
        self.step(3,a=('set_public_dues','dues-1'))
        self.assertEqual(self.a['treasury']['tokens'],0)
        self.assertEqual(len(self.failures),1)
