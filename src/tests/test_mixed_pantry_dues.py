"""Independent mixed-system food, fiscal and authority assertions."""
import json
import unittest
import engine
import mixed_pantry_dues_fixture as proof


def events(t,kind,s='a'):
    return [x for x in t['events'] if x['kind']==kind and x['seat']==s]


def tokens(w):
    m=w['market']
    return (sum(x['tokens'] for x in m['workshops'].values())+
            sum(x['escrow_tokens'] for x in m['book'].values())+m['public_levy']+
            sum(x['treasury']['tokens'] for x in w['revenue']['local'].values()))


class MixedAccounts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.runs={(seed,held):proof.run(seed,held) for seed in proof.SEEDS for held in (False,True)}

    def test_one_food_policy_changes_meals_not_fiscal_ledger(self):
        for seed in proof.SEEDS:
            released,held=(self.runs[seed,b]['turns'] for b in (False,True))
            self.assertEqual(released[:16],held[:16])
            for n in (18,21):
                yes,no=released[n-1],held[n-1]
                [d]=events(yes,'town_pantry_dispatched')
                [r]=events(yes,'household_reserve_release')
                self.assertEqual((d['private_to'],d['deltas'],r['deltas']),
                                 (['a'],{'pantry_food':-2,'public_food':2},{'public_food':-2}))
                self.assertLess(yes['events'].index(d),yes['events'].index(r))
                ym,nm=events(yes,'meals')[0],events(no,'meals')[0]
                self.assertEqual((ym['food'],ym['public_food'],nm['public_food'],nm['unfed']-ym['unfed']),
                                 (nm['food'],2,0,2))
                self.assertFalse(events(no,'town_pantry_dispatched'))
                self.assertEqual(yes['after']['civic']['reserves']['a']['food'],0)
            for n in (19,20):
                t=released[n-1]
                self.assertEqual(len(events(t,'town_pantry_supply_blocked')),1)
                self.assertFalse(events(t,'town_pantry_dispatched'))
                stock=lambda w:w['town_pantry']['pantries'][proof.SITE]['stock']
                self.assertEqual(stock(t['before']),stock(t['after']))
            for yes,no in zip(released,held):
                self.assertEqual(yes['after']['market'],no['after']['market'])
                self.assertEqual(yes['after']['revenue'],no['after']['revenue'])
            for mode,rows in ((0,released),(4,held)):
                [opened]=events(rows[9],'town_pantry_opened')
                [funded]=events(rows[10],'town_pantry_stocked')
                self.assertLess(opened['deltas']['timber'],0)
                self.assertEqual(funded['deltas'],{'food':-4,'pantry_food':4})
                self.assertFalse(events(rows[11],'town_pantry_stocked'))
                self.assertEqual(len(events(rows[11],'town_pantry_deferred')),1)
                self.assertEqual(rows[-1]['after']['town_pantry']['pantries'][proof.SITE]['stock'],mode)

    def test_public_due_floor_unauthorized_actions_and_restores(self):
        for r in self.runs.values():
            ts=r['turns']
            t18,t19,t20,t21,t24=(ts[n-1] for n in (18,19,20,21,24))
            [defer]=events(t18,'town_pantry_deferred','b')
            self.assertEqual((defer['reason'],defer['private_to']),('town_order_unavailable',['b']))
            self.assertNotIn(proof.SITE,t18['observations']['b']['town_pantry']['pantries'])
            [bid]=[x for x in t19['after']['market']['book'].values() if x['seat']=='a']
            self.assertEqual(bid['escrow_tokens'],8)
            self.assertNotIn(bid['id'],t20['observations']['b']['targets']['market_cancel'])
            self.assertTrue(any('target unavailable' in x['text'] for x in events(t20,'order_deferred','b')))
            [fill]=events(t20,'market_filled','c')
            self.assertEqual((fill['transaction']['price'],fill['transaction']['levy']), (8,2))
            self.assertEqual(t20['after']['market']['public_levy'],2)
            self.assertEqual(t20['after']['market']['workshops']['a']['tokens'],4)
            self.assertEqual(t20['after']['market']['workshops']['a']['fuel'],1)
            [ordinary]=events(t21,'public_dues')
            [limited]=events(t24,'public_dues')
            self.assertEqual((ordinary['assessed'],ordinary['collected'],limited['assessed'],limited['collected']),(2,2,2,0))
            for t in (t21,t24):
                self.assertEqual(t['after']['market']['workshops']['a']['tokens'],2)
                self.assertEqual(t['after']['revenue']['local']['a']['treasury'],{'tokens':2,'food':0,'timber':0})
            cfg=engine.prepare(r['scenario'])
            initial=tokens(ts[0]['before'])
            for t in ts:
                self.assertEqual(tokens(t['after']),initial)
                self.assertFalse(any(x['recipient']=='a' for x in t['observations']['b']['revenue']['history'].values()))
            for n in (17,19,20,23):
                restored=json.loads(json.dumps(engine.resume(cfg,ts[:n])))
                self.assertEqual(engine.digest(restored),ts[n-1]['checkpoint_sha256'])
                for t in ts[n:]:
                    again=engine.record(cfg,restored,t['decisions'],t['turn']-1)
                    self.assertEqual(again,t)
                    restored=again['after']
