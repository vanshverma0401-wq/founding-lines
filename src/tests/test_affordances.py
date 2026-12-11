"""Directed transaction, privacy and conditional crop affordance evidence."""
import copy
import json
import unittest

import engine
from civic_fixture import civic_fixture
from fixture import order
from transport_fixture import fixture as freight_fixture
from orders import interpret, OrderTargetError


def run_variant(legacy):
    c=engine.prepare({**legacy['scenario'],'affordance_profile':1})
    w=engine.start(c);records=[]
    for j,p in enumerate(legacy['turns']):
        t=engine.record(c,w,p['decisions'],j)
        records.append(t);w=t['after']
    r=engine.make_replay(c,{s:'Authored affordances' for s in engine.SEATS},records,'scripted')
    engine.verify(r)
    return r


class AffordanceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.land=run_variant(civic_fixture())
        cls.freight=run_variant(freight_fixture())

    def event(self,r,kind):
        return [(t['turn'],e) for t in r['turns'] for e in t['events'] if e['kind']==kind]

    def step(self,c,w,selected):
        decisions={s:selected.get(s,order('none','',farm=0)) for s in engine.SEATS}
        return engine.resolve(c,w,decisions,w['turn'])

    def test_land_listed_not_funded_and_private_records(self):
        (turn,e),_=self.event(self.land,'cargo_dispatched')
        fid=e['cargo']; actors=e['private_to']
        row=self.land['turns'][turn-1]
        recipient=e['seat']; origin=next(s for s in actors if s!=recipient)
        inbound=row['observations'][recipient]['affordances']['barter_offers'][fid]
        self.assertEqual(inbound['peer_stock'],'unknown')
        self.assertTrue(inbound['listed_accept'])
        self.assertFalse(row['observations'][origin]['affordances']['barter_offers'][fid]['listed_accept'])
        for s in set(engine.SEATS)-set(actors):
            self.assertNotIn(fid,row['observations'][s]['affordances']['barter_offers'])
            self.assertNotIn(fid,self.land['turns'][turn]['observations'][s]['affordances']['pending_deliveries'])
        self.assertTrue(self.land['turns'][turn]['observations'][recipient]['affordances']['pending_deliveries'][fid]
                        ['inventory_reserved_not_delivered'])

    def test_cancel_refunds_once_and_dispatch_restarts_into_delivery(self):
        c=engine.prepare(self.land['scenario'])
        failed=self.event(self.land,'cargo_failed')
        paid=self.event(self.land,'cargo_delivered')
        self.assertEqual(len(failed),1)
        self.assertEqual(len(paid),1)
        self.assertNotEqual(failed[0][1]['cargo'],paid[0][1]['cargo'])
        dispatched={e['cargo']:e for _,e in self.event(self.land,'cargo_dispatched')}
        self.assertEqual(failed[0][1]['food_returned'],dispatched[failed[0][1]['cargo']]['food_reserved'])
        self.assertEqual(failed[0][1]['timber_returned'],dispatched[failed[0][1]['cargo']]['timber_reserved'])
        first,second=self.event(self.land,'cargo_dispatched')
        prefix=json.loads(json.dumps(self.land['turns'][:second[0]+1],sort_keys=True))
        recovered=engine.resume(c,prefix)
        for t in self.land['turns'][len(prefix):]:
            row=engine.record(c,recovered,t['decisions'],t['turn']-1)
            self.assertEqual(row,t)
            recovered=row['after']

    def test_freight_is_one_way_public_route_and_single_event(self):
        (turn,v),=self.event(self.freight,'freight_dispatched')
        fid=v['freight'];recipient=v['initiator']
        o=self.freight['turns'][turn-1]['observations'][recipient]['affordances']['freight_offers'][fid]
        self.assertTrue(o['listed_accept'])
        self.assertEqual(o['recipient_charge'],0)
        self.assertEqual(o['sender_stock'],'unknown')
        self.assertEqual(o['route_evidence'],'published_water_connection')
        self.assertGreater(o['public_quote']['rounds'],0)
        self.assertEqual(len(self.event(self.freight,'freight_delivered')),1)
        self.assertFalse(self.event(self.freight,'cargo_dispatched'))

    def test_stock_route_expiry_and_competing_reservations(self):
        raw=engine.scenario_state(engine.load_config())
        raw['affordance_profile']=1
        selected={s:order('none','',farm=0) for s in engine.SEATS}
        selected['b']=order('accept','x',farm=0)
        def setup(cfg,food=20,expires=1):
            c=engine.prepare(cfg)
            w=engine.start(c);w['seats']['a']['food']=food
            w['offers']=[{'id':'x','kind':'offer_food','from':'a','to':'b','posted':0,'expires':expires}]
            return c,w
        for cfg,food,expires,expected in [(raw,0,1,'private_stock_shortfall'),(raw,20,0,'offer_expired'),
              ({**raw,'extended':True,'civic':True},20,1,'no_shared_route')]:
            with self.subTest(expected=expected):
                c,w=setup(cfg,food,expires)
                _,ev=self.step(c,w,selected)
                fail=next(x for x in ev if x['kind']=='order_deferred' and x['seat']=='b')
                self.assertEqual((fail['reason_code'],fail['private_to']),(expected,['b']))
                self.assertEqual(fail['observed_listed'],expires>=1)
                self.assertNotIn('sender_stock',fail)
        c,w=setup(raw,4);w['offers'].append({'id':'y','kind':'offer_food','from':'a','to':'c','posted':0,'expires':1})
        _,ev=self.step(c,w,{**selected,'c':order('accept','y',farm=0)})
        self.assertEqual([v['reason_code'] for v in ev if v.get('order')=='accept'],2*['competing_reservations'])
        self.assertFalse([v for v in ev if v['kind']=='trade_cleared'])

    def test_explicit_declines_are_private_and_do_not_create_escrow(self):
        for replay,dispatch,decline,ledger in ((self.land,'cargo_dispatched','decline_barter','civic'),
            (self.freight,'freight_dispatched','decline_freight','transport')):
            with self.subTest(decline=decline):
                turn,event=self.event(replay,dispatch)[0]
                fid=event.get('cargo') or event['freight']
                actor=event.get('initiator') or event['seat']
                row=replay['turns'][turn-1]
                c=engine.prepare(replay['scenario'])
                a={s:d['action'] for s,d in row['decisions'].items()}
                a[actor]=dict(a[actor],order=decline,target=fid)
                self.assertEqual(interpret(a[actor],row['observations'][actor]),a[actor])
                after,ev=engine.resolve(c,row['before'],a,turn-1)
                end=next(e for e in ev if e['kind'] in ('barter_declined','freight_declined'))
                self.assertIn(actor,end['private_to'])
                self.assertEqual(len(end['private_to']),2)
                self.assertEqual(end['deltas'],{})
                self.assertNotIn(fid,after[ledger]['cargo' if ledger=='civic' else 'freight'])
                self.assertFalse([e for e in ev if e['kind']==dispatch])

    def test_opponent_opening_balance_cannot_change_your_facts(self):
        raw={**engine.scenario_state(engine.load_config()),'affordance_profile':1}
        c=engine.prepare(raw);w=engine.start(c)
        w['offers']=[{'id':'x','kind':'offer_food','from':'a','to':'b','posted':0,'expires':1}]
        x=engine.observe(c,w,'b',0)
        v=copy.deepcopy(w);v['seats']['a']['food']=1;v['seats']['a']['timber']=999
        self.assertEqual(x,engine.observe(c,v,'b',0))

    def test_paired_drought_crops_follow_declared_range(self):
        raw={**engine.scenario_state(engine.load_config()),'affordance_profile':1,'extended':True,'drought_turns':[4]}
        c=engine.prepare(raw);w=engine.start(c)
        obs=engine.observe(c,w,'a',0)
        tile='t-06-05'
        self.assertIn(tile,obs['targets']['plant'])
        def action(kind,target,effort):
            return dict(order(kind if kind in ('none','granary','irrigation') else 'none','',8,effort),order=kind,target=target)
        w,_=self.step(c,w,{'a':action('plant',tile,2)})
        fid='field-'+tile
        self.assertNotIn(fid,engine.observe(c,w,'b',1)['affordances']['own_fields'])
        for j in (1,2):
            own=engine.observe(c,w,'a',j)['affordances']['own_fields'][fid]
            self.assertEqual((own['manual_order_now'],own['earliest_manual_harvest_round']),('tend',4))
            w,_=self.step(c,w,{'a':action('tend',fid,2)})
        holdings=[False,True]
        credit=[]
        for wet in holdings:
            v=copy.deepcopy(w)
            if wet:v['seats']['a']['projects'].append('irrigation')
            else:v['water_sources']={}
            o=engine.observe(c,v,'a',3);choice=o['affordances']['own_fields'][fid]
            self.assertEqual((choice['manual_order_now'],choice['harvest_deadline_round']),('harvest',None))
            act=action('harvest',fid,1)
            self.assertEqual(interpret(act,o),act)
            after,ev=self.step(c,v,{'a':act})
            e=next(t for t in ev if t['kind']=='field_harvested')
            self.assertEqual(e['deltas']['food'],after['fields'][fid]['reserve'])
            self.assertLessEqual(choice['conditional_yield']['drought'][0],e['food'])
            self.assertLessEqual(e['food'],choice['conditional_yield']['drought'][1])
            credit.append(e['food'])
        self.assertEqual(credit,[3,9])
        with self.assertRaises(OrderTargetError):
            interpret(action('harvest','field-wrong',1),o)
        _,ev=self.step(c,w,{'a':action('harvest','field-wrong',1)})
        self.assertEqual(next(e for e in ev if e['kind']=='field_deferred')['reason_code'],'target_unavailable')


if __name__=='__main__':unittest.main()
