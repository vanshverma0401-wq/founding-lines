import json
import unittest
from unittest.mock import patch

import ecology
import engine
from study_opening_fairness import HOLDOUT_SEED,audit,ordered_grammar

ROOT=engine.ROOT


class StudyOpening(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.legacy=json.loads((ROOT/'scenario-full-scope-candidate.json').read_text())
        cls.study=json.loads((ROOT/'scenario-study-fair-start.json').read_text())

    def test_study_opts_in_without_rewriting_candidate_or_default(self):
        self.assertEqual(set(self.study)-set(self.legacy),{'ecology_authority','ecology_shocks','study_target_order'})
        self.assertEqual({k for k,v in self.legacy.items() if self.study[k]!=v},{'title'})
        self.assertNotIn('shock_profile',engine.start(engine.prepare(self.legacy))['ecology'])
        self.assertEqual(HOLDOUT_SEED,358578464)
        a=audit(self.legacy)
        self.assertEqual([v['legal_target_count'] for v in a['seats'].values()],[94,94,93,93])
        self.assertTrue(a['seats']['d']['service_shock_round_1'])
        self.assertFalse(a['common_service_shock_timing'])

    def test_exact_relabel_and_matched_dispatch_for_both_seeds(self):
        for seed,count,shocks in [(448931,94,[8,72,80,88]),(HOLDOUT_SEED,93,[33,42,92])]:
            with self.subTest(seed=seed):
                a=audit({**self.study,'seed':seed})
                self.assertTrue(a['study_founding_rules_mirror'])
                self.assertTrue(a['common_service_shock_timing'])
                self.assertTrue(a['opening_ordered_targets_and_decoder_match'])
                for s in 'abcd':
                    self.assertFalse(any(a['opening_order_audit'][s].values()))
                    self.assertFalse(any(a['same_action_round_2_order_audit'][s].values()))
                    self.assertFalse(any(a['same_offer_round_3_order_audit'][s].values()))
                    self.assertEqual(a['same_offer_round_3_accept_choices'][s],2)
                rank=a['drought_first_draw_if_both_request_in_share_mode']['ac']
                self.assertEqual((len(rank['a']),len(rank['c'])),(6,5) if seed==448931 else (5,6))
                self.assertEqual(a['paired_authored_dispatch']['eta_rounds_absolute'],[16,16])
                for s,v in a['seats'].items():
                    self.assertEqual(v['target_disagreements_after_relabel'],{})
                    self.assertEqual(v['legal_target_count'],count)
                    self.assertEqual(a['service_shock_rounds_by_seat'][s],shocks)
                    self.assertEqual(v['water_priority_targets'],['basin-ac' if s in 'ac' else 'basin-bd'])
                    self.assertEqual(sum(v['charter_route'][1]),14)
                    self.assertEqual(v['parseable_choices']['none'],1)

    def test_equal_counts_do_not_mask_a_different_legal_target(self):
        original=engine.observe
        def divergent(config,w,s,i):
            o=original(config,w,s,i)
            if s=='c' and i==0:
                o['targets']['expand'][0]='t-00-00'
            return o
        with patch('engine.observe',side_effect=divergent):
            a=audit(self.study)
        self.assertEqual({v['legal_target_count'] for v in a['seats'].values()},{94})
        self.assertFalse(a['study_founding_rules_mirror'])
        self.assertIn('expand',a['seats']['c']['target_disagreements_after_relabel'])

    def test_order_profile_does_not_add_or_remove_any_parser_or_decoder_target(self):
        old={k:v for k,v in self.study.items() if k!='study_target_order'}
        c0=engine.prepare(old);c1=engine.prepare(self.study);reordered={}
        for s in 'abcd':
            o=engine.observe(c0,engine.start(c0),s,0)
            v=engine.observe(c1,engine.start(c1),s,0)
            self.assertEqual({k:set(x) for k,x in o['targets'].items()},{k:set(x) for k,x in v['targets'].items()})
            self.assertEqual({k:set(x) for k,x in ordered_grammar(o).items()},
                             {k:set(x) for k,x in ordered_grammar(v).items()})
            reordered[s]=ordered_grammar(o)['expand']!=ordered_grammar(v)['expand']
        # Seat a is the unflipped anchor of study_order.relative_order; b, c and d are mirrored onto it.
        self.assertEqual(reordered,{'a':False,'b':True,'c':True,'d':True})

    def test_equal_sets_do_not_mask_a_different_presentation_order(self):
        original=engine.observe
        def reversed_order(config,w,s,i):
            o=original(config,w,s,i)
            if s=='c' and i==0:o['targets']['expand'].reverse()
            return o
        with patch('engine.observe',side_effect=reversed_order):
            a=audit(self.study)
        self.assertTrue(a['study_founding_rules_mirror'])
        self.assertFalse(a['opening_ordered_targets_and_decoder_match'])
        self.assertIn('expand',a['opening_order_audit']['c']['native_grammar_order_differences'])

    def test_application_and_disclosure_share_exact_exogenous_marker(self):
        c=engine.prepare(self.study);w=engine.start(c);records=[]
        for i in range(8):
            obs={s:engine.observe(c,w,s,i) for s in engine.SEATS}
            self.assertEqual({x['ecology']['fictional_service_shock'] for x in obs.values()},{i==7})
            self.assertIn('Seeded service shocks are shared',engine.prompt(obs['a']))
            ds={s:dict(source='scripted',attempts=[],action=dict(order='none',target='',effort=0,wood=0,
                    farm=obs[s]['own']['workers'],priority='Authored parity fixture',statement='Not a model run.'))
                for s in engine.SEATS}
            t=engine.record(c,w,ds,i);records.append(t);w=t['after']
        hits=[x for x in t['events'] if x['kind']=='public_service_strain' and x.get('service_shock')]
        self.assertEqual({x['seat'] for x in hits},set(engine.SEATS))
        replay=engine.make_replay(c,{s:'Authored fixture' for s in engine.SEATS},records,'scripted')
        self.assertTrue(engine.verify(replay))
        self.assertEqual(engine.resume(c,json.loads(json.dumps(records,sort_keys=True))),w)

    def test_common_mode_schema(self):
        for x in (2,True,'random'):
            with self.assertRaisesRegex(ValueError,'common_seeded'):
                engine.prepare({**self.study,'ecology_shocks':x})
        with self.assertRaisesRegex(ValueError,'ecology enabled'):
            engine.prepare({**self.study,'ecology':False})
        self.assertEqual(ecology.service_shock({'seed':448931},'d',1),True)


if __name__=='__main__':unittest.main()
