"""Assemble and audit the private arbitration lane with an actual game covenant."""
from copy import deepcopy
import json
import unittest

import arbitration as ar
import engine as e


class ArbitrationTests(unittest.TestCase):
    covenant='covenant-001-a'
    dispute='arbitration-004-b'

    def setUp(self):
        raw=e.scenario_state(e.load_config())
        raw.update(extended=True,diplomacy=True,turns=15,drought_turns=[],covenant_terms=[{'food':6,'turns':2}])
        self.c=e.prepare(raw)
        self.cfg={**self.c,'arbitration':ar.prepare(self.c,{})}
        self.w=e.start(self.c);ar.initialize(self.w)
        self.events=[]
        # Seed previously discovered contacts for focused assembly. No actual
        # covenant or breach records are fabricated: core diplomacy must make them.
        d=self.w['diplomacy']['contacts']
        for s,peers in {'a':'bc','b':'acd','c':'ab','d':'b'}.items():
            for peer in peers:d[s][peer]={'name':self.c['names'][peer],'first_seen':0}
        self.base(('a','offer_covenant','b@6:2'))
        self.base(('b','accept_covenant',self.covenant))
        self.base()
        self.assertEqual(self.w['diplomacy']['covenants'][self.covenant]['history'],[{'turn':3,'state':'breached'}])
        self.assertEqual(self.w['turn'],3)

    def base(self,act=None):
        actions={}
        for s,row in self.w['seats'].items():
            n=row['workers'];kind,target=(act[1:] if act and act[0]==s else ('none',''))
            actions[s]=dict(order=kind,target=target,effort=0,farm=n-2,wood=2,priority='Exercise civic review',
                            statement='Authored orders through the actual covenant ledger.')
        self.w,_=e.resolve(self.c,self.w,actions,self.w['turn'])

    def view(self,s):
        return ar.observation(self.cfg,self.w,s,e.observe(self.c,self.w,s,self.w['turn']))

    def ev(self,kind,seat,text,**kw):
        self.events.append(dict(kind=kind,seat=seat,text=text,**kw))

    def step(self,ops=(),change=None,forge=None):
        before=self.w;out=deepcopy(before)
        if change:change(out)
        obs={s:self.view(s) for s in e.SEATS}
        if forge:
            for s,kind,target in forge:obs[s]['targets'][kind].append(target)
        active={s:dict(order=k,target=target) for s,k,target in ops}
        self.events=[]
        ar.advance(self.cfg,before,out,active,obs,before['turn'],self.ev)
        out['turn']+=1;e.refresh_visibility(self.c,out,out['turn']);self.w=out
        return out['arbitration']['cases'].get(self.dispute)

    def open(self):
        case=self.step((('b','request_arbitration',self.covenant+'@3@c'),))
        self.assertEqual(case['status'],'awaiting_consent')
        return case

    def authorize(self):
        self.open()
        case=self.step((('a','consent_arbitration',self.dispute),('b','consent_arbitration',self.dispute)))
        self.assertEqual(case['status'],'authorized')
        return case

    def test_private_until_both_separate_original_parties_consent(self):
        case=self.open()
        self.assertEqual(case['consents'],[])
        self.assertEqual(self.events[0]['private_to'],['a','b'])
        self.assertFalse(self.view('c')['arbitration']['cases'])
        self.assertFalse(self.view('d')['arbitration']['cases'])
        case=self.step((('b','consent_arbitration',self.dispute),))
        self.assertEqual(case['consents'],['b'])
        self.assertIsNone(case['evidence'])
        self.assertFalse(self.view('c')['targets']['decide_arbitration'])
        case=self.step((('a','consent_arbitration',self.dispute),))
        self.assertEqual(case['authorized_turn'],6)
        self.assertEqual(self.events[0]['private_to'],['a','b'])
        self.assertEqual(self.events[1]['private_to'],['a','b','c'])
        viewed=self.view('c')['arbitration']['cases'][self.dispute]
        self.assertEqual(viewed['evidence']['installment'],{'turn':3,'state':'breached','food_due':6})
        self.assertEqual(viewed['max_food'],4)
        self.assertNotIn('mail',json.dumps(viewed))
        self.assertNotIn('history',json.dumps(viewed))
        self.assertNotIn('stock',json.dumps(viewed))
        self.assertNotIn(self.covenant,self.view('c')['diplomacy']['covenants'])
        self.assertFalse(self.view('d')['arbitration']['cases'])

    def test_named_reviewer_transfers_capped_award_once(self):
        self.authorize()
        a,b=(self.w['seats'][s]['food'] for s in ('a','b'))
        trial=self.dispute+'@4'
        self.assertIn(trial,self.view('c')['targets']['decide_arbitration'])
        self.assertNotIn(self.dispute+'@5',self.view('c')['targets']['decide_arbitration'])
        result=self.step((('c','decide_arbitration',trial),))
        self.assertEqual(result['outcome']['food_paid'],4)
        self.assertEqual((self.w['seats']['a']['food'],self.w['seats']['b']['food']),(a-4,b+4))
        self.assertEqual(self.events[0]['private_to'],['a','b','c'])
        self.assertEqual(self.events[0]['transfers'],{'a':{'food':-4},'b':{'food':4}})
        self.step((('c','decide_arbitration',trial),))
        self.assertEqual(self.events[0]['kind'],'arbitration_deferred')
        self.assertEqual((self.w['seats']['a']['food'],self.w['seats']['b']['food']),(a-4,b+4))

    def test_cap_and_unauthorized_proxy_defended_even_with_forged_menu(self):
        self.open()
        trial=self.dispute
        saved=self.step((('d','consent_arbitration',trial),),forge=(('d','consent_arbitration',trial),))
        self.assertEqual(saved['consents'],[])
        self.assertEqual(self.events[0]['private_to'],['d'])
        self.step((('a','consent_arbitration',trial),('b','consent_arbitration',trial)))
        over=trial+'@5';proxy=trial+'@2'
        case=self.step((('c','decide_arbitration',over),('d','decide_arbitration',proxy)),
                       forge=(('c','decide_arbitration',over),('d','decide_arbitration',proxy)))
        self.assertEqual(case['status'],'authorized')
        self.assertEqual([x['kind'] for x in self.events],['arbitration_deferred','arbitration_deferred'])
        self.assertNotIn(trial,self.view('d')['arbitration']['cases'])

    def test_unfunded_decision_leaves_stock_and_does_not_disclose_balance(self):
        self.authorize();b=self.w['seats']['b']['food']
        result=self.step((('c','decide_arbitration',self.dispute+'@4'),),
                         change=lambda out:out['seats']['a'].update(food=3))
        self.assertEqual((result['status'],result['outcome']['food_awarded'],result['outcome']['food_paid']),('unfunded',4,0))
        self.assertEqual(self.w['seats']['a']['food'],3)
        self.assertEqual(self.w['seats']['b']['food'],b)
        self.assertNotIn('transfers',self.events[0])
        self.assertNotIn('stock',self.events[0])
        self.assertFalse(self.view('c')['targets']['decide_arbitration'])

    def test_duplicate_case_and_nonparty_referral_blocked(self):
        self.open()
        again=self.covenant+'@3@d'
        self.assertNotIn(again,self.view('b')['targets']['request_arbitration'])
        self.step((('b','request_arbitration',again),('d','request_arbitration',self.covenant+'@3@c')))
        self.assertEqual(len(self.w['arbitration']['cases']),1)
        self.assertEqual([x['private_to'] for x in self.events],[['b'],['d']])

    def test_revocation_blocks_simultaneous_award_keeps_already_shared_snapshot(self):
        self.authorize();a,b=(self.w['seats'][s]['food'] for s in ('a','b'))
        outcome=self.step((('a','decline_arbitration',self.dispute),('c','decide_arbitration',self.dispute+'@4')))
        self.assertEqual(outcome['status'],'withdrawn')
        self.assertEqual((self.w['seats']['a']['food'],self.w['seats']['b']['food']),(a,b))
        self.assertIn(self.dispute,self.view('c')['arbitration']['cases'])
        self.assertFalse(self.view('c')['targets']['decide_arbitration'])

    def test_missing_consent_expires_silently_to_reviewer(self):
        self.open();self.step((('a','consent_arbitration',self.dispute),))
        self.step();self.step();case=self.step()
        self.assertEqual(case['status'],'expired')
        self.assertIsNone(case['evidence'])
        self.assertFalse(self.view('c')['arbitration']['cases'])
        self.assertEqual(self.events[0]['private_to'],['a','b'])

    def test_sorted_journal_resume_determinism(self):
        self.authorize();before=deepcopy(self.w)
        self.step((('c','decide_arbitration',self.dispute+'@2'),))
        saved=deepcopy(self.w);events=deepcopy(self.events)
        self.w=json.loads(json.dumps(before,sort_keys=True))
        self.step((('c','decide_arbitration',self.dispute+'@2'),))
        self.assertEqual(self.w,saved);self.assertEqual(self.events,events)
        self.assertEqual(e.digest(self.w),e.digest(saved))

if __name__=='__main__':unittest.main()
