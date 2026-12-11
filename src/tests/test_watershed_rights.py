from copy import deepcopy
from unittest import TestCase
import watershed_rights as water

SITE='t-07-04'
SOURCE='spring-a'


class SharedSpringTest(TestCase):
    def setUp(self):
        self.w=water.initialize({'seats':{s:{'timber':8} for s in 'abc'},
                                'water_sources':{SITE:{'id':SOURCE,'tile':SITE,'capacity_per_turn':1}}})
        self.s=self.w['watershed']['springs'][SOURCE]
        self.events=[]

    def ob(self,s,turn,dry=True,discovered=True,sight='known'):
        o={'turn':turn,'harvest':1 if dry else 3,'contacts':{'b':'B'} if s=='a' else {'a':'A'},
           'own':self.w['seats'][s],
           'water_sources':{SOURCE:{'sight':sight}} if discovered and s in 'ab' else {},'targets':{}}
        water.observation(self.w,s,o)
        return o

    def step(self,turn,crops=(),dry=True,discovered=True,**orders):
        w=deepcopy(self.w)
        os={s:self.ob(s,turn,dry,discovered) for s in 'abc'}
        choices={s:{'order':x[0],'target':x[1],'effort':x[2] if len(x)>2 else 0}
                 for s,x in orders.items()}
        def ev(kind,actor,message,**params):self.events.append((kind,actor,params))
        water.advance(w,self.w,choices,os,turn-1,ev)
        state=water.allocate(w,self.w,{s:('stream',SOURCE) for s in crops},turn,ev)
        self.assertLessEqual(self.s['storage'],2)
        self.assertGreaterEqual(self.s['storage'],0)
        return state

    def test_receipt_requires_guest_discovery_and_only_parties_see_it(self):
        self.step(1,a=('offer_water_access','b@spring-a'))
        self.assertNotIn('water-001-a',self.ob('b',2,discovered=False)['targets']['accept_water_access'])
        self.assertNotIn('water-001-a',self.ob('c',2)['watershed']['permits'])
        self.assertNotIn(SOURCE,self.ob('c',2)['watershed']['sources'])
        self.assertNotIn('storage',self.ob('b',2,sight='stale')['watershed']['sources'][SOURCE])
        denied=self.step(2,crops='b',discovered=False,b=('accept_water_access','water-001-a'))
        self.assertEqual(denied,{'b':'no-right'})
        self.assertEqual(self.s['storage'],2)
        self.step(3,b=('accept_water_access','water-001-a'))
        self.assertIn('water-001-a',self.ob('a',4)['watershed']['permits'])

    def test_concurrency_consumes_exactly_once_and_rotates_scarcity(self):
        self.step(1,a=('offer_water_access','b@spring-a'))
        self.step(2,b=('accept_water_access','water-001-a'),crops='a')
        self.assertEqual(self.s['storage'],1)
        chosen=self.step(3,crops='ba')
        self.assertEqual(chosen,{'b':'granted','a':'depleted'})
        self.assertEqual(self.s['storage'],0)
        choice=self.step(4,crops='ba',dry=False)
        self.assertEqual(choice,{'a':'granted','b':'depleted'})
        self.assertEqual(self.s['storage'],0)

    def test_dated_revocation_preserves_current_frozen_right_not_later_use(self):
        self.step(1,a=('offer_water_access','b@spring-a'))
        self.step(2,b=('accept_water_access','water-001-a'))
        self.assertEqual(self.step(3,crops='b',a=('revoke_water_access','water-001-a')),{'b':'granted'})
        self.assertEqual(self.step(4,crops='b'),{'b':'no-right'})

    def test_cost_backed_restoration_is_delayed_and_does_not_mint_past_capacity(self):
        self.s['storage']=0
        self.step(1,a=('restore_watershed',SOURCE,1))
        self.assertEqual(self.w['seats']['a']['timber'],8)
        self.step(2,a=('restore_watershed',SOURCE,2))
        self.assertEqual(self.s['storage'],0)
        self.assertEqual(self.w['seats']['a']['timber'],5)
        self.assertEqual(self.step(3,crops='a'),{'a':'granted'})
        self.step(4);self.step(5);self.step(6)
        self.assertEqual(self.s['storage'],2)
        self.assertEqual(len([x for x in self.events if x[0]=='watershed_restored']),1)


class ResolvedCropRightsTest(TestCase):
    def test_identical_crop_different_authorization_and_later_repair(self):
        from watershed_fixture import fixture
        import engine
        r=fixture(); declined=fixture(without_consent=True)
        def event(replay,n,seat,kind):
            return next(e for e in replay['turns'][n-1]['events'] if e['seat']==seat and e['kind']==kind)
        self.assertEqual(event(r,13,'c','field_harvested')['food'],9)
        self.assertEqual(event(declined,13,'c','field_harvested')['food'],3)
        self.assertEqual(event(declined,13,'c','spring_draw_unavailable')['result'],'no-right')
        w=r['turns'][12]['after']
        self.assertEqual(w['watershed']['springs']['spring-a']['storage'],0)
        self.assertEqual(w['water_sources']['t-07-04']['drawn'],2)
        self.assertEqual(event(r,17,'a','spring_draw_unavailable')['result'],'depleted')
        self.assertEqual(event(r,17,'a','field_harvested')['food'],3)
        self.assertEqual(event(r,18,'a','watershed_restored')['deltas'],{'timber':-3})
        self.assertEqual(event(r,22,'a','field_harvested')['food'],9)
        hidden=r['turns'][12]['observations']['d']
        self.assertNotIn('water-009-a',hidden['watershed']['permits'])
        c=engine.prepare(r['scenario'])
        self.assertEqual(engine.digest(engine.resume(c,r['turns'][:13])),r['turns'][12]['checkpoint_sha256'])

    def test_actual_revocation_changes_future_food_not_committed_current_window(self):
        from watershed_fixture import fixture
        import engine
        restored=fixture(revoke_on=12,resume_at=(11,12,13))
        self.assertEqual(restored['replay_sha256'],fixture(revoke_on=12)['replay_sha256'])
        unchanged=fixture()
        self.assertEqual(unchanged['replay_sha256'],'447d1a850b4edabcf70a80344232c969085c7aac0270f6f2c0cabc564b40bcd8')
        today=fixture(revoke_on=13)
        self.assertEqual(restored['turns'][:11],unchanged['turns'][:11])
        self.assertEqual(today['turns'][:12],unchanged['turns'][:12])
        for replay,expected in ((unchanged,9),(restored,3),(today,9)):
            row=replay['turns'][12]
            guest,=[e for e in row['events'] if e['kind']=='field_harvested' and e['seat']=='c']
            self.assertEqual(guest['food'],expected)
            source=row['after']['watershed']['springs'][SOURCE]
            self.assertEqual(source['storage'],0 if replay is unchanged else 1)
            self.assertNotIn('water-009-a',row['observations']['d']['watershed']['permits'])
            self.assertTrue(engine.verify(replay))
        [revocation]=[e for e in restored['turns'][11]['events'] if e['kind']=='water_access_revoked']
        self.assertEqual(revocation['private_to'],['a','c'])
        [draw]=[e for e in restored['turns'][12]['events'] if e['kind']=='spring_draw_unavailable' and e['seat']=='c']
        self.assertEqual(draw['result'],'no-right')
        self.assertEqual(today['turns'][12]['after']['watershed']['permits']['water-009-a']['status'],'revoked')
