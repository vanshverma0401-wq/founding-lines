from copy import deepcopy
import json
from pathlib import Path
import unittest
import engine as e
from fixture import fixture,order


class EngineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c=e.load_config()
        cls.r=fixture()

    def idle(self):
        return {s:order() for s in e.SEATS}

    def test_reproducible_seeded_map_and_symmetry(self):
        m=e.byid(self.c)
        self.assertEqual(len(m),24*16)
        self.assertTrue({'plains','forest','ridge','river'}<=set(x['terrain'] for x in m.values()))
        self.assertEqual(e.basin(self.c['seed']),e.basin(self.c['seed']))
        self.assertNotEqual(e.basin(self.c['seed']),e.basin(self.c['seed']+1))
        w=e.start(self.c)
        self.assertTrue(all(x==w['seats']['a'] for x in w['seats'].values()))
        def options(s):
            o=e.observe(self.c,w,s,0)
            return {k:len(o['targets'][k]) for k in o['targets']}, sorted(v['terrain'] for v in o['tiles'].values())
        self.assertEqual(len({str(options(s)) for s in e.SEATS}),1)

    def test_config_seed_duration_resources_and_drought(self):
        raw=e.scenario_state(self.c)
        raw.update(turns=6,drought_turns=[2])
        raw['founding']['food']=9
        c=e.prepare(raw)
        self.assertEqual(len(e.start(c)['settlements']),4)
        self.assertEqual(e.start(c)['seats']['d']['food'],9)
        self.assertEqual([e.season(c,i)[1] for i in range(6)],[3,1,3,2,3,3])
        raw['drought_turns']=[7]
        with self.assertRaises(ValueError):e.prepare(raw)

    def test_visibility_filters_private_stock_and_forecast(self):
        a=e.start(self.c);b=deepcopy(a)
        b['seats']['d']['food']=999
        obs=e.observe(self.c,a,'a',0)
        self.assertEqual(obs,e.observe(self.c,b,'a',0))
        self.assertNotIn(e.tile_id(*e.HOMES['d']),obs['tiles'])
        self.assertNotIn('drought_turns',obs)
        self.assertNotIn('999',e.prompt(obs))
        self.assertNotIn('Autumn',e.prompt(obs))

    def test_scout_updates_then_stales(self):
        w=e.start(self.c)
        a=self.idle();a['a']=order('scout','t-08-04',8,1)
        after,ev=e.resolve(self.c,w,a,0)
        tile='t-11-04'
        self.assertEqual(e.observe(self.c,after,'a',1)['tiles'][tile]['status'],'known')
        retained=e.observe(self.c,after,'a',1)['tiles'][tile]
        renewed,_=e.resolve(self.c,after,self.idle(),1)
        later=e.observe(self.c,renewed,'a',2)['tiles'][tile]
        self.assertEqual({**retained,'status':'stale'},later)
        self.assertNotIn(tile,e.observe(self.c,renewed,'d',2)['tiles'])

    def test_resource_accounting_all_turns(self):
        for t in self.r['turns']:
            for s in e.SEATS:
                prior=t['before']['seats'][s];nxt=t['after']['seats'][s]
                food,wood,unfed=prior['food'],prior['timber'],prior['unfed_total']
                for v in t['events']:
                    if v['kind']=='trade_cleared':
                        coeff=1 if s==v['food_to'] else -1 if s==v['food_from'] else 0
                        food+=coeff*v['food'];wood-=coeff*v['timber'];continue
                    if v['seat']!=s:continue
                    if v['kind']=='production':food+=v['food'];wood+=v['timber']
                    if v['kind']=='project_completed':wood-=v['timber']
                    if v['kind'] in ('expanded','contested'):wood-=e.COST['expand' if v['kind']=='expanded' else 'contest'][1]
                    if v['kind']=='meals':food-=v['food'];unfed+=v['unfed']
                    if v['kind']=='overflow':food-=v['food_lost']
                self.assertEqual((food,wood,unfed),(nxt['food'],nxt['timber'],nxt['unfed_total']))
                self.assertTrue(0<=food<=nxt['capacity'] and wood>=0)
            self.assertEqual(t['checkpoint_sha256'],e.digest(t['after']))

    def test_drought_and_project_timing(self):
        t1,t2,t3,t4=self.r['turns'][:4]
        self.assertEqual(t3['harvest'],1)
        self.assertEqual(t1['after']['seats']['d']['capacity'],62)
        def produced(t,s):return next(v for v in t['events'] if v['seat']==s and v['kind']=='production')['food']
        self.assertEqual(produced(t2,'b'),24)
        self.assertEqual(produced(t3,'b'),20)
        self.assertEqual(produced(t3,'d'),10)
        self.assertEqual(produced(t4,'d'),16)
        t8=self.r['turns'][7]
        self.assertNotIn('irrigation',t8['after']['seats']['a']['projects'])
        self.assertTrue(any(v['kind']=='project_deferred' for v in t8['events']))

    def test_land_bonus_begins_next_turn(self):
        t1,t2=self.r['turns'][:2]
        a1=next(v for v in t1['events'] if v['seat']=='a' and v['kind']=='production')
        a2=next(v for v in t2['events'] if v['seat']=='a' and v['kind']=='production')
        self.assertEqual(a1['food_from_land'],0);self.assertEqual(a2['food_from_land'],1)

    def test_offer_is_private_delayed_and_duplicate_cannot_clear(self):
        w=e.start(self.c);a=self.idle()
        a['b']=order('offer_food','d');a['d']=order('accept','offer-001-b')
        w,v=e.resolve(self.c,w,a,0)
        self.assertFalse(any(t['kind']=='trade_cleared' for t in v))
        self.assertEqual(e.observe(self.c,w,'a',1)['offers'],[])
        self.assertEqual(e.observe(self.c,w,'d',1)['offers'][0]['id'],'offer-001-b')
        a=self.idle();a['d']=order('accept','offer-001-b');a['a']=order('accept','offer-001-b')
        w,v=e.resolve(self.c,w,a,1)
        self.assertEqual(sum(t['kind']=='trade_cleared' for t in v),1)
        self.assertEqual(len(w['shipments']),1)
        w,v=e.resolve(self.c,w,a,2)
        self.assertFalse(any(t['kind']=='trade_cleared' for t in v));self.assertEqual(w['shipments'],[])

    def test_offer_expiration_and_deduplication(self):
        w=e.start(self.c);a=self.idle();a['b']=order('offer_timber','d')
        w,_=e.resolve(self.c,w,a,0);w,v=e.resolve(self.c,w,a,1)
        self.assertEqual(len(w['offers']),1)
        self.assertTrue(any(x['kind']=='order_deferred' for x in v))
        w,v=e.resolve(self.c,w,self.idle(),2)
        self.assertEqual(w['offers'],[])
        self.assertTrue(any(x['kind']=='offer_expired' for x in v))

    def test_simultaneous_barters_do_not_overspend(self):
        w=e.start(self.c)
        w['seats']['a']['food']=4
        w['offers']=[{'id':s,'from':'a','to':s,'kind':'offer_food','posted':0,'expires':3} for s in ('b','c')]
        actions=self.idle();actions['a']=order(farm=0)
        for s in ('b','c'):actions[s]=order('accept',s)
        w,events=e.resolve(self.c,w,actions,0)
        self.assertEqual(sum(v['kind']=='trade_cleared' for v in events),0)
        self.assertEqual(sum('oversubscribed' in v.get('reason','') for v in events),2)
        self.assertEqual(w['seats']['a']['unfed_total'],8)

    def test_treaty_and_peace_keep_conflict_abstract(self):
        t4,t5,t6,t7=self.r['turns'][3:7]
        self.assertEqual(t4['after']['ownership']['t-06-08'],'a')
        self.assertEqual(t4['after']['treaties'][0]['parties'],['b','d'])
        self.assertEqual(t5['before']['ownership'],t5['after']['ownership'])
        self.assertTrue(any(v['kind']=='peace' for v in t5['events']))
        self.assertEqual(t7['after']['ownership']['t-06-08'],'c')
        old=next(v for v in t4['after']['settlements'] if v['tile']=='t-06-08')
        new=next(v for v in t7['after']['settlements'] if v['tile']=='t-06-08')
        self.assertEqual(old['id'],new['id'])
        self.assertEqual(old['level'],new['level'])

    def test_simultaneous_claim_tie_leaves_tile_unowned(self):
        w=deepcopy(self.r['turns'][1]['after'])
        w['ownership']['t-06-08']='c'
        e.refresh_visibility(self.c,w,2)
        actions=self.idle()
        actions['a']=order('expand','t-06-07',8,3);actions['c']=order('expand','t-06-07',8,3)
        after,vs=e.resolve(self.c,w,actions,2)
        self.assertNotIn('t-06-07',after['ownership'])
        self.assertEqual(sum(v['kind']=='claim_tied' for v in vs),2)

    def test_invalid_and_failed_orders_are_different(self):
        obs=e.observe(self.c,e.start(self.c),'a',0)
        a=order()
        for invalid in ({'farm':9},{'effort':True},{'order':'unlisted'},{'target':None}):
            with self.assertRaises(ValueError):e.validate({**a,**invalid},obs)
        actions=self.idle();actions['a']=order('irrigation')
        after,vs=e.resolve(self.c,e.start(self.c),actions,0)
        self.assertIn('project_deferred',[v['kind'] for v in vs])
        self.assertEqual(after['seats']['a']['projects'],[])

    def test_restart_and_tamper_detection(self):
        r=self.r;c=e.prepare(r['scenario']);prior=r['turns'][:3]
        w=e.resume(c,prior)
        for i in range(3,len(r['turns'])):
            t=e.record(c,w,r['turns'][i]['decisions'],i)
            self.assertEqual(t,r['turns'][i]);w=t['after']
        self.assertEqual(fixture()['replay_sha256'],r['replay_sha256'])
        altered=deepcopy(r);altered['turns'][4]['after']['seats']['b']['food']+=1
        altered['turns'][4]['checkpoint_sha256']=e.digest(altered['turns'][4]['after'])
        del altered['replay_sha256'];altered['replay_sha256']=e.digest(altered)
        with self.assertRaisesRegex(ValueError,'Checkpoint differs'):e.verify(altered)

    def test_model_retries_and_fallback_attribution(self):
        raw=e.scenario_state(self.c);raw.update(turns=1,drought_turns=[])
        c=e.prepare(raw);w=e.start(c);d={}
        for i,s in enumerate(e.SEATS):
            obs=e.observe(c,w,s,0);p=e.prompt(obs)
            retry={'input':p,'error':'invalid allocation'}
            if i==0:
                a=e.fallback(obs);d[s]={'source':'fallback','action':a,'attempts':[retry]}
            else:
                a=order();d[s]={'source':'model','action':a,'attempts':[retry,{'input':p,'output':json.dumps(a)}]}
        labels={s:s for s in e.SEATS}
        verified=e.make_replay(c,labels,[e.record(c,w,d,0)],'local-models')
        self.assertTrue(e.verify(verified))
        # The live journal serializes snapshots with sort_keys=True before restart.
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as dest:
            journal=Path(dest)/'checkpoint.json'
            journal.write_text(json.dumps(verified,sort_keys=True))
            restored=json.loads(journal.read_text())
            self.assertTrue(e.verify(restored))
            self.assertEqual(e.resume(c,restored['turns']),verified['turns'][-1]['after'])

        d['a']['attempts']=[]
        broken=e.make_replay(c,labels,[e.record(c,w,d,0)],'local-models')
        with self.assertRaises(ValueError):e.verify(broken)

    def test_all_supported_orders_exercised_in_fixture(self):
        actual={d['action']['order'] for t in self.r['turns'] for d in t['decisions'].values()}
        self.assertEqual(actual,set(e.ORDERS))
        ids=[x['id'] for t in self.r['turns'] for x in t['events']]
        self.assertEqual(len(ids),len(set(ids)))

if __name__=='__main__':unittest.main()
