from copy import deepcopy
import json
from pathlib import Path
import unittest
from tempfile import TemporaryDirectory
import match_setup

import engine
import studio_scenario

ROOT = Path(__file__).resolve().parents[1]

class StudioScenarioTests(unittest.TestCase):
    def test_normalized_input_round_trips_engine_and_editor(self):
        p = studio_scenario.starter(ROOT, 'scenario-timed-neutral.json')
        self.assertEqual(len(p['tiles']), 384)
        d = deepcopy(p['scenario'])
        d['title'] = 'Edited operating basin'
        d['drought_turns'] = [6, 37]
        target = next(t for t in p['tiles'] if t['terrain']=='forest' and t['x']==0)
        d['terrain_overrides'] = {target['id']:'plains'}
        q = studio_scenario.preview(d)
        self.assertEqual(q['scenario'], engine.scenario_state(engine.prepare(d)))
        self.assertEqual(next(t['terrain'] for t in q['tiles'] if t['id']==target['id']), 'plains')
        self.assertNotEqual(p['scenario']['drought_turns'], q['scenario']['drought_turns'])
        self.assertEqual(d['title'], q['scenario']['title'])

    def test_edited_foundings_and_rejected_inputs(self):
        p = studio_scenario.starter(ROOT, 'scenario.json')
        d = deepcopy(p['scenario'])
        d['founding_positions'] = p['foundings'].copy()
        old = p['foundings']['a']
        found = None
        for t in p['tiles']:
            if t['terrain'] != 'plains' or t['id'] == old: continue
            d['founding_positions']['a'] = t['id']
            try: found = studio_scenario.preview(d)
            except ValueError: continue
            break
        self.assertIsNotNone(found)
        self.assertNotEqual(found['foundings']['a'], old)
        d['founding_positions']['a'] = d['founding_positions']['b']
        with self.assertRaisesRegex(ValueError, 'distinct'):
            studio_scenario.preview(d)
        with self.assertRaisesRegex(ValueError, 'listed'):
            studio_scenario.starter(ROOT,'../../secret')

    def test_fork_rejects_non_recorded_parent(self):
        with self.assertRaisesRegex(ValueError,'Parent must'):
            studio_scenario.fork({'parent':[], 'turn':1, 'future':{'drought_turns':[2]}})

    def test_register_preflight_and_idempotent_write(self):
        with TemporaryDirectory() as folder:
            d = studio_scenario.starter(ROOT, 'scenario-timed-neutral.json')['scenario']
            out = studio_scenario.register(folder,d)
            self.assertEqual(studio_scenario.register(folder,d),out)
            f = Path(folder) / out['file']
            self.assertEqual(f.stat().st_mode & 0o777, 0o600)
            setup = match_setup.initial(90)
            setup['scenario'] = out['file']
            self.assertTrue(match_setup.preflight(setup,folder)['scenario_can_fit_clock'])
            f.write_text('unverified')
            with self.assertRaisesRegex(ValueError,'different contents'):
                studio_scenario.register(folder,d)

    def test_full_scope_base_matches_neutral_overlay_contract(self):
        reference = studio_scenario.starter(ROOT, 'scenario-timed-neutral.json')
        candidate = studio_scenario.starter(ROOT, 'scenario-full-scope-candidate.json')
        self.assertEqual(reference['tiles'],candidate['tiles'])
        self.assertEqual(reference['foundings'],candidate['foundings'])
        for k in ('names','founding','seed','turns','drought_turns'):
            self.assertEqual(reference['scenario'][k],candidate['scenario'][k])
        cfg = engine.prepare(candidate['scenario'])
        state = engine.start(cfg)
        for seat in engine.SEATS:
            seen=engine.observe(cfg,state,seat,0)
            for view in ('affordances','watershed','federation','civic_network','guild_placements'):
                self.assertIn(view,seen)
            self.assertFalse(seen.get('governor_inactive'))
            self.assertIn('none',engine.allowed_orders(seen))

    def test_development_base_adds_legal_features_without_overwriting_timed_reference(self):
        reference = studio_scenario.starter(ROOT, 'scenario-full-scope-candidate.json')
        candidate = studio_scenario.starter(ROOT, 'scenario-full-scope-development.json')
        self.assertEqual(reference['foundings'],candidate['foundings'])
        self.assertEqual(reference['tiles'],candidate['tiles'])
        self.assertNotIn('government_forms',reference['scenario'])
        self.assertNotIn('rerouting',reference['scenario']['transport'])
        self.assertTrue(candidate['scenario']['government_forms'])
        self.assertNotIn('barter_collateral',reference['scenario'])
        self.assertEqual(candidate['scenario']['barter_collateral'],1)
        self.assertNotIn('service_continuity',reference['scenario'])
        self.assertTrue(candidate['scenario']['service_continuity'])
        without_recovery = dict(candidate['scenario'], recovery=False)
        with self.assertRaisesRegex(ValueError, 'service_continuity requires'):
            engine.prepare(without_recovery)
        self.assertEqual(candidate['scenario']['ecology_authority'],'equal_charts')
        self.assertTrue(candidate['scenario']['transport']['rerouting'])
        cfg=engine.prepare(candidate['scenario'])
        start=engine.start(cfg)
        for seat in engine.SEATS:
            obs=engine.observe(cfg,start,seat,0)
            self.assertIn('government_forms',obs)
            self.assertIn('barter_collateral',obs)
            self.assertIn('service_continuity',obs)
            self.assertEqual(len(obs['targets']['water_priority']),1)
            self.assertIn('reroute_freight',obs['targets'])
            self.assertEqual(obs['targets']['reroute_freight'],[])

    def test_drought_schedule_is_deterministic_and_excludes_existing_dates(self):
        d = studio_scenario.starter(ROOT, 'scenario-timed-neutral.json')['scenario']
        old = set(d['drought_turns'])
        raw = dict(scenario=d, first=1, last=16, count=4, seed=511, merge=True)
        x = studio_scenario.schedule_droughts(raw)
        self.assertEqual(x,studio_scenario.schedule_droughts(deepcopy(raw)))
        days=set(x['generated_droughts'])
        self.assertEqual(len(days),4)
        self.assertFalse(days & old)
        self.assertEqual(set(x['scenario']['drought_turns']),days|old)
        self.assertEqual(set(d['drought_turns']),old)
        with self.assertRaisesRegex(ValueError, 'Not enough'):
            studio_scenario.schedule_droughts(dict(raw,first=3,last=3,count=1))


