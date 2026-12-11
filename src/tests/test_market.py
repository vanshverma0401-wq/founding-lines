from copy import deepcopy
from unittest import TestCase
import market


class LocalWorkshopAndEscrow(TestCase):
    def setUp(self):
        self.events=[]
        self.errors=[]
        self.world=market.initialize({'seats': {s:{'timber':6} for s in ('a','b','c','d')}})
        self.m=self.world['market']

    def actor_view(self, s, t):
        state, targets=market.observation(self.world,s,{'home':f'home-{s}','turn':t})
        return {'market':state,'targets':targets}

    def step(self, turn, **orders):
        w=deepcopy(self.world)
        obs={s:self.actor_view(s,turn) for s in self.world['seats']}
        actions={s:{'order':x[0],'target':x[1],'effort':x[2] if len(x)>2 else 0} for s,x in orders.items()}
        def ev(kind, seat, text, **fields):
            self.events.append({'kind':kind,'seat':seat,**fields})
        market.advance(w,self.world,actions,obs,turn-1,ev,
                       lambda s,msg:self.errors.append((s,msg)))
        self.assertEqual(sum(x['tokens'] for x in self.m['workshops'].values())
                         +sum(x['escrow_tokens'] for x in self.m['book'].values())
                         +self.m['public_levy'],48)
        self.assertTrue(all(v>=0 for row in self.m['workshops'].values() for v in row.values()))

    def test_real_recipe_intermediate_and_paid_labor(self):
        self.step(1,a=('make_tools','home-a',3))
        self.assertEqual(self.world['seats']['a']['timber'],6)
        self.step(2,a=('make_fuel','home-a',1))
        self.assertEqual(self.world['seats']['a']['timber'],6)
        self.step(3,a=('make_fuel','home-a',2))
        self.assertEqual(self.world['seats']['a']['timber'],4)
        self.assertEqual(self.m['workshops']['a']['fuel'],2)
        self.step(4,a=('make_tools','home-a',3))
        self.assertEqual(self.world['seats']['a']['timber'],3)
        self.assertEqual(self.m['workshops']['a'],{'tokens':12,'fuel':1,'tools':1})
        self.assertEqual(len(self.errors),2)

    def test_maker_price_and_token_fee_transfer(self):
        self.step(1,a=('make_fuel','home-a',2))
        self.step(2,a=('market_ask','fuel@4'))
        self.assertEqual(self.m['workshops']['a']['fuel'],1)
        b=self.actor_view('b',3)['market']
        self.assertEqual(b['own'],{'tokens':12,'fuel':0,'tools':0})
        self.assertEqual(b['book'][0]['price'],4)
        self.assertNotIn('escrow_goods',b['book'][0])
        self.assertNotIn('workshops',b)
        self.step(3,b=('market_bid','fuel@8'))
        fill=self.m['fills'][0]
        self.assertEqual((fill['price'],fill['levy'],fill['lot']),(4,1,1))
        self.assertEqual(self.m['workshops']['a'],{'tokens':15,'fuel':1,'tools':0})
        self.assertEqual(self.m['workshops']['b'],{'tokens':8,'fuel':1,'tools':0})
        self.assertEqual(self.m['public_levy'],1)
        self.step(4)
        self.assertEqual(len(self.m['fills']),1)

    def test_cancel_and_expiration_return_escrow_once(self):
        self.step(1,a=('market_bid','fuel@8'))
        self.assertEqual(self.m['workshops']['a']['tokens'],4)
        self.step(2,a=('market_bid','tools@8'))
        self.assertEqual(len(self.errors),1)
        self.step(3,b=('market_cancel','mkt-001-a'))
        self.assertEqual(self.m['workshops']['a']['tokens'],4)
        self.step(4,a=('market_cancel','mkt-001-a'))
        self.assertEqual(self.m['workshops']['a']['tokens'],12)
        self.step(5,a=('market_bid','fuel@8'))
        self.step(6);self.step(7);self.step(8);self.step(9);self.step(10)
        self.assertEqual(self.m['workshops']['a']['tokens'],12)
        self.assertEqual([x['kind'] for x in self.events].count('market_expired'),1)

    def test_simultaneous_competition_and_no_self_fill(self):
        self.step(1,a=('make_fuel','home-a',2))
        self.step(2,a=('market_bid','fuel@7'))
        self.step(3,a=('market_ask','fuel@6'),b=('market_bid','fuel@7'),c=('market_bid','fuel@7'))
        self.assertEqual(len(self.m['fills']),1)
        fill=self.m['fills'][0]
        self.assertEqual(fill['seller'],'a')
        self.assertEqual(fill['buyer'],'c')  # T3 priority rotates to seat C.
        self.assertEqual(fill['price'],6)
        self.assertIn('mkt-002-a',self.m['book'])
        self.assertIn('mkt-003-b',self.m['book'])

    def test_non_crossing_orders_keep_escrow_and_fee_max_is_two(self):
        self.step(1,a=('make_fuel','home-a',2))
        self.step(2,a=('market_ask','fuel@8'),b=('market_bid','fuel@3'))
        self.assertEqual(self.m['fills'],[])
        self.assertEqual(len(self.m['book']),2)
        self.step(3,c=('market_bid','fuel@8'))
        self.assertEqual(self.m['public_levy'],2)
        self.assertEqual(self.m['fills'][0]['price'],8)
        self.assertEqual(self.m['workshops']['c']['tokens'],4)
        self.assertEqual(self.m['workshops']['b']['tokens'],9)
