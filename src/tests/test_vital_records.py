from copy import deepcopy
import unittest

import generations
import vital_records as v


class VitalRecordsTest(unittest.TestCase):
    def setUp(self):
        w={'turn':0,'seats':{s:{'population':14,'workers':12,'shelter':16,'food':8,
                               'assigned_groups':0,'lodging_used':0,'open_lodging':2} for s in 'ab'},
           'settlements':[{'id':'home-'+s,'seat':s,'tile':'t-'+s+'-home','population':14} for s in 'ab'],
           'society':{s:{'capabilities':[],'cohorts':{s+'-'+g:{'population':7,'worker_base':6,
                               'shelter':8,'fed':7,'missing':0} for g in ('hearth','river')}} for s in 'ab'}}
        self.w=v.initialize(generations.initialize(w))
        self.ev=[]

    def emit(self,k,s,txt,**kw):self.ev.append((k,s,kw))

    def run_seat(self,w,s,t):
        w['turn']=t
        generations.reconcile(w,s,t,self.emit)
        v.advance(w,s,t,self.emit)

    def test_births_distinguished_from_migration_and_will_age(self):
        w=self.w;a=w['generations']['a'];st=w['seats']['a']
        for t in range(1,6):self.run_seat(w,'a',t)
        born=[q for q in a['residents'].values() if q['entered_from']=='born-in-map']
        self.assertEqual(len(born),1)
        self.assertEqual(a['entries'],0)
        self.assertEqual(st['population'],len(a['residents']))
        self.assertEqual(st['open_lodging'],1)
        self.assertEqual(w['settlements'][0]['population'],15)
        pid=born[0]['id']; st['food']=0 # keep next cohort unchanged
        for t in range(6,14):self.run_seat(w,'a',t)
        self.assertEqual(generations.age_group(a['residents'][pid],13),'adult')
        self.assertTrue(any(k=='resident_aged' and x.get('resident')==pid for k,s,x in self.ev))
        with self.assertRaisesRegex(ValueError,'already reconciled'):
            v.advance(w,'a',13,self.emit)

    def test_scarcity_and_actual_shelter_suppress_birth_under_matched_years(self):
        nourished=deepcopy(self.w);scarce=deepcopy(self.w);full=deepcopy(self.w)
        full['seats']['a']['lodging_used']=2
        for t in range(1,10):
            for c in scarce['society']['a']['cohorts'].values():c.update(fed=6,missing=1)
            for w in (nourished,scarce,full):self.run_seat(w,'a',t)
        counts=[w['vital_records']['a']['births'] for w in (nourished,scarce,full)]
        self.assertEqual(counts,[2,0,0])
        self.assertEqual([w['seats']['a']['population'] for w in (nourished,scarce,full)],[16,14,14])

    def test_lifespan_exit_removes_exact_resident_and_colony_location_once(self):
        a=self.w['generations']['a'];st=self.w['seats']['a']
        loc={'id':'post-one','seat':'a','tile':'t-01-01','cohort':'a-river','population':3,'shelter':4}
        self.w['settlement_development']={'colonies':{'post-one':loc}}
        self.w['settlements'].append({**loc})
        self.w['settlements'][0]['population']=11
        self.w['society']['a']['cohorts']['a-river']['shelter']+=4
        st['shelter']+=4
        generations.reconcile(self.w,'a',2,self.emit)
        p=next(q for q in a['residents'].values() if q['place']=='post-one')
        p['birth_index']=-52
        st.update(assigned_groups=3,lodging_used=1,workers=9,food=0)
        self.run_seat(self.w,'a',4)
        self.assertEqual(a['exits'],0)
        self.assertEqual(self.w['vital_records']['a']['lifespan_ends'],1)
        self.assertNotIn(p['id'],a['residents'])
        self.assertEqual((loc['population'],st['population']),(2,13))
        self.assertEqual(st['assigned_groups'],3)
        self.assertEqual(st['open_lodging'],6)
        x=[kw for k,s,kw in self.ev if k=='vital_lifespan_ended']
        self.assertEqual(x,[dict(where='t-01-01',cohort='a-river',resident=p['id'],location='post-one',
                                 private_to=['a'],deltas={'population':-1})])
        self.run_seat(self.w,'a',5)
        self.assertEqual(self.w['vital_records']['a']['lifespan_ends'],1)

    def test_long_held_out_turn_window_deterministic_counts_and_no_visibility_leak(self):
        init=deepcopy(self.w)
        def replay(w):
            for t in range(1,65):
                self.run_seat(w,'a',t)
                self.assertEqual(w['seats']['a']['population'],len(w['generations']['a']['residents']))
                self.assertGreaterEqual(w['seats']['a']['workers'],0)
            return w
        a=replay(self.w);b=replay(init)
        self.assertEqual(a,b)
        self.assertGreater(a['vital_records']['a']['lifespan_ends'],1)
        self.assertTrue(set(v.observation(a,'b',{})['vital_records']['cohorts'])=={'b-hearth','b-river'})
