"""Contract tests for opt-in persistent fields and abstract map groups."""
from copy import deepcopy
import json
import unittest

import engine as e
import world


class WorldTests(unittest.TestCase):
    def setUp(self):
        raw=e.scenario_state(e.load_config())
        raw.update(extended=True,turns=12,drought_turns=[5,8])
        self.c=e.prepare(raw)
        self.w=e.start(self.c)
        self.homes={s:e.tile_id(*e.HOMES[s]) for s in e.SEATS}
        self.records=[]
    
    def actions(self, directives=None):
        acts={};directives=directives or {}
        for s,o in self.w['seats'].items():
            name,target,effort=directives.get(s,('none','',0))
            free=o['workers']-effort
            farm=max(0,free-1)
            acts[s]=dict(farm=farm,wood=free-farm,effort=effort,order=name,target=target,priority=name,statement='Exercise recorded mechanics.')
        return acts

    def step(self, directives=None, overrides=None):
        a=self.actions(directives)
        for s,patch in (overrides or {}).items():a[s].update(patch)
        ds={s:{'source':'scripted','action':x,'attempts':[]} for s,x in a.items()}
        t=e.record(self.c,self.w,ds,self.w['turn'])
        self.records.append(t);self.w=t['after'];return t

    def has(self,t,kind,s=None):
        return [v for v in t['events'] if v['kind']==kind and (s is None or s==v['seat'])]

    def test_equal_initial_population_shelter_and_field_options(self):
        self.assertTrue(all((x['population'],x['shelter'],x['workers'],x['open_lodging'])==(14,16,12,2) for x in self.w['seats'].values()))
        menu=e.observe(self.c,self.w,'a',0)['targets']
        self.assertEqual(len(menu['plant']),4)
        self.assertEqual(menu['recruit'],['t-06-04'])
        self.assertFalse(menu['tend'] or menu['harvest'] or menu['move'])

    def test_fields_travel_from_seed_to_harvest_with_matched_drought(self):
        dry='t-05-04';wet='t-18-04'
        f1='field-'+dry;f2='field-'+wet
        self.step({'a':('none','',0),'b':('irrigation','',3)})
        t=self.step({'a':('plant',dry,2),'b':('plant',wet,2)})
        self.assertEqual(self.w['fields'][f1]['progress'],0)
        self.assertEqual(self.has(t,'field_planted','a')[0]['deltas'],{'timber':-1})
        # Premature harvest must be deferred and cannot create food.
        t=self.step({'a':('harvest',f1,1),'b':('tend',f2,2)})
        self.assertTrue(self.has(t,'field_deferred','a'));self.assertEqual(self.w['fields'][f1]['reserve'],0)
        self.step({'a':('tend',f1,2),'b':('tend',f2,2)})
        t=self.step({'a':('tend',f1,2),'b':('harvest',f2,1)})
        got=self.has(t,'field_harvested','b')[0]
        self.assertEqual((got['food'],got['water'],got['deltas']), (9,'irrigated',{'food':9}))
        self.assertEqual(self.w['fields'][f2]['status'],'harvested')
        self.assertEqual(e.observe(self.c,self.w,'a',5)['targets']['harvest'],[f1])
        self.step();self.step()
        t=self.step({'a':('harvest',f1,1)})
        got=self.has(t,'field_harvested','a')[0]
        self.assertEqual((got['food'],got['water'],got['deltas']), (3,'dry',{'food':3}))
        t=self.step({'a':('plant',dry,2)})
        self.assertEqual(self.w['fields'][f1]['cycles'],2)
        self.assertEqual(self.w['fields'][f1]['status'],'planted')

    def test_spring_source_draw_and_visibility(self):
        f='field-t-07-04'
        self.step({'a':('plant','t-07-04',2)})
        for _ in range(2):self.step({'a':('tend',f,2)})
        t=self.step({'a':('harvest',f,1)})
        event=self.has(t,'field_harvested','a')[0]
        self.assertEqual(event['water_source'],'spring-a')
        self.assertEqual(self.w['water_sources']['t-07-04']['drawn'],1)
        unseen=e.observe(self.c,self.w,'d',4)
        self.assertNotIn(f,unseen['fields'])
        self.assertNotIn('spring-a',unseen['water_sources'])
        self.step()
        self.assertEqual(self.w['water_sources']['t-07-04']['drawn'],0)

    def test_scarce_shared_spring_conflict_has_no_seat_order_bias(self):
        # Seed two existing ripe fields beside the same spring to exercise scarcity directly.
        for s,loc in [('a','t-07-03'),('b','t-07-05')]:
            fid='field-'+loc
            self.w['fields'][fid]={'id':fid,'seat':s,'tile':loc,'status':'tended','progress':2,'water':'stream',
                'water_source':'spring-a','reserve':0,'planted_turn':0,'last_turn':0,'cycles':1}
        e.refresh_visibility(self.c,self.w,0)
        a={'a':('harvest','field-t-07-03',1),'b':('harvest','field-t-07-05',1)}
        t=self.step(a)
        self.assertEqual(len(self.has(t,'water_draw_deferred')),2)
        self.assertEqual([x['water'] for x in self.has(t,'field_harvested')],['dry','dry'])
        self.assertEqual(self.w['water_sources']['t-07-04']['requests'],2)
        self.assertEqual(self.w['water_sources']['t-07-04']['drawn'],0)

    def test_group_recruit_train_move_guard_costs(self):
        target=self.homes['a'];gid='group-a-001'
        t=self.step({'a':('recruit',target,3)})
        self.assertEqual(self.w['seats']['a']['workers'],9)
        self.assertEqual(self.w['seats']['a']['open_lodging'],1)
        self.assertEqual(self.w['units'][gid]['status'],'training')
        self.assertEqual(self.has(t,'group_recruited','a')[0]['deltas'],{'food':-4,'timber':-3,'workers':-3})
        t=self.step({'a':('move',gid+'@t-06-05',1)})
        self.assertTrue(self.has(t,'group_deferred','a'))
        self.assertEqual(self.w['units'][gid]['tile'],target)
        self.step({'a':('train',gid,2)})
        t=self.step({'a':('train',gid,2)})
        self.assertEqual(self.w['units'][gid]['status'],'ready')
        self.assertEqual(self.has(t,'group_upkeep','a')[0]['deltas'],{'food':-1})
        self.assertIn(gid+'@t-06-05',e.observe(self.c,self.w,'a',self.w['turn'])['targets']['move'])
        t=self.step({'a':('move',gid+'@t-06-05',1)})
        move=self.has(t,'group_moved','a')[0]
        self.assertEqual((move['tile'],move['target_tile'],move['deltas']), (target,'t-06-05',{'food':-1}))
        self.assertEqual(self.w['units'][gid]['tile'],'t-06-05')
        t=self.step({'a':('move',gid+'@t-05-05',1)})
        self.assertEqual(self.has(t,'group_moved','a')[0]['deltas'],{'food':-2})
        t=self.step({'a':('guard',gid,1)})
        self.assertEqual(self.w['units'][gid]['status'],'guarding')
        self.assertNotIn(gid,e.observe(self.c,self.w,'d',self.w['turn'])['units'])
        self.assertTrue(self.has(t,'group_guarding','a'))

    def synthetic_unit(self,s,loc,status='ready'):
        gid=f'group-{s}-000'
        self.w['units'][gid]={'id':gid,'seat':s,'tile':loc,'status':status,'members':3,'progress':2,
           'provisions':4,'shortages':0,'last_turn':0,'recruited_turn':0,'housed':1}
        seat=self.w['seats'][s]
        seat['workers']-=3;seat['assigned_groups']+=3;seat['lodging_used']+=1;seat['open_lodging']-=1
        return gid

    def test_guard_blocks_and_moving_unit_can_contest_real_tile(self):
        self.w['ownership']['t-06-07']='c'
        attacker=self.synthetic_unit('a','t-06-06')
        guard=self.synthetic_unit('c','t-06-07','guarding')
        e.refresh_visibility(self.c,self.w,0)
        target=attacker+'@t-06-07'
        t=self.step({'a':('contest',target,3)})
        self.assertEqual(self.w['ownership']['t-06-07'],'c')
        self.assertTrue(self.has(t,'contest_defended','a'))
        t=self.step({'a':('contest',target,3),'c':('move',guard+'@t-06-08',1)})
        self.assertEqual(self.w['ownership']['t-06-07'],'a')
        self.assertEqual(self.has(t,'contested','a')[0]['unit'],attacker)

    def test_ceasefire_blocks_same_turn_and_expires(self):
        self.w['ownership']['t-06-07']='c'
        attacker=self.synthetic_unit('a','t-06-06')
        e.refresh_visibility(self.c,self.w,0)
        target=attacker+'@t-06-07'
        t=self.step({'a':('contest',target,3),'c':('ceasefire','a',0)})
        self.assertEqual(self.w['ownership']['t-06-07'],'c')
        self.assertEqual(self.has(t,'ceasefire','c')[0]['until'],3)
        self.assertNotIn(target,e.observe(self.c,self.w,'a',1)['targets']['contest'])
        self.step();self.step()
        self.assertIn(target,e.observe(self.c,self.w,'a',3)['targets']['contest'])
        self.step({'a':('contest',target,3)})
        self.assertEqual(self.w['ownership']['t-06-07'],'a')

    def test_shortages_disband_and_release_work_and_lodging(self):
        gid=self.synthetic_unit('a','t-05-04')
        self.w['seats']['a']['food']=0
        for turn in range(2):
            t=self.step(overrides={'a':{'farm':0,'wood':9}})
            self.assertEqual(self.has(t,'group_upkeep','a')[0]['shortfall'],1)
        self.assertNotIn(gid,self.w['units'])
        self.assertEqual(self.w['seats']['a']['workers'],12)
        self.assertEqual(self.w['seats']['a']['assigned_groups'],0)
        self.assertEqual(self.w['seats']['a']['open_lodging'],2)
        self.assertEqual(self.has(t,'group_disbanded','a')[0]['deltas'],{'workers':3})

    def test_terrain_and_order_eligibility_never_reveal_hidden_units(self):
        gid=self.synthetic_unit('a','t-09-04')
        hidden=self.synthetic_unit('d','t-17-09')
        e.refresh_visibility(self.c,self.w,0)
        a=e.observe(self.c,self.w,'a',0)
        self.assertIn(gid,a['units']);self.assertNotIn(hidden,a['units'])
        self.assertFalse(any('t-11-04' in t for t in a['targets']['move']))
        self.assertFalse(any('t-10-04' in t for t in a['targets']['contest']))
        self.assertNotIn(hidden,e.prompt(a))

    def test_full_replay_and_restart_survive_sorted_serialization(self):
        self.step({'a':('recruit',self.homes['a'],3),'b':('plant','t-16-04',2)})
        self.step({'a':('train','group-a-001',2),'b':('tend','field-t-16-04',2)})
        labels={s:s for s in e.SEATS}
        x=e.make_replay(self.c,labels,self.records,'scripted')
        data=json.loads(json.dumps(x,sort_keys=True))
        self.assertTrue(e.verify(data))
        self.assertEqual(e.resume(self.c,data['turns']),self.w)
        self.assertEqual(x['schema_version'],3)
        self.assertFalse(x['complete'])

    def start_integrated(self,**settings):
        raw=e.scenario_state(self.c);raw.update(civic=True,society=True,**settings)
        self.c=e.prepare(raw);self.w=e.start(self.c);self.records=[]

    def test_civic_reserve_and_household_feed_do_not_double_debit(self):
        self.start_integrated()
        h=self.homes['a']
        t=self.step({'a':('contribute_food',h,0)}, {'a':{'farm':0,'wood':12}})
        self.assertEqual(t['after']['seats']['a']['food'],9)
        self.assertEqual(t['after']['civic']['reserves']['a']['food'],3)
        t=self.step({'a':('reserve_meals',h,0)}, {'a':{'farm':0,'wood':12}})
        relief=self.has(t,'household_reserve_release','a')[0]
        meals=self.has(t,'meals','a')[0]
        self.assertEqual((relief['public_food'],meals['food'],meals['public_food'],meals['unfed']),(3,9,3,2))
        self.assertEqual(t['after']['civic']['reserves']['a']['food'],0)
        self.assertEqual(t['after']['seats']['a']['food'],0)
        self.assertEqual(self.has(t,'reserve_served','a'),[])
        r=e.make_replay(self.c,{s:s for s in e.SEATS},self.records,'scripted')
        self.assertTrue(e.verify(json.loads(json.dumps(r,sort_keys=True))))

    def test_soil_study_applies_only_after_completion_with_farm_labor(self):
        self.start_integrated()
        def bonus(t):
            return self.has(t,'production','a')[0]['food_from_study']
        t1=self.step({'a':('begin_study','soil_study',2)})
        t2=self.step({'a':('work_study','soil_study',2)})
        t3=self.step({'a':('work_study','soil_study',2)})
        t4=self.step()
        n=self.w['seats']['a']['workers']
        t5=self.step(overrides={'a':{'farm':0,'wood':n}})
        self.assertEqual([bonus(t) for t in (t1,t2,t3,t4,t5)],[0,0,0,2,0])
        self.assertEqual(self.has(t1,'study_started','a')[0]['deltas'],{'timber':-4})
        self.assertIn('soil_study',t3['after']['society']['a']['capabilities'])
        b=e.observe(self.c,self.w,'b',5)
        self.assertNotIn('soil_study',b['society']['capabilities'])
        self.assertNotIn('a-hearth',b['society']['cohorts'])

    def test_announced_disruption_is_current_public_evidence(self):
        edge='t-06-04@t-06-05'
        self.start_integrated(route_disruptions=[{'turn':2,'edge':edge}])
        t1=self.step();t2=self.step();t3=self.step()
        for s in e.SEATS:
            self.assertEqual(t1['observations'][s]['public_disruptions'],[])
            self.assertEqual(t2['observations'][s]['public_disruptions'],[edge])
            self.assertEqual(t3['observations'][s]['public_disruptions'],[])
        self.assertEqual(self.has(t2,'route_disruption')[0]['seat'],None)
        with self.assertRaises(ValueError):
            e.prepare({**e.scenario_state(self.c),'route_disruptions':[{'turn':2,'edge':'t-06-06@t-06-04'}]})

    def test_inventory_bookings_and_spoilage_reconcile(self):
        t=self.step({'a':('plant','t-06-05',2),'b':('recruit',self.homes['b'],3),'c':('granary','',3)})
        self.assertTrue(self.has(t,'spoilage','a'))
        self.assertTrue(self.has(t,'spoilage','b'))
        for s in e.SEATS:
            pre=t['before']['seats'][s];post=t['after']['seats'][s]
            food,timber,workers=pre['food'],pre['timber'],pre['workers']
            for v in t['events']:
                if v['seat']!=s:continue
                if v['kind']=='production':food+=v['food'];timber+=v['timber']
                if v['kind']=='meals':food-=v['food']
                if v['kind']=='overflow':food-=v['food_lost']
                if v['kind']=='project_completed':timber-=v['timber']
                d=v.get('deltas',{});food+=d.get('food',0);timber+=d.get('timber',0);workers+=d.get('workers',0)
            self.assertEqual((food,timber,workers),(post['food'],post['timber'],post['workers']))

if __name__=='__main__':unittest.main()