class FrozenServiceReplayCompatibility(unittest.TestCase):
    def test_service_costs_do_not_require_the_new_staged_works_opt_in(self):
        import engine
        import json
        path=engine.ROOT/'replays'/'scripted-service-continuity.json'
        replay=json.loads(path.read_text())
        self.assertEqual(replay['replay_sha256'],'16a8d5f29ef78f96a2b482e51e751b5cf59fe8d3a5f41fb815561c898139e98f')
        self.assertNotIn('service_works',replay['scenario'])
        self.assertTrue(engine.verify(replay))


class PortableFutureOnlyPlan(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.parent=json.loads((ROOT/'replays'/'scripted-service-continuity.json').read_text())
        cls.other=json.loads((ROOT/'replays'/'scripted-watershed-rights.json').read_text())

    def test_authored_parent_plan_restores_exact_prefix_and_cannot_be_registered_fresh(self):
        original=engine.digest(self.parent)
        p=studio_scenario.fork(dict(parent=self.parent,turn=12,future={'drought_turns':[20,22]}))
        self.assertEqual(p['inherited_rounds'],12)
        self.assertIn('Authored analysis only',p['continuation'])
        self.assertEqual(p['lineage']['parent_checkpoint'],self.parent['turns'][11]['checkpoint_sha256'])
        self.assertEqual(original,engine.digest(self.parent))
        self.assertEqual(p,studio_scenario.fork(dict(parent=self.parent,plan=json.loads(json.dumps(p['fork_plan'])))))
        self.assertEqual(set(p['fork_plan']),{'schema','turn','future','lineage','scenario_sha256','plan_sha256'})
        self.assertNotIn('Authored fixture',json.dumps(p['fork_plan']))
        with TemporaryDirectory() as folder:
            with self.assertRaisesRegex(ValueError,'cannot launch as a fresh match'):
                studio_scenario.register(folder,p['scenario'])
        with self.assertRaisesRegex(ValueError,'recorded model parent'):
            import branching
            branching.branch(self.parent,12,future={'drought_turns':[20]})

    def test_stale_or_changed_plan_and_new_dates_at_or_before_checkpoint_fail(self):
        p=studio_scenario.fork(dict(parent=self.parent,turn=12,future={'drought_turns':[20,22]}))['fork_plan']
        with self.assertRaisesRegex(ValueError,'original exact parent replay'):
            studio_scenario.fork(dict(parent=self.other,plan=p))
        edited=deepcopy(p);edited['future']['drought_turns']=[21,22]
        with self.assertRaisesRegex(ValueError,'Invalid or changed'):
            studio_scenario.fork(dict(parent=self.parent,plan=edited))
        edited=deepcopy(p);edited['lineage']['parent_checkpoint']='0'*64
        edited['plan_sha256']=engine.digest({k:v for k,v in edited.items() if k!='plan_sha256'})
        with self.assertRaisesRegex(ValueError,'same checkpoint or scenario'):
            studio_scenario.fork(dict(parent=self.parent,plan=edited))
        with self.assertRaisesRegex(ValueError,'strictly after'):
            studio_scenario.fork(dict(parent=self.parent,turn=12,future={'drought_turns':[11,20]}))

    def test_reopened_plan_changes_only_actual_future_production_under_fixed_authored_choices(self):
        # Use the authored replay's genuine policy, not fabricated before/after state.
        create=studio_scenario.fork(dict(parent=self.parent,turn=12,future={'drought_turns':[20,22]}))
        saved=studio_scenario.fork(dict(parent=self.parent,plan=create['fork_plan']))
        cfg=engine.prepare(saved['scenario'])
        prefix=self.parent['turns'][:12]
        w=engine.resume(cfg,prefix);new=prefix.copy()
        for reference in self.parent['turns'][12:]:
            r=engine.record(cfg,w,reference['decisions'],reference['turn']-1)
            new.append(r);w=r['after']
        replay=engine.make_replay(cfg,{s:'Authored fixed choices' for s in engine.SEATS},new,'scripted')
        self.assertTrue(engine.verify(replay))
        self.assertEqual(replay['turns'][:19],self.parent['turns'][:19])
        def ordinary_food(row):
            return sum(e['food'] for e in row['events'] if e['kind']=='production')
        self.assertLess(ordinary_food(replay['turns'][19]),ordinary_food(self.parent['turns'][19]))
        self.assertTrue(self.parent['complete'])
        self.assertEqual(self.parent['replay_sha256'],'16a8d5f29ef78f96a2b482e51e751b5cf59fe8d3a5f41fb815561c898139e98f')
