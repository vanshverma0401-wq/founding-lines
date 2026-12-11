from copy import deepcopy
from unittest import TestCase
import civic

PATH = ['t-00-00', 't-01-00', 't-02-00']
ROAD = civic.edge_id(*PATH[:2])
HOMES = {'a': PATH[0], 'b': PATH[-1], 'c':'t-00-01'}
OFFER = {'id': 'example', 'from':'a', 'to':'b', 'kind':'offer_food'}
FIXTURE = {'tiles': [{'id':f't-{x:02d}-00','x':x,'y':0,'terrain':'forest' if x==2 else 'plains'}
                     for x in range(3)] + [{'id':'t-00-01','x':0,'y':1,'terrain':'river'}],
           'rules': {'barter_food': 4, 'barter_timber': 2}}


class CivicTests(TestCase):
    def setUp(self):
        self.w = civic.initialize({
            'seats': {s:{'food':10,'timber':10} for s in HOMES},
            'ownership': dict(zip(PATH, 'aab')),
        })
        self.events = []
        self.fails = []

    def ev(self, kind, seat, text, **kw):
        self.events.append((kind, seat, kw))

    def fail(self, seat, msg):
        self.fails.append((seat, msg))

    def obs(self, seat):
        tiles = PATH if seat != 'c' else [HOMES['c']]
        obs = {'home': HOMES[seat], 'own_tiles':[k for k,v in self.w['ownership'].items() if v==seat],
               'tiles':{t:{'status':'known'} for t in tiles}}
        obs['civic'],obs['targets']=civic.observation(FIXTURE,self.w,seat,obs)
        return obs

    def step(self, i, order=None, target=ROAD, effort=2, shocks=()):
        begin = deepcopy(self.w)
        civic.advance(FIXTURE, begin, self.w,
                      {} if order is None else {'a':{'order':order,'target':target,'effort':effort}},
                      {'a':self.obs('a')}, i, self.ev, self.fail, shocks)

    def send(self, i=0, observations=None):
        obs = observations if observations is not None else {s:self.obs(s) for s in HOMES}
        return civic.dispatch(FIXTURE,self.w,[('b',OFFER,'a','b')],obs,HOMES,i,self.ev,self.fail)

    def test_queued_road_work_and_upkeep_charged_once(self):
        self.step(0,'build_road')
        self.assertEqual(self.w['civic']['projects'][ROAD]['work_done'],1)
        self.assertNotIn(ROAD,self.obs('c')['civic']['projects'])
        self.step(1,'build_road')
        self.assertEqual(self.w['seats']['a']['timber'],6)
        self.assertTrue(self.fails)
        self.step(2,'work_road')
        self.assertEqual(self.w['civic']['projects'][ROAD]['work_done'],3)
        self.step(3,'work_road')
        self.assertNotIn(ROAD,self.w['civic']['projects'])
        self.assertEqual(self.w['civic']['roads'][ROAD]['condition'],'open')
        self.step(7)
        self.assertEqual(self.w['civic']['roads'][ROAD]['condition'],'worn')
        self.step(8,'maintain_road')
        self.assertEqual(self.w['civic']['roads'][ROAD]['condition'],'open')
        self.assertEqual(self.w['seats']['a']['timber'],5)

    def test_cancel_and_reject_nonadjacent_or_river(self):
        self.step(0,'build_road',target=civic.edge_id(PATH[0],PATH[-1]))
        self.step(0,'build_road',target=civic.edge_id(PATH[0],HOMES['c']))
        self.assertEqual(len(self.fails),2)
        self.step(1,'build_road')
        self.step(2,'cancel_road')
        self.assertEqual(self.w['civic']['projects'],{})
        self.assertEqual(self.w['seats']['a']['timber'],6)

    def test_freight_dual_payload_positions_and_arrival_once(self):
        self.assertEqual(self.send(),{'example'})
        self.assertEqual(self.send(),set())
        self.assertEqual(self.w['seats']['a']['food'],6)
        self.assertEqual(self.w['seats']['b']['timber'],8)
        self.assertNotIn('example',self.obs('c')['civic']['cargo'])
        x=self.w['civic']['cargo']['example']
        self.assertEqual(x['eta_turn'],6)
        self.step(1); self.step(2)
        self.assertEqual((x['food_tile'],x['timber_tile']),(PATH[1],PATH[2]))
        self.step(3)
        self.assertEqual((x['food_tile'],x['timber_tile']),(PATH[1],PATH[1]))
        self.step(4);self.step(5);self.step(6)
        self.assertEqual(x['status'],'delivered')
        self.assertEqual(self.w['seats']['b']['food'],14)
        self.assertEqual(self.w['seats']['a']['timber'],12)
        self.assertEqual(sum(k=='cargo_delivered' for k,_,_ in self.events),1)

    def test_disruption_during_reverse_legs_books_return_once(self):
        self.assertEqual(self.send(),{'example'})
        self.step(1); self.step(2); self.step(3)
        self.step(4,shocks=(ROAD,))
        self.step(5,shocks=(ROAD,))
        cargo=self.w['civic']['cargo']['example']
        self.assertEqual(cargo['status'],'failed')
        self.assertEqual(self.w['seats']['a']['food'],10)
        self.assertEqual(self.w['seats']['b']['timber'],10)
        self.assertEqual(sum(k=='cargo_failed' for k,_,_ in self.events),1)

    def test_road_shortens_delivery_and_unseen_route_fails(self):
        obs={s:self.obs(s) for s in HOMES}
        del obs['b']['tiles'][PATH[1]]
        self.assertEqual(self.send(observations=obs),set())
        self.assertEqual(self.w['seats']['a']['food'],10)
        self.step(0,'build_road');self.step(1,'work_road');self.step(2,'work_road')
        self.assertEqual(self.send(i=2),{'example'})
        self.assertEqual(self.w['civic']['cargo']['example']['edge_turns'],[1,3])

    def test_reserve_supply_requires_policy_and_is_not_private_balance(self):
        self.step(0,'contribute_food',target=HOMES['a'])
        self.assertEqual(self.w['seats']['a']['food'],7)
        self.assertEqual(self.w['civic']['reserves']['a']['food'],3)
        self.assertEqual(civic.feed(self.w,'a',9,self.ev),0)
        self.step(1,'reserve_meals',target=HOMES['a'])
        self.assertEqual(civic.feed(self.w,'a',9,self.ev),2)
        self.assertEqual(self.w['seats']['a']['food'],7)
        self.assertEqual(self.w['civic']['reserves']['a']['food'],1)


