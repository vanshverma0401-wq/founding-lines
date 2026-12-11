from collections import Counter
import unittest

import engine as e
import household_stress_fixture as f


def events(row,k,s=None):
    return [x for x in row['events'] if x['kind']==k and (s is None or x['seat']==s)]


class HouseholdStress(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.r={(n,k):f.run(n,k) for n in f.SEEDS for k in f.CASES}

    def test_all_conditions_have_captured_eligibility_and_both_consents(self):
        expected=f.REQUEST+'@c-hearth'
        for r in self.r.values():
            pres=r['turns'][3]
            self.assertIn(f.MIGRANT+'@c',pres['observations']['a']['targets']['propose_migration'])
            consent=r['turns'][6]
            self.assertIn(expected,consent['observations']['c']['targets']['accept_migration'])
            self.assertEqual(consent['after']['migration']['requests'][f.REQUEST]['due_turn'],8)
            self.assertEqual(consent['after']['migration']['requests'][f.REQUEST]['status'],'scheduled')
            self.assertNotIn(f.REQUEST,consent['observations']['b']['migration']['requests'])
            self.assertEqual(events(pres,'migration_proposed')[0]['deltas'],{'timber':-1})

    def test_distinct_household_pressure_and_post_consent_housing_failure(self):
        for seed in f.SEEDS:
            stable,shock,reserves,crowded=[f.summarize(self.r[seed,k]) for k in f.CASES]
            self.assertEqual([x['arrival_status'] for x in (stable,shock,reserves,crowded)],
                             ['completed','failed','failed','failed'])
            self.assertEqual([x['arrival_unfed'] for x in (stable,shock,reserves,crowded)],[0,2,0,0])
            self.assertEqual(shock['failure_codes'],['household_meals_unmet','private_arrival_stock'])
            self.assertEqual(reserves['failure_codes'],['private_arrival_stock'])
            self.assertEqual(crowded['failure_codes'],['home_shelter_full','cohort_shelter_full'])
            self.assertEqual((reserves['arrival_public_meals'],reserves['arrival_public_reserve']),(2,1))
            self.assertEqual((shock['arrival_open_shelter'],reserves['arrival_open_shelter']),(1,1))
            self.assertGreaterEqual(crowded['arrival_food_left'],2)
            self.assertEqual(stable['arrival_fee'],2)
            self.assertEqual(reserves['arrival_welfare_strain'],stable['arrival_welfare_strain'])
            self.assertEqual(shock['arrival_welfare_strain'],{'c-hearth':6,'c-river':6})
            self.assertTrue(events(self.r[seed,'crowded']['turns'][7],'vital_birth','c'))

    def test_failure_is_attributed_once_with_custody_and_private_reasons(self):
        for (seed,k),r in self.r.items():
            row=r['turns'][7];q=row['after']['migration']['requests'][f.REQUEST]
            failures=[z for t in r['turns'] for z in events(t,'migration_failed')]
            if k=='stable':
                self.assertFalse(failures)
                ev=events(row,'migration_arrived','c')[0]
                self.assertEqual(ev['deltas'],{'population':1,'workers':1,'food':-2})
                self.assertEqual(events(row,'migration_departed','a')[0]['deltas'],{'population':-1,'workers':-1})
                self.assertEqual(row['after']['generations']['c']['residents'][f.MIGRANT]['origin_seat'],'a')
            else:
                self.assertEqual(len(failures),1)
                self.assertEqual(failures[0]['deltas'],{'timber':1})
                self.assertEqual(failures[0]['private_to'],['a','c'])
                self.assertEqual(failures[0]['failure_codes'],q['failure_codes'])
                self.assertNotIn(f.MIGRANT,row['after']['generations']['c']['residents'])
                self.assertIn(f.MIGRANT,row['after']['generations']['a']['residents'])
            self.assertEqual(q['timber_escrow'],0)
            self.assertTrue(events(r['turns'][10],'variety_distributed','c'))

    def test_61_turn_age_population_workers_and_housing_reconcile(self):
        for (n,k),r in self.r.items():
            spans=[]
            for row in r['turns']:
                after,before=row['after'],row['before']
                d=Counter();jobs=Counter();housing=Counter()
                for z in row['events']:
                    changes=z.get('deltas',{})
                    d[z['seat']]+=changes.get('population',0)
                    jobs[z['seat']]+=changes.get('workers',0)
                    housing[z['seat']]+=changes.get('shelter',0)
                    if z.get('resident')==f.MIGRANT and z['kind']=='vital_lifespan_ended':
                        spans.append((row['turn'],z['seat']))
                for s,div in after['seats'].items():
                    self.assertEqual(len(after['generations'][s]['residents']),div['population'])
                    self.assertEqual(sum(g['population'] for g in after['society'][s]['cohorts'].values()),div['population'])
                    p=before['seats'][s]
                    self.assertEqual(div['population']-p['population'],d[s])
                    self.assertEqual(div['workers']-p['workers'],jobs[s])
                    self.assertEqual(div['shelter']-p['shelter'],housing[s])
                    self.assertEqual(div['shelter']-div['population']-div['lodging_used'],div['open_lodging'])
                    self.assertGreaterEqual(div['open_lodging'],0)
                self.assertEqual(len({pid for s in e.SEATS for pid in after['generations'][s]['residents']}),
                                 sum(x['population'] for x in after['seats'].values()))
            self.assertEqual(spans,[(51,'c' if k=='stable' else 'a')])

    def test_restart_after_active_consent_before_harvest_resolution(self):
        for n in f.SEEDS:
            for k in ('stable','shock','reserves','crowded'):
                r=self.r[n,k];c=e.prepare(r['scenario'])
                w=e.resume(c,r['turns'][:7])
                self.assertEqual(w['migration']['requests'][f.REQUEST]['status'],'scheduled')
                row=e.record(c,w,r['turns'][7]['decisions'],7)
                self.assertEqual(row,r['turns'][7])
