"""Check coupled effects in actual Studio-authored diverse held-out scenario traces."""
from collections import Counter
from copy import deepcopy
import unittest

import compound_release_fixture as f
import completion_contract_audit as audit
import engine as e


def event(row,kind,seat=None):
    return [x for x in row['events'] if x['kind']==kind and (seat is None or x['seat']==seat)]


class CompoundIntegration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.r={(n,k):f.run(n,k) for n in f.SEEDS for k in f.CASES}

    def test_shared_right_changes_actual_matched_downstream_harvest(self):
        for n in f.SEEDS:
            shared=self.r[n,'toll']; upstream=self.r[n,'priority']
            self.assertEqual(shared['scenario'],upstream['scenario'])
            a,b=(r['turns'][2] for r in (shared,upstream))
            self.assertEqual(a['decisions'],b['decisions'])
            self.assertEqual([x['food'] for x in event(a,'field_harvested')],[9,5])
            self.assertEqual([x['food'] for x in event(b,'field_harvested')],[11,3])
            for r in (a,b):
                band=r['after']['ecology']['basins']['basin-ac']
                self.assertEqual((band['capacity'],band['drawn']),(1,1))
                self.assertEqual(sum(x['food_bonus'] for x in event(r,'watershed_harvest')),2)
            self.assertEqual(f.summary(upstream)['terminal_unfed_c']-f.summary(shared)['terminal_unfed_c'],2)

    def test_failed_revenue_and_inequitable_food_access_match_actual_same_goods(self):
        for n in f.SEEDS:
            runs=[self.r[n,k] for k in ('relief','toll','closure','compound')]
            s=[f.summary(x) for x in runs]
            self.assertEqual([x['arrival_unmet_c'] for x in s],[3,6,9,9])
            self.assertEqual([x['arrival_regional_treasury_c'] for x in s],[0,3,0,0])
            self.assertEqual([x['arrival_customs_count'] for x in s],[0,1,0,0])
            for r in runs:
                f0=event(r['turns'][4],'cargo_dispatched')[0]
                self.assertEqual((f0['food_reserved'],f0['timber_reserved'],f0['eta_turn']),(6,3,19))
                q=r['turns'][4]['after']['civic']['cargo'][f.OFFER]
                self.assertEqual(q['status'],'traveling')
                self.assertEqual((q['food'],q['timber']),(6,3))
            for r in runs[2:]:
                X=event(r['turns'][5],'cargo_failed')[0]
                self.assertEqual((X['food_returned'],X['timber_returned']),(6,3))
                self.assertFalse(any(event(day,'cargo_delivered') for day in r['turns']))

    def test_credit_price_communications_and_regional_control_remain_distinct(self):
        for n in f.SEEDS:
            some=self.r[n,'compound'];control=self.r[n,'toll']
            day=some['turns'][5]
            kinds={x['kind'] for x in day['events']}
            self.assertTrue({'price_level_changed','credit_freeze','route_disruption','cargo_failed'}<=kinds)
            self.assertEqual(day['observations']['c']['targets']['credit_borrow'],[])
            self.assertTrue(day['observations']['c']['finance']['credit_frozen'])
            for s,k in (('b','market_ask'),('d','market_bid')):
                self.assertNotIn('fuel@2',day['observations'][s]['targets'][k])
                self.assertFalse(event(day,'market_posted',s))
            self.assertEqual(event(some['turns'][6],'market_filled')[0]['transaction']['price'],5)
            self.assertEqual(some['turns'][-1]['after']['finance']['loans']['loan-008-b']['status'],'repaid')
            for r,q in zip(some['turns'],control['turns']):
                for s in ('b','d'):
                    self.assertEqual(r['after']['seats'][s],q['after']['seats'][s])
                self.assertEqual(r['after']['market'],q['after']['market'])
                self.assertEqual(r['after']['finance'],q['after']['finance'])

    def test_stress_households_displays_actual_food_and_variety_and_never_mints_residents(self):
        for (n,key),r in self.r.items():
            self.assertTrue(event(r['turns'][7],'variety_distributed','c'))
            self.assertTrue(event(r['turns'][7],'household_reserve_release','c'))
            self.assertTrue(event(r['turns'][13],'development_serviced','a'))
            for row in r['turns']:
                counts=Counter()
                for x in row['events']:
                    term=x.get('deltas',{}).get('population',0)
                    counts[x['seat']]+=term
                after=row['after']; before=row['before']
                for s,st in after['seats'].items():
                    cohorts=after['society'][s]['cohorts']
                    self.assertEqual(st['population'],sum(x['population'] for x in cohorts.values()))
                    self.assertEqual(st['population'],len(after['generations'][s]['residents']))
                    self.assertEqual(st['population']-before['seats'][s]['population'],counts[s])
                    self.assertEqual(st['shelter']-st['population']-st['lodging_used'],st['open_lodging'])
                    self.assertGreaterEqual(st['food'],0); self.assertGreaterEqual(st['timber'],0)
                    self.assertTrue(all(0<=q['variety']<=q['served_meals'] for q in after['welfare'][s]['cohorts'].values()))
            self.assertTrue(any(event(day,'vital_lifespan_ended','c') for day in r['turns']))
            self.assertEqual(after['vital_records']['c']['births'],0)

    def test_restart_at_intersecting_contract_and_health_shocks(self):
        for n in f.SEEDS:
            for k in ('compound','relief'):
                r=self.r[n,k];c=e.prepare(r['scenario'])
                subset=r['turns'][:5]
                self.assertEqual(e.resume(c,subset),subset[-1]['after'])
                self.assertTrue(e.verify(r))
                self.assertEqual(e.resume(c,r['turns']),r['turns'][-1]['after'])

    def test_independent_auditor_does_not_combine_treasury_and_meal_reserve(self):
        r=self.r[f.SEEDS[0],'toll']; row=r['turns'][18]; c=e.prepare(r['scenario'])
        audit.check_inventory(row,e.SEATS,c['rules'])
        audit.check_extension_transitions(row)
        substitute=deepcopy(row)
        substitute['after']['revenue']['local']['c']['treasury']['food']-=1
        substitute['after']['civic']['reserves']['c']['food']+=1
        with self.assertRaisesRegex(ValueError,'separate public stock'):
            audit.check_inventory(substitute,e.SEATS,c['rules'])
        substitute['after']['civic']['reserves']['c']['food']-=1
        with self.assertRaisesRegex(ValueError,'local public revenue balance'):
            audit.check_extension_transitions(substitute)
        forged=deepcopy(row); receipt=event(forged,'customs_assessed','c')[0]
        receipt['deltas']['public_food']+=1
        with self.assertRaisesRegex(ValueError,'mismatched treasury'):
            audit.check_inventory(forged,e.SEATS,c['rules'])
