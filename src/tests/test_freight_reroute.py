"""A real detour, prior-route retention and once-only stock after a restart."""
from copy import deepcopy
import json
import unittest

import engine
import transport
from orders import interpret, OrderTargetError, model_grammar
from transport_fixture import PLAN,fixture

FID='freight-008-a'
CLOSED='sea:t-11-04@t-12-04'
WAYPOINT='t-11-04'
REROUTE=12
CANAL=['t-11-04','t-12-04','t-11-05','t-12-05']


def scenario(public_detour=True,closure_end=23):
    d=engine.scenario_state(engine.load_config(engine.ROOT/'scenario-completion.json'))
    d.update(title='Authored Freight Detour',turns=30,drought_turns=[],extended=True,affordance_profile=1)
    d['transport']={'sea_tiles':CANAL,'river_reaches':[],
          'public_water_tiles':CANAL if public_detour else CANAL[:2],
          'public_port_sites':['t-10-04','t-13-04'],
          'disruptions':[{'turn':i,'edge':CLOSED} for i in range(11,closure_end+1)],'rerouting':True}
    return engine.prepare(d)


def step(c,w,i,reroute=True,seat='a',effort=1):
    ds={}
    for s in engine.SEATS:
        kind,target,n=PLAN.get(i+1,{}).get(s,('none','',0))
        if i+1==REROUTE and reroute and s==seat:kind,target,n='reroute_freight',FID,effort
        workers=w['seats'][s]['workers']
        a=dict(order=kind,target=target,effort=n,farm=workers-3-n,wood=3,priority='Authored freight detour',
               statement='Fixed engineering fixture, not model behavior.')
        ds[s]={'source':'scripted','attempts':[],'action':a}
    return engine.record(c,w,ds,i)


def run(c,reroute=True,seat='a',effort=1):
    w=engine.start(c);rows=[]
    for i in range(c['turns']):
        row=step(c,w,i,reroute,seat,effort);rows.append(row);w=row['after']
    r=engine.make_replay(c,{s:'Authored freight' for s in engine.SEATS},rows,'scripted')
    engine.verify(r)
    return r


class Detour(unittest.TestCase):
    def events(self,r,kind):
        return [(t['turn'],e) for t in r['turns'] for e in t['events'] if e['kind']==kind]

    def test_exact_waypoint_eta_authority_and_stock(self):
        c=scenario()
        r=run(c)
        row=r['turns'][REROUTE-1];before=row['before']['transport']['freight'][FID];after=row['after']['transport']['freight'][FID]
        self.assertEqual((before['status'],before['tile'],before['step_elapsed']),('held',WAYPOINT,0))
        self.assertEqual((after['tile'],after['food_reserved'],after['step_index']),(WAYPOINT,4,0))
        self.assertEqual(after['recipient'],before['recipient'])
        self.assertNotIn(CLOSED,[x['id'] for x in after['route']['steps']])
        self.assertIn('t-11-05',after['route']['tiles'])
        self.assertEqual(set(x['mode'] for x in after['route']['steps']),{'sea','transfer'})
        self.assertEqual(after['eta_turn'],REROUTE+sum(x['turns'] for x in after['route']['steps']))
        self.assertEqual(row['observations']['a']['targets']['reroute_freight'],[FID])
        self.assertEqual(row['observations']['b']['targets']['reroute_freight'],[])
        self.assertEqual(interpret(row['decisions']['a']['action'],row['observations']['a'])['target'],FID)
        self.assertIn('1 effort',engine.prompt(row['observations']['a']))
        o=row['observations']['a']
        rule=next(x for x in model_grammar(o,engine.allowed_orders(o)).splitlines() if 'reroute_freight' in x)
        self.assertTrue(rule.endswith('work-1'))
        (_,e),=self.events(r,'freight_rerouted');self.assertEqual(e['private_to'],['a','b'])
        self.assertEqual(e['deltas'],{})
        self.assertNotIn(FID,row['observations']['d']['transport']['freight'])
        self.assertEqual(len(self.events(r,'freight_dispatched')),1)
        (arrival,e),=self.events(r,'freight_delivered')
        self.assertEqual((arrival,e['food']),(after['eta_turn'],4))
        self.assertEqual(r['turns'][-1]['after']['transport']['freight'][FID]['food_reserved'],0)
        prefix=json.loads(json.dumps(r['turns'][:REROUTE],sort_keys=True))
        pre=engine.resume(c,prefix)
        for i in range(REROUTE,c['turns']):
            t=step(c,pre,i)
            self.assertEqual(t,r['turns'][i]);pre=t['after']

    def test_waiting_or_rerouting_is_a_real_duration_tradeoff(self):
        long_wait=run(scenario(),reroute=False)
        short_wait=run(scenario(closure_end=18),reroute=False)
        rerouted=run(scenario())
        self.assertEqual([self.events(r,'freight_delivered')[0][0] for r in (long_wait,short_wait,rerouted)],
                         [27,22,25])

    def test_private_uncharted_detour_unavailable_wait_preserves_cargo(self):
        r=run(scenario(False))
        row=r['turns'][REROUTE-1]
        self.assertFalse(self.events(r,'freight_rerouted'))
        event=next(e for e in row['events'] if e['kind']=='transport_deferred' and e.get('order')=='reroute_freight')
        self.assertEqual(event['reason_code'],'no_shared_alternative')
        self.assertEqual(row['after']['transport']['freight'][FID]['food_reserved'],4)

    def test_receiver_or_short_labor_cannot_replace_route(self):
        for actor,effort,want in [('b',1,'target_unavailable'),('a',0,'insufficient_effort')]:
            with self.subTest(actor=actor):
                r=run(scenario(),seat=actor,effort=effort)
                self.assertFalse(self.events(r,'freight_rerouted'))
                e=next(x for x in r['turns'][REROUTE-1]['events'] if x['kind']=='transport_deferred'
                       and x.get('order')=='reroute_freight')
                self.assertEqual(e['reason_code'],want)

    def test_legacy_freight_has_no_rerouting_fields_and_keeps_digest(self):
        r=fixture()
        self.assertEqual(r['replay_sha256'],'5d1bb62e1f9438050adf405a9411d1068f4ed978214f31dd78deab6fb361c1de')
        self.assertNotIn('reroute_freight',r['turns'][REROUTE-1]['observations']['a']['targets'])


if __name__=='__main__':unittest.main()
