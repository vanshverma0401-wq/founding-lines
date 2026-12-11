from copy import deepcopy
from unittest import TestCase

import finance
import market


class CreditPoolTests(TestCase):
    def setUp(self):
        self.w=finance.initialize(market.initialize({'seats':{s:{'timber':6} for s in 'abcd'}}))
        self.f=self.w['finance']
        self.a=self.w['market']['workshops']['a']
        self.b=self.w['market']['workshops']['b']
        self.events=[]
        self.errors=[]

    def view(self, seat, turn, frozen=False):
        return finance.observation(self.w,seat,{'turn':turn},frozen)

    def step(self, turn, frozen=False, **orders):
        before=deepcopy(self.w)
        obs={s:{'targets':self.view(s,turn,frozen)[1]} for s in self.w['seats']}
        actions={s:{'order':x[0],'target':x[1]} for s,x in orders.items()}
        def event(kind, seat, summary, **fields): self.events.append((kind,seat,fields))
        finance.advance(before,self.w,actions,obs,turn-1,event,
                        lambda s,msg:self.errors.append((s,msg)),frozen=frozen)
        m=self.w['market']
        self.assertEqual(sum(x['tokens'] for x in m['workshops'].values())+self.f['pool_tokens']
                         +sum(x['escrow_tokens'] for x in m['book'].values())+m['public_levy'],48)
        self.assertEqual(self.f['pool_tokens'],self.f['funded_tokens']+self.f['fees_received']
                         -self.f['defaulted_principal']
                         -sum(x['principal'] for x in self.f['loans'].values() if x['status']=='active'))
        self.assertTrue(all(x['tokens']>=0 for x in m['workshops'].values()))

    def test_funding_debt_fee_date_and_full_settlement_once(self):
        self.step(1,a=('credit_borrow','line-4'))
        self.step(2,a=('credit_fund','common-credit-pool'),c=('credit_fund','common-credit-pool'))
        self.step(3,b=('credit_borrow','line-6'))
        debt=self.f['loans']['loan-003-b']
        self.assertEqual((debt['principal'],debt['owed'],debt['due_turn']),(6,8,7))
        self.assertEqual((self.f['pool_tokens'],self.b['tokens']),(2,18))
        self.assertEqual(self.view('a',4)[0]['own_loans'],{})
        self.assertEqual(self.view('b',4)[0]['own_loans']['loan-003-b']['status'],'active')
        self.step(4,b=('credit_borrow','line-4'))
        self.step(5,a=('credit_repay','loan-003-b'))
        self.step(6)
        self.step(7,b=('credit_repay','loan-003-b'))
        self.step(8,b=('credit_repay','loan-003-b'))
        self.assertEqual(debt['status'],'repaid')
        self.assertEqual(self.b['tokens'],10)
        self.assertEqual((self.f['fees_received'],self.f['pool_tokens']),(2,10))
        self.assertEqual(sum(k=='credit_repaid' for k,_,_ in self.events),1)
        self.assertEqual(len(self.errors),4)

    def test_default_bears_pool_loss_without_forced_collection(self):
        self.step(1,a=('credit_fund','common-credit-pool'),c=('credit_fund','common-credit-pool'))
        self.step(2,b=('credit_borrow','line-4'))
        # Mimic a resolved trade payment: transfer tokens, do not remove supply.
        self.b['tokens']-=13
        self.a['tokens']+=13
        self.step(3)
        self.step(4,b=('credit_repay','loan-002-b'))
        self.step(5)
        self.assertEqual(self.f['defaulted_principal'],4)
        self.assertEqual(self.f['loans']['loan-002-b']['status'],'defaulted')
        self.assertEqual(self.b['tokens'],3)
        self.assertEqual(self.f['pool_tokens'],4)
        self.assertEqual(self.view('b',8)[1]['credit_borrow'],[])
        self.assertEqual(self.view('b',9)[1]['credit_borrow'],['line-4'])
        self.step(6,b=('credit_repay','loan-002-b'))
        self.assertEqual(sum(k=='credit_defaulted' for k,_,_ in self.events),1)

    def test_simultaneous_escrow_pressure_prefers_no_seat(self):
        self.step(1,a=('credit_fund','common-credit-pool'))
        self.step(2,b=('credit_borrow','line-4'),c=('credit_borrow','line-4'),
                     d=('credit_fund','common-credit-pool'))
        self.assertEqual(self.f['loans'],{})
        self.assertEqual(self.f['pool_tokens'],8)
        self.assertEqual(self.b['tokens'],12)
        self.assertEqual({s for s,_ in self.errors},{'b','c'})

    def test_seeded_freeze_prevents_new_credit_not_valid_repayment(self):
        self.step(1,a=('credit_fund','common-credit-pool'),c=('credit_fund','common-credit-pool'))
        self.step(2,b=('credit_borrow','line-4'))
        self.assertTrue(self.view('c',3,True)[0]['credit_frozen'])
        self.step(3,frozen=True,b=('credit_repay','loan-002-b'),c=('credit_borrow','line-4'))
        self.assertEqual(self.f['loans']['loan-002-b']['status'],'repaid')
        self.assertEqual(len(self.f['loans']),1)
        self.assertEqual([x for x in self.events if x[0]=='credit_freeze'][0][1],None)
        self.assertEqual(self.f['fees_received'],1)

    def test_requires_market_token_ledger(self):
        with self.assertRaises(ValueError):
            finance.initialize({'seats':{'a':{}}})
