"""Research-QA guardrail tests. Synthetic fixtures never earn actual evidence."""
import copy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from release_acceptance_study import analyze, immutable_hash, study_check


def local(i):
    return {'mode':'local','provider':'llama.cpp','id':f'test-{i}','weights_sha256':str(i)*64}


def fake_design():
    common={'live_mode':'timed-models','schedule':{'policy':'automatic','preset_minutes':60},
            'scenario_sha256':'original seed and map','seat_budgets':{'a':45},'charted_neighbor_seats':[['a','c'],['b','d']]}
    return [{'common':copy.deepcopy(common),'replay_sha256':n,'sealed_status':'ended',
             'clock_evidence':'studio-real-clock','active_elapsed_ns':3600000000000,
             'seats':{s:{'identity':local(i),'denominators':{'accepted_automatic_model':2}}
                      for s,i in zip('abcd',rot)}} for n,rot in enumerate(((1,2,3,4),(2,1,4,3),(3,4,2,1),(4,3,1,2)))]


class TestResearchAcceptanceStudies(unittest.TestCase):
    def test_synthetic_structural_design_pass_and_order(self):
        data=fake_design()
        proof=study_check(data)
        self.assertEqual(proof['rotation_design'],['ABCD','BADC','CDBA','DCAB'])
        self.assertTrue(proof['each_identity_once_per_seat'])
        self.assertFalse(proof['charter_pair_exposure_balanced'])
        self.assertEqual(proof['founding_public_chart_model_pair_counts'],{'AB':0,'AC':2,'AD':2,'BC':2,'BD':2,'CD':0})
        data[1],data[2]=data[2],data[1]
        with self.assertRaisesRegex(ValueError,'rotation BADC'):
            study_check(data)

    def test_aliases_of_same_local_weights_arent_model_identities(self):
        data=fake_design()
        data[0]['seats']['b']['identity']['weights_sha256']=local(1)['weights_sha256']
        with self.assertRaisesRegex(ValueError,'Four distinct'):
            study_check(data)

    def test_changed_conditions_or_clock_cannot_merge(self):
        data=fake_design();data[1]['common']['seat_budgets']['a']=46
        with self.assertRaisesRegex(ValueError,'mismatch'):study_check(data)
        data=fake_design();data[2]['active_elapsed_ns']-=123
        with self.assertRaisesRegex(ValueError,'full active Studio timing'):study_check(data)

    def test_authored_modes_never_earn_model_choice_credit(self):
        # Tiny replay intentionally mixes fixture sources to exercise accounting,
        # not a canonical engine settlement, not a source-verification claim.
        o={'targets':{'expand':['tile-test']},'offers':[]}
        obs={s:{**o,'seat':s} for s in 'abcd'}
        obs['b']['offers']=[{'id':'offer-1','from':'a','to':'b'}]
        obs['d']['governor_inactive']=True
        labor={'order':'expand','target':'tile-test','farm':8,'wood':2,'effort':2}
        after={'seats':{s:{'food':1} for s in 'abcd'}}
        r={'mode':'timed-models','initial':after,'scenario':{},'scenario_sha256':'placeholder',
           'runtime':{'timed':{'schedule':{'policy':'automatic'}}},
           'turns':[{'turn':1,'after':after,'observations':obs,
                     'decisions':{s:{'source':source,'clock_status':status,'action':labor,'attempts':[]}
                                  for s,source,status in [('a','model','accepted'),('b','fallback','deadline_missed'),
                                  ('c','scripted','not-timed'),('d','inactive','eliminated')]},
                     'events':[{'kind':'expanded','seat':'a'},{'kind':'expanded','seat':'b'},
                               {'kind':'cargo_delivered','seat':'b','target_seat':'a'}]}]}
        r['replay_sha256']=immutable_hash(r)
        with TemporaryDirectory() as d:
            f=Path(d)/'fixture.json';f.write_text(json.dumps(r))
            out=analyze(f)
        a,b,c,d=(out['seats'][s] for s in 'abcd')
        self.assertEqual(a['accepted_given_menu_rate']['expand'],1)
        self.assertEqual(b['exposed_choices']['expand'],1)
        self.assertFalse(b['selected_orders'])
        self.assertFalse(c['selected_orders'])
        self.assertFalse(d['exposed_choices'])
        self.assertEqual(b['received_unique_offer_ids']['barter'],1)
        self.assertEqual(out['all_resolved_events']['expanded'],2)
        self.assertEqual(b['resolved_events_by_event_owner']['cargo_delivered'],1)
        self.assertEqual(a['resolved_events_as_counterparty']['cargo_delivered'],1)


if __name__=='__main__':
    unittest.main()
