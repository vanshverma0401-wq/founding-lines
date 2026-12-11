"""Cross-era endowment produces real archived lessons with finite upkeep."""
import json
from copy import deepcopy
import unittest
import engine
from orders import interpret, model_grammar, OrderTargetError
from network_endowment_fixture import run, CASES, SEEDS, OUTPOST, FIRST, SECOND, ROAD


def at(r,n):return r['turns'][n-1]


def events(r,name):
    return [(t['turn'],x) for t in r['turns'] for x in t['events'] if x['seat']=='a' and x['kind']==name]


class NetworkEndowmentTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.r={s:{k:run(s,k) for k in CASES} for s in SEEDS}

    def test_gates_money_and_scoped_affordance(self):
        for seed,roots in self.r.items():
            r=roots['funded']
            with self.subTest(seed=seed):
                self.assertEqual([(n,x['era']) for n,x in events(r,'era_advanced')],[(11,'scholastic'),(21,'networked')])
                self.assertNotIn(OUTPOST,at(r,24)['observations']['a']['targets']['endow_reading_room'])
                row=at(r,28);o=row['observations']['a'];action=row['decisions']['a']['action']
                self.assertEqual(interpret(action,o)['target'],OUTPOST)
                line=next(x for x in model_grammar(o,engine.allowed_orders(o)).splitlines() if 'endow_reading_room' in x)
                self.assertTrue(line.endswith('work-1'))
                for seat in 'bcd':
                    other=at(r,29)['observations'][seat]
                    self.assertFalse(other['network_endowment']['books'])
                    with self.assertRaises(OrderTargetError):interpret(action,row['observations'][seat])
                (n,pay),=events(r,'network_endowment_funded')
                self.assertEqual((n,pay['deltas'],pay['private_to']),(28,{'timber':-3,'endowment_timber':3},['a']))
                for q in roots.values():
                    for t in q['turns']:
                        b=t['before']['network_endowment'].get(OUTPOST,{'escrow':0,'spent':0})
                        a=t['after']['network_endowment'].get(OUTPOST,{'escrow':0,'spent':0,'contributed':0})
                        delta=sum(x.get('deltas',{}).get('endowment_timber',0) for x in t['events'])
                        self.assertEqual((a['escrow'],a['escrow']+a['spent']),(b['escrow']+delta,a['contributed']))

    def test_refusal_interruption_and_actual_later_service(self):
        for seed,roots in self.r.items():
            yes,held,blocked,restored=[roots[k] for k in CASES]
            with self.subTest(seed=seed):
                self.assertEqual(yes['turns'][:27],held['turns'][:27])
                self.assertEqual(yes['turns'][:28],blocked['turns'][:28])
                self.assertEqual(blocked['turns'][:31],restored['turns'][:31])
                self.assertEqual([n for n,_ in events(yes,'network_endowment_renewed')],[29])
                self.assertEqual([n for n,_ in events(restored,'network_endowment_renewed')],[38])
                self.assertEqual([n for n,_ in events(blocked,'network_endowment_paused')],[29])
                self.assertFalse(events(blocked,'network_endowment_renewed'))
                self.assertEqual(at(blocked,29)['after']['network_endowment'][OUTPOST]['escrow'],3)
                self.assertEqual(at(restored,32)['after']['network_endowment'][OUTPOST]['escrow'],3)
                for r,k in ((yes,[24,31]),(held,[24]),(blocked,[24]),(restored,[24,33])):
                    self.assertEqual([n for n,_ in events(r,'network_archive_taught')],k)
                    o=at(r,40)['after']
                    self.assertEqual(o['culture']['local']['a']['education_points'],len(k)*2)
                    self.assertIn(OUTPOST+'@'+FIRST,o['civic_network']['lessons'])
                    self.assertEqual(OUTPOST+'@'+SECOND in o['civic_network']['lessons'],len(k)==2)
                self.assertIn(OUTPOST+'@'+SECOND,at(yes,31)['observations']['a']['targets']['teach_local_archive'])
                self.assertNotIn(OUTPOST+'@'+SECOND,at(blocked,31)['observations']['a']['targets']['teach_local_archive'])
                (_, renewal),=events(restored,'network_endowment_renewed')
                self.assertEqual((renewal['route'],renewal['deltas'],renewal['until']),
                                 ([ROAD],{'endowment_timber':-1,'endowment_spent':1},40))

    def test_exact_resume_after_funding_and_reopening(self):
        for seed,roots in self.r.items():
            for case,r in roots.items():
                with self.subTest(seed=seed,case=case):
                    cfg=engine.prepare(r['scenario'])
                    off=deepcopy(r['scenario']);off.pop('network_endowment')
                    legacy=engine.prepare(off);o=engine.observe(legacy,engine.start(legacy),'a',0)
                    self.assertNotIn('network_endowment',o)
                    for cut in (28,32):
                        w=engine.resume(cfg,json.loads(json.dumps(r['turns'][:cut])))
                        for row in r['turns'][cut:]:
                            new=engine.record(cfg,w,row['decisions'],row['turn']-1)
                            self.assertEqual(new,row);w=new['after']
