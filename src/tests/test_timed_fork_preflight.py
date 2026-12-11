from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
import engine
from match_clock import S, Schedule
from timed_match import Runner
from timed_fork_preflight import preflight


class LocalFakeClock:
    def __init__(self):self.seconds=0
    def sample(self):return {'mono':self.seconds*S,'wall':(100+self.seconds)*S,'boot':'test-boot'}


def make_parent(root):
    clock=LocalFakeClock()
    c=engine.load_config()
    seats={s:{'mode':'manual','provider':'test','model':s} for s in engine.SEATS}
    schedule=Schedule(30*S,10*S,2*S,'strict-manual')
    r=Runner(root,c,schedule,seats,{'sources':{'rules.py':'old-pin'}},{},clock,testing=True)
    for stamp in (0,8,10,18,20,28,30):
        clock.seconds=stamp;r.tick()
    return r.export()


class TimedForkProofTest(TestCase):
    @classmethod
    def setUpClass(cls):
        with TemporaryDirectory() as root:cls.parent=make_parent(Path(root))

    def plan(self,parent=None,future=None,schedule=None):
        return preflight(parent or self.parent,2,{'drought_turns':[4]} if future is None else future,
                         schedule or Schedule(30*S,10*S,2*S,'strict-manual'),
                         current_sources={'rules.py':'new-pin'})

    def test_verified_prefix_separate_from_any_later_clock(self):
        q=self.plan()
        self.assertEqual(q['parent_history']['inherited_rounds'],2)
        self.assertEqual(q['future_clock_plan']['first_world_turn'],3)
        self.assertEqual(q['future_clock_plan']['new_committed_rounds'],0)
        self.assertEqual(q['parent_rule_source_comparison']['changed_or_missing'],['rules.py'])
        self.assertFalse(q['launcher_implemented'])
        self.assertIsNone(q['child_clock_receipt'])
        self.assertNotIn('active_elapsed_ns',q['future_clock_plan'])
        self.assertEqual(q['candidate_scenario']['drought_turns'],[4])
        self.assertEqual(q['parent_history']['checkpoint_sha256'],self.parent['turns'][1]['checkpoint_sha256'])

    def test_tampered_parent_ledger_ignored_neither_as_history_nor_clock(self):
        q=deepcopy(self.parent);q.pop('replay_sha256')
        q['runtime']['timed']['windows'][0]['checkpoint_sha256']='0'*64
        q['replay_sha256']=engine.digest(q)
        with self.assertRaisesRegex(ValueError,'Window journal'):
            self.plan(parent=q)

    def test_no_past_edits_oversubscribed_windows_or_changed_clock_policy(self):
        with self.assertRaisesRegex(ValueError,'strictly after'):
            self.plan(future={'drought_turns':[2]})
        with self.assertRaisesRegex(ValueError,'remaining configured seasons'):
            self.plan(schedule=Schedule.preset(30,policy='strict-manual'))
        with self.assertRaisesRegex(ValueError,'parent policy'):
            self.plan(schedule=Schedule(30*S,10*S,2*S,'automatic'))

    def test_ordinary_timed_runner_refuses_preflight_recipe(self):
        plan=self.plan();c=engine.prepare(plan['candidate_scenario'])
        with TemporaryDirectory() as root:
            with self.assertRaisesRegex(ValueError,'preview-only'):
                Runner(Path(root),c,Schedule(30*S,10*S,2*S,'strict-manual'),
                       plan['parent']['assignments'],{}, {},LocalFakeClock(),testing=True)
            self.assertFalse((Path(root)/'journal.json').exists())
        self.assertEqual(plan['future_clock_plan']['first_world_turn'],3)

    def test_unchanged_future_reproduces_next_observations_and_checkpoint(self):
        import branching
        cutoff=2
        parent=self.parent
        original_next=parent['turns'][cutoff]
        unchanged=[x for x in parent['scenario']['drought_turns'] if x>cutoff]
        recipe,prefix=branching.branch(parent,cutoff,future={'drought_turns':unchanged},preview_timed=True)
        cfg=engine.prepare(recipe)
        w=engine.resume(cfg,prefix)
        self.assertEqual(engine.record(cfg,w,original_next['decisions'],cutoff),original_next)
