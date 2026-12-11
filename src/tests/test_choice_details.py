import json
import unittest

import engine
from barter_collateral_fixture import choose, event, scenario
from orders import interpret, model_grammar, OrderTargetError


def config(version=3):
    raw=engine.scenario_state(scenario())
    raw.update(affordance_profile=version)
    return engine.prepare(raw)


def resolve(c,w,/,**picks):
    i=w['turn']
    ds={}
    for s in engine.SEATS:
        obs=engine.observe(c,w,s,i)
        d=choose(w,s,*picks.get(s,()))
        d['action']=engine.validate(interpret(d['action'],obs),obs)
        ds[s]=d
    return engine.record(c,w,ds,i)


class ChoiceDetails(unittest.TestCase):
    def test_manual_tend_and_harvest_need_effort_and_preserve_choices(self):
        c=config(); w=engine.start(c)
        target=engine.observe(c,w,'a',0)['targets']['plant'][0]
        t=resolve(c,w,a=('plant',target,0,2)); w=t['after']
        fid='field-'+target
        for left in (2,1):
            o=engine.observe(c,w,'a',w['turn'])
            row=o['affordances']['own_fields'][fid]
            self.assertEqual((row['manual_order_now'],row['remaining_tend_rounds']),('tend',left))
            self.assertEqual(row['labour_window']['minimum_effort'],2)
            self.assertIn(fid,o['targets']['tend'])
            t=resolve(c,w,a=('tend',fid,0,2)); w=t['after']
        o=engine.observe(c,w,'a',w['turn'])
        self.assertEqual(o['affordances']['own_fields'][fid]['food_credit_phase'],'before_trade_and_meals')
        no_effort=resolve(c,w,a=('harvest',fid,1,0))
        self.assertEqual(event(no_effort,'field_deferred')[0]['reason_code'],'insufficient_effort')
        self.assertFalse(event(no_effort,'field_harvested'))
        ok=resolve(c,w,a=('harvest',fid,0,1))
        self.assertGreater(event(ok,'field_harvested')[0]['food'],0)
        self.assertIn(fid,engine.prompt(o))
        self.assertEqual(engine.prompt(o),engine.prompt(json.loads(json.dumps(o,sort_keys=True))))
        empty=resolve(c,w)
        self.assertFalse(event(empty,'field_harvested'))

    def test_workforce_short_is_not_deleted_from_legacy_menu(self):
        c=config();w=engine.start(c); target=engine.observe(c,w,'a',0)['targets']['plant'][0]
        w=resolve(c,w,a=('plant',target,0,2))['after'];w['seats']['a']['workers']=1
        a=engine.observe(c,w,'a',1); b=engine.observe(config(1),w,'a',1)
        self.assertEqual(a['targets'],b['targets'])
        f=a['affordances']['own_fields']['field-'+target]
        self.assertFalse(f['labour_window']['workable_if_allocated'])
        self.assertIsNone(f['earliest_manual_harvest_round'])
        self.assertEqual(model_grammar(a,engine.allowed_orders(a)),model_grammar(b,engine.allowed_orders(b)))
        with self.assertRaisesRegex(ValueError,'Allocate exactly'):
            d=choose(w,'a')['action'];d.update(order='tend',target='field-'+target,farm=0,wood=0,effort=2)
            engine.validate(interpret(d,a),a)

    def test_due_vs_reserved_and_private_exact_acceptance(self):
        c=config();w=engine.start(c)
        t=resolve(c,w,a=('pledge_food','b')); w=t['after']; oid='offer-001-a'
        a,b,other=[engine.observe(c,w,s,1) for s in 'abc']
        x=a['affordances']['barter_offers'][oid];y=b['affordances']['barter_offers'][oid]
        self.assertEqual((x['own_already_reserved'],x['own_due_at_acceptance'],x['own_opening_stock_covers']),(4,0,True))
        self.assertEqual((y['peer_amount_status'],y['peer_stock'],y['rounds_left_including_now']),('already_reserved','unknown',2))
        self.assertEqual(y['you_receive'],{'good':'food','units':4})
        p=engine.prompt(b)
        self.assertEqual(p.count('"barter_offers"'),1)
        self.assertLess(p.index('"barter_offers"'),p.index('"targets"'))
        self.assertNotIn(oid,engine.prompt(other))
        with self.assertRaises(OrderTargetError):
            resolve(c,w,c=('accept',oid))
        accepted=resolve(c,w,b=('accept',oid))
        self.assertEqual(event(accepted,'trade_cleared')[0]['debit_now'],{'food':0,'timber':2})
        declined=resolve(c,w,b=('decline_barter',oid))
        self.assertFalse(event(declined,'trade_cleared'))
        self.assertTrue(event(declined,'barter_collateral_released'))
        replay=engine.make_replay(c,{s:'authored' for s in engine.SEATS},[t,accepted],'scripted')
        engine.verify(json.loads(json.dumps(replay,sort_keys=True)))


if __name__=='__main__':
    unittest.main()
