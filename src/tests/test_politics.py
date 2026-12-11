from copy import deepcopy
from pathlib import Path
import tempfile
from unittest import TestCase

import engine
import politics
from politics_fixture import fixture
import relay


class PoliticsTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.replay=fixture()

    def t(self,n):
        return self.replay['turns'][n-1]

    def test_counteroffer_breach_and_fog(self):
        first=self.t(1)['observations']
        self.assertEqual(first['a']['targets']['propose_terms'],[])
        contact=self.t(3)['observations']['a']
        self.assertIn('c@aid-1',contact['targets']['propose_terms'])
        offered=self.t(4)['observations']['c']['politics']['terms']
        self.assertIn('terms-003-a',offered)
        self.assertNotIn('terms-003-a',self.t(4)['observations']['b']['politics']['terms'])
        self.assertIn('terms-003-a@aid-2',self.t(4)['observations']['c']['targets']['counter_terms'])
        proposals=self.t(7)['after']['politics']['terms']
        revised=proposals['terms-004-c']
        self.assertEqual(revised['responds_to'],'terms-003-a')
        self.assertEqual(revised['debtor'],'a')
        self.assertEqual(revised['beneficiary'],'c')
        self.assertEqual(revised['history'],[{'turn':6,'result':'fulfilled','food':2},
                                            {'turn':7,'result':'breached','food':0}])
        self.assertEqual(revised['status'],'breached')
        self.assertIn('c@aid-1',self.t(8)['observations']['a']['targets']['propose_terms'])
        for n in (3,4,5,6,7):
            entries=[x for x in self.t(n)['events'] if x.get('agreement')]
            self.assertTrue(entries)
            self.assertTrue(all(x['private_to']==['a','c'] for x in entries))

    def test_board_capture_and_peace_are_game_state_not_prose(self):
        self.assertEqual(self.t(11)['after']['ownership']['t-06-06'],'a')
        self.assertEqual(self.t(12)['after']['ownership']['t-06-06'],'c')
        self.assertIn(('a','c'),politics.blocking(self.t(13)['after'],14))
        self.assertNotIn('group-c-003@t-06-07',self.t(14)['observations']['c']['targets']['contest'])
        self.assertEqual(self.t(14)['after']['ownership']['t-06-07'],'a')
        self.assertEqual(self.t(16)['after']['politics']['terms']['terms-011-a']['status'],'completed')

    def test_no_orders_or_manual_request_for_retired_charter(self):
        r=self.replay; c=engine.prepare(r['scenario'])
        self.assertEqual(self.t(18)['after']['politics']['charters']['a']['controller'],'c')
        self.assertEqual(self.t(18)['after']['ownership']['t-06-04'],'a')
        self.assertEqual(self.t(18)['after']['seats']['a']['population'],self.t(17)['after']['seats']['a']['population'])
        self.assertEqual(self.t(19)['decisions']['a'],politics.inactive_decision(self.t(19)['observations']['a']))
        self.assertEqual(self.t(19)['decisions']['b']['source'],'scripted')
        self.assertIn('granary',self.t(19)['after']['seats']['b']['projects'])
        self.assertEqual(engine.resume(c,r['turns']),r['turns'][-1]['after'])
        with tempfile.TemporaryDirectory() as temp:
            plan={'seats':{s:{'mode':'manual'} for s in engine.SEATS}}
            out=relay.prepare(Path(temp),plan,c,{'records':r['turns'][:18]})
            self.assertEqual(sorted(p.name for p in out.iterdir()),['b-prompt.txt','c-prompt.txt','d-prompt.txt'])
        forbidden=deepcopy(self.t(19)['decisions']); forbidden['a']['source']='scripted'
        with self.assertRaisesRegex(ValueError,'Inactive seat'):
            engine.record(c,self.t(19)['before'],forbidden,18)

    def test_reciprocal_surrender_cycle_does_not_retire_both(self):
        w=deepcopy(self.t(17)['after'])
        q=w['politics']['terms']['terms-017-a']
        w['politics']['terms']['terms-017-c']={**q,'id':'terms-017-c','from':'c','to':'a'}
        c=engine.prepare(self.replay['scenario'])
        ds=deepcopy(self.t(18)['decisions'])
        ds['a']['action'].update(order='accept_terms',target='terms-017-c')
        result=engine.record(c,w,ds,17)
        self.assertTrue(all(politics.is_active(result['after'],s) for s in engine.SEATS))
        self.assertEqual(sum(e['kind']=='politics_deferred' for e in result['events']),2)

    def test_live_decision_dispatch_never_calls_retired_provider(self):
        import live
        from unittest.mock import patch
        row=self.t(19)
        assignments={s:(s,s,3) for s in engine.SEATS}
        urls={s:s for s in 'bcd'}  # No retired model server or URL is needed.
        with patch.object(live,'choose',side_effect=lambda url,*_: f'asked {url}') as chooser:
            result=live.governed_decisions(row['before'],row['observations'],assignments,urls,0,18)
        self.assertEqual(chooser.call_count,3)
        self.assertEqual([x.args[0] for x in chooser.call_args_list],list('bcd'))
        self.assertEqual(result['a'],row['decisions']['a'])