class EngineCivicFixtureTests(TestCase):
    def test_authored_replay_books_each_terminal_outcome_once(self):
        from civic_fixture import civic_fixture, EDGE
        r=civic_fixture()
        turn=lambda n:r['turns'][n-1]
        first='offer-007-a'; second='offer-010-a'
        road=turn(4)['after']['civic']['roads'][EDGE]
        self.assertEqual(road['completed_turn'],4)
        self.assertEqual(turn(8)['after']['civic']['cargo'][first]['status'],'traveling')
        self.assertEqual(turn(9)['after']['civic']['cargo'][first]['status'],'failed')
        self.assertEqual(turn(11)['after']['civic']['cargo'][second]['edge_turns'][0],1)
        self.assertEqual(turn(23)['after']['civic']['cargo'][second]['status'],'traveling')
        self.assertEqual(turn(24)['after']['civic']['cargo'][second]['status'],'delivered')
        self.assertIn(first,turn(9)['observations']['a']['civic']['cargo'])
        self.assertIn(first,turn(9)['observations']['c']['civic']['cargo'])
        self.assertNotIn(first,turn(9)['observations']['b']['civic']['cargo'])
        self.assertNotIn(first,turn(9)['observations']['d']['civic']['cargo'])
        out=turn(34)['after']['civic']['cargo']
        self.assertEqual({x['status'] for x in out.values()},{'failed','delivered'})
