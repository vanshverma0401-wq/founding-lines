"""Funded proposals are voluntary, private and never paid twice (board-game stock)."""
import json
import unittest

import barter_collateral
import engine
import replay_archive
from orders import interpret, model_grammar, OrderTargetError


from barter_collateral_fixture import scenario,row,choose,event,run


class SellerCollateral(unittest.TestCase):
    def test_food_is_held_then_instant_exchange_with_no_second_debit(self):
        c=scenario();i=engine.start(c)
        a='offer-001-a'
        initial=engine.observe(c,i,'a',0)
        self.assertIn('b',initial['targets']['pledge_food'])
        self.assertIn('b',initial['targets']['offer_food'])
        started=row(c,i,{'a':('pledge_food','b')})
        v=started['after']
        self.assertEqual(v['seats']['a']['food'],0)
        self.assertEqual(len(event(started,'barter_collateral_reserved',a)),1)
        self.assertEqual(v['offers'][0]['collateral'],{'good':'food','amount':4})
        ob={s:engine.observe(c,v,s,1) for s in engine.SEATS}
        self.assertEqual(ob['b']['barter_collateral']['open_reserves'][a]['reserved'],{'good':'food','amount':4})
        card=ob['b']['affordances']['barter_offers'][a]
        self.assertEqual(card['peer_stock'],'unknown')
        self.assertEqual(card['sender_contribution_status'],'reserved_at_posting')
        self.assertIn(a,ob['a']['targets']['withdraw_pledge'])
        self.assertIn(a,ob['b']['targets']['accept'])
        self.assertEqual(interpret(choose(v,'b','accept',a)['action'],ob['b'])['target'],a)
        self.assertIn('pledge_food',model_grammar(initial,engine.allowed_orders(initial)))
        for s in ('c','d'):
            self.assertNotIn(a,ob[s]['barter_collateral']['open_reserves'])
            self.assertNotIn(a,engine.prompt(ob[s]))
            with self.assertRaises(OrderTargetError):
                interpret(choose(v,s,'accept',a)['action'],ob[s])
        t=row(c,v,{'b':('accept',a)})
        (clear,)=event(t,'trade_cleared',a)
        self.assertEqual(clear['debit_now'],{'food':0,'timber':2})
        self.assertEqual(t['after']['seats']['a']['food'],0)
        self.assertFalse(t['after']['offers'])
        self.assertFalse(event(t,'barter_collateral_released'))
        self.assertFalse(event(row(c,t['after'],{'b':('accept',a)}),'trade_cleared'))

    def test_unfunded_offer_coexists_and_cannot_spend_funded_reserve(self):
        c=scenario();w=engine.start(c)
        first=row(c,w,{'a':('pledge_food','b')})
        second=row(c,first['after'],{'a':('offer_food','c')})
        self.assertEqual([x.get('collateral') for x in second['after']['offers']],
                         [{'good':'food','amount':4},None])
        end=row(c,second['after'],{'b':('accept','offer-001-a'),'c':('accept','offer-002-a')})
        self.assertEqual([e['offer'] for e in event(end,'trade_cleared')],['offer-001-a'])
        (failed,)=event(end,'order_deferred')
        self.assertEqual((failed['seat'],failed['reason_code'],failed['private_to']),
                         ('c','private_stock_shortfall',['c']))
        self.assertEqual([x['id'] for x in end['after']['offers']],['offer-002-a'])

    def test_unrelated_free_stock_conflict_does_not_hold_funded_leg(self):
        c=scenario()
        w=engine.start(c)
        # Three counterparties at once: two ordinary offers overbook free food.
        # A separate fully booked pledge must still be independently executable.
        w['seats']['a']['food']=4
        w['offers']=[
            {'id':'booked','from':'a','to':'b','kind':'offer_food','posted':0,'expires':2,
             'collateral':{'good':'food','amount':4}},
            *[{'id':'open-'+s,'from':'a','to':s,'kind':'offer_food','posted':0,'expires':2}
              for s in ('c','d')]]
        final=row(c,w,{s:('accept',q) for s,q in [('b','booked'),('c','open-c'),('d','open-d')]})
        self.assertEqual([e['offer'] for e in event(final,'trade_cleared')],['booked'])
        self.assertEqual({(e['seat'],e['reason_code']) for e in event(final,'order_deferred')},
                         {('c','competing_reservations'),('d','competing_reservations')})
        self.assertEqual({q['id'] for q in final['after']['offers']},{'open-c','open-d'})

    def test_recipient_shortfall_keeps_reserve_until_new_inclusive_deadline_accept(self):
        raw=engine.scenario_state(scenario());raw['founding']['timber']=0
        c=engine.prepare(raw);p=row(c,engine.start(c),{'a':('pledge_food','b'),'b':('none','',12)})
        blocked=row(c,p['after'],{'b':('accept','offer-001-a',12)})
        self.assertEqual(blocked['after']['offers'][0]['collateral'],{'good':'food','amount':4})
        self.assertEqual(event(blocked,'order_deferred')[0]['reason_code'],'private_stock_shortfall')
        self.assertFalse(event(blocked,'trade_cleared') or event(blocked,'barter_collateral_released'))
        final=row(c,blocked['after'],{'b':('accept','offer-001-a',10)})
        self.assertEqual(final['turn'],3)
        self.assertEqual(len(event(final,'trade_cleared')),1)
        self.assertFalse(final['after']['offers'])

    def test_voluntary_decline_withdrawal_and_expiry_refund_once(self):
        for case,follow,reason in [
            ('declined',{'b':('decline_barter','offer-001-a')},'declined'),
            ('withdrawn',{'a':('withdraw_pledge','offer-001-a')},'withdrawn'),
            ('expired',{},'expired')]:
            with self.subTest(case=case):
                c=scenario();w=engine.start(c);t=row(c,w,{'a':('pledge_food','b')})
                t2=row(c,t['after'],follow)
                t3=row(c,t2['after'])
                tally=event(t2,'barter_collateral_released')+event(t3,'barter_collateral_released')
                (release,)=tally
                self.assertEqual((release['reason'],release['units'],release['private_to']),(reason,4,['a','b']))
                self.assertFalse(event(row(c,t3['after']),'barter_collateral_released'))
                self.assertFalse(event(t2,'trade_cleared')+event(t3,'trade_cleared'))

    def test_simultaneous_success_precedes_withdrawal_no_refund(self):
        c=scenario();t=row(c,engine.start(c),{'a':('pledge_food','b')})
        w=t['after'];end=row(c,w,{'a':('withdraw_pledge','offer-001-a'),'b':('accept','offer-001-a')})
        self.assertEqual(len(event(end,'trade_cleared')),1)
        self.assertEqual(len(event(end,'barter_withdrawal_superseded')),1)
        self.assertFalse(event(end,'barter_collateral_released'))

    def test_timber_post_uses_actual_stage_stock_and_never_overbooks(self):
        c=scenario()
        w=engine.start(c)
        w['seats']['a']['timber']=0
        denied=row(c,w,{'a':('pledge_timber','b',12)})
        self.assertFalse(denied['after']['offers'])
        self.assertEqual(event(denied,'order_deferred')[0]['reason_code'],'insufficient_collateral')
        paid=row(c,w,{'a':('pledge_timber','b',10)})
        self.assertEqual(paid['after']['seats']['a']['timber'],0)
        self.assertEqual(paid['after']['offers'][0]['collateral'],{'good':'timber','amount':2})
        end=row(c,paid['after'],{'a':('none','',12),'b':('accept','offer-001-a',3)})
        (done,)=event(end,'trade_cleared')
        self.assertEqual(done['debit_now'],{'food':4,'timber':0})
        self.assertEqual(end['after']['seats']['a']['timber'],0)

    def test_routed_resume_delivery_and_cancellation_totals(self):
        for closure in (False,True):
            with self.subTest(closure=closure):
                c=scenario(True,closure);w=engine.start(c);rounds=[]
                for i in range(c['turns']):
                    planned={0:{'a':('pledge_food','c@4:2')},
                             1:{'c':('accept','offer-001-a')}}
                    t=row(c,w,planned.get(i));rounds.append(t);w=t['after']
                self.assertEqual(len(event(rounds[0],'barter_collateral_reserved')),1)
                (reserved,)=event(rounds[1],'cargo_dispatched')
                self.assertEqual(reserved['debit_now'],{'food':0,'timber':2})
                self.assertEqual(reserved['food_reserved'],4)
                self.assertNotIn('offer-001-a',
                    rounds[2]['observations']['b']['civic']['cargo'])
                fin=[e for r in rounds for e in event(r,'cargo_failed' if closure else 'cargo_delivered')]
                (closing,)=fin
                self.assertEqual(closing['food_returned' if closure else 'food_delivered'],4)
                self.assertEqual(closing['timber_returned' if closure else 'timber_delivered'],2)
                self.assertFalse([e for r in rounds for e in event(r,'barter_collateral_released')])
                for k in (1,2,3):
                    state=engine.resume(c,json.loads(json.dumps(rounds[:k],sort_keys=True)))
                    for t in rounds[k:]:
                        rebuilt=engine.record(c,state,t['decisions'],t['turn']-1)
                        self.assertEqual(rebuilt,t)
                        state=rebuilt['after']
                r=engine.make_replay(c,{s:'Authored fixture' for s in engine.SEATS},rounds,'scripted')
                self.assertTrue(engine.verify(r))
                h,redacted=replay_archive.public_projection(r)
                blob=json.dumps((h,redacted),sort_keys=True)
                for private in ('offer-001-a','barter_collateral','prebooked','debit_now'):
                    self.assertNotIn(private,blob)

    def test_matched_runs_keep_actual_choice_and_global_stock_solvent(self):
        for label,want in [('accept','cargo_delivered'),('decline','barter_collateral_released'),
                           ('wait','barter_collateral_released'),('disrupted','cargo_failed'),
                           ('unfunded','order_deferred')]:
            with self.subTest(case=label):
                r,result=run(label)
                self.assertTrue(engine.verify(r))
                self.assertIn(want,[x['kind'] for x in result['events']])
                self.assertEqual(result['stock_turns_reconciled'],22)

    def test_opt_out_validation(self):
        self.assertEqual(barter_collateral.debits({'barter_food':4,'barter_timber':2},{'kind':'offer_food'}),(4,2))
        for v in (True,{},2):
            with self.subTest(v=v),self.assertRaisesRegex(ValueError,'version 1'):
                barter_collateral.prepare(v)
        raw=engine.scenario_state(scenario());raw.pop('affordance_profile')
        with self.assertRaisesRegex(ValueError,'affordance profile'):
            engine.prepare(raw)


if __name__=='__main__':unittest.main()
