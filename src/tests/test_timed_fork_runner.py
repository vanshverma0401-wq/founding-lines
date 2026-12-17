from copy import deepcopy
import json
from pathlib import Path
import tempfile
import threading
import time
from unittest import TestCase
from unittest.mock import patch

import engine
from match_clock import Schedule,S
import timed_match as tm
import timed_fork_runner as fork

MARK='never-show-parent-unplayed-future'
CUTOFF=2
FUTURE={'drought_turns':[4]}
PIN={'authoritative_test_source':'continuation-contract'}


class FakeClock:
    def __init__(self,base=0):self.base=base;self.at=0
    def sample(self):return {'mono':round((self.base+self.at)*S),'wall':round((500+self.base+self.at)*S),'boot':'same-engineering-boot'}
    def wait(self,seconds):self.at+=seconds


def action(ob,statement='Synthetic decision test'):
    return {'farm':ob['own']['workers'],'wood':0,'effort':0,'order':'none','target':'',
            'priority':'Synthetic fixture','statement':statement}


def advance(r,clock,t):
    clock.at=t;r.tick()


def paste(r,seats=None,statement='Synthetic decision test'):
    p=r.j['pending']
    for s,req in r.manual_prompts().items():
        if seats is not None and s not in seats:continue
        r.submit(s,req['request_id'],json.dumps(action(p['observations'][s],statement)))


def manual_parent(folder):
    clock=FakeClock(); ci=engine.load_config()
    seats={s:{'mode':'manual','provider':'manual-test','model':s} for s in engine.SEATS}
    sch=Schedule(40*S,10*S,2*S,'strict-manual')
    r=tm.Runner(folder,ci,sch,seats,PIN,{},clock,testing=True)
    for w in range(4):
        advance(r,clock,w*10)
        paste(r,statement=MARK if w>=2 else 'Earlier ancestor turn')
        advance(r,clock,w*10+1)
    advance(r,clock,40)
    return r.export()


def automated_parent(folder):
    ci=engine.load_config(); clock=FakeClock()
    seats={s:{'mode':'fixture','provider':'callback-test','model':s} for s in engine.SEATS}
    sch=Schedule(40*S,10*S,2*S,'automatic')
    def reply(req):
        return tm.canonical_decision(req,json.dumps(action(req.observation)),'fixture')
    r=tm.Runner(folder,ci,sch,seats,PIN,{s:reply for s in seats},clock,testing=True)
    for w in range(4):
        advance(r,clock,w*10)
        deadline=time.monotonic()+1
        while r.j['pending'] and time.monotonic()<deadline:
            r.tick()
            time.sleep(.002)
        if r.j['pending']:raise AssertionError('Fixture replies did not complete')
    advance(r,clock,40);return r.export()


class ChildContinuationProof(TestCase):
    def setup_prepared(self,automatic=False):
        root=tempfile.TemporaryDirectory();self.addCleanup(root.cleanup)
        folder=Path(root.name); src=folder/'parent'; child=folder/'child'
        p=automated_parent(src) if automatic else manual_parent(src)
        policy='automatic' if automatic else 'strict-manual'
        prepared=fork.prepare_folder(child,src/'replay.json',CUTOFF,FUTURE,Schedule(30*S,10*S,2*S,policy))
        self.assertEqual(prepared['inherited_rounds'],CUTOFF)
        self.assertEqual((src/'replay.json').read_bytes(),(child/fork.PARENT_FILE).read_bytes())
        return p,child

    def runner(self,folder,clock,resume=False,adapters=None):
        spec=fork.open_context(folder)
        return tm.Runner(folder,spec.config,spec.schedule,spec.assignments,PIN,adapters or {},clock,
                         testing=True,resume=resume,verified_fork=spec)

    def seal(self,child):
        p,folder=self.setup_prepared();cl=FakeClock(200);r=self.runner(folder,cl)
        advance(r,cl,0)
        paste(r)
        advance(r,cl,1)
        advance(r,cl,30)
        return p,folder,r.export()

    def test_real_world_offset_private_future_separate_child_clock_and_pending_restart(self):
        p,folder=self.setup_prepared();cl=FakeClock(200);r=self.runner(folder,cl)
        self.assertEqual(r.world['turn'],CUTOFF)
        advance(r,cl,0)
        q=r.manual_prompts()
        self.assertTrue(all(x['turn']==3 for x in q.values()))
        self.assertNotIn(MARK,tm.read(folder/'journal.json')['pending']['observations'].__repr__())
        self.assertNotIn(MARK,json.dumps(q))
        paste(r,seats={'a'})
        self.assertNotIn('a',r.manual_prompts())
        original=r.j['run_id'];origin=r.j['origin']
        r=self.runner(folder,cl,resume=True)
        self.assertEqual(r.j['run_id'],original)
        self.assertEqual(r.j['origin'],origin)
        self.assertEqual(r.j['recoveries'][-1]['recovered_accepted'],['a'])
        self.assertNotIn('a',r.manual_prompts())
        paste(r)
        advance(r,cl,1)
        self.assertEqual(r.world['turn'],3)
        self.assertEqual(r.records[2]['harvest'],3)
        self.assertEqual(p['turns'][2]['harvest'],1)
        self.assertTrue((folder/'turns'/'003.json').is_file())
        self.assertFalse((folder/'turns'/'001.json').exists())
        # Reload after the first native commit, then independently observe a missed slot.
        r=self.runner(folder,cl,resume=True)
        advance(r,cl,20)
        self.assertEqual(r.j['windows'][1]['status'],'missed')
        self.assertEqual(r.j['pending']['turn'],4)
        paste(r);advance(r,cl,21);advance(r,cl,30)
        d=r.export();clock=d['runtime']['timed']
        self.assertEqual(d['turns'][:2],p['turns'][:2])
        self.assertNotIn(MARK,json.dumps(d))
        self.assertEqual(clock['schema_version'],2)
        self.assertEqual(clock['active_elapsed_ns'],30*S)
        self.assertEqual(clock['committed_rounds'],2)
        self.assertEqual(clock['inherited_rounds'],2)
        self.assertEqual(clock['accepted_decisions'],8)
        self.assertEqual([q['new_round'] for q in clock['windows'] if q['status']=='committed'],[1,2])
        self.assertEqual([q['turn'] for q in clock['windows']],[3,None,4])
        self.assertEqual(d['turns'][3]['harvest'],1)
        self.assertTrue(fork.verify_artifact(d,folder/fork.PARENT_FILE))
        with self.assertRaisesRegex(ValueError,'Unknown replay mode'):engine.verify(d)

    def test_tampered_parent_or_offset_counts_fail_even_if_child_digest_resealed(self):
        p,folder,d=self.seal(None)
        relabeled=deepcopy(d);relabeled.pop('replay_sha256')
        relabeled['runtime']['timed'].update(evidence='studio-real-clock',host='reference-host.local')
        relabeled['replay_sha256']=engine.digest(relabeled)
        with self.assertRaisesRegex(ValueError,'only synthetic fork evidence'):fork.verify_artifact(relabeled,folder/fork.PARENT_FILE)
        corrupt=deepcopy(d);corrupt.pop('replay_sha256')
        corrupt['runtime']['timed']['committed_rounds']+=2
        corrupt['replay_sha256']=engine.digest(corrupt)
        with self.assertRaisesRegex(ValueError,'Missing or duplicated timed windows'):
            fork.verify_artifact(corrupt,folder/fork.PARENT_FILE)
        corrupt=deepcopy(d);corrupt.pop('replay_sha256')
        corrupt['turns'][0]['decisions']['a']['attempts'][0]['output']+=' stale inherited text'
        corrupt['replay_sha256']=engine.digest(corrupt)
        with self.assertRaisesRegex(ValueError,'history differs'):
            fork.verify_artifact(corrupt,folder/fork.PARENT_FILE)
        archive=folder/fork.PARENT_FILE
        archive.write_bytes(archive.read_bytes()+b'\n')
        with self.assertRaisesRegex(ValueError,'fingerprint changed'):fork.open_context(folder)
        with self.assertRaisesRegex(ValueError,'fingerprint changed'):fork.verify_artifact(d,archive)

    def test_resume_ignores_uncommitted_world_file_and_retains_exactly_once(self):
        _,folder=self.setup_prepared();cl=FakeClock(200);r=self.runner(folder,cl)
        advance(r,cl,0);paste(r)
        # World file gets written first. Failure before the journal commit must
        # leave this record orphaned instead of making it part of history.
        with patch.object(r,'_save',side_effect=RuntimeError('after-world-file before-journal')):
            with self.assertRaisesRegex(RuntimeError,'before-journal'):
                advance(r,cl,1)
        orphan=folder/'turns'/'003.json'
        self.assertTrue(orphan.exists())
        self.assertEqual(tm.read(folder/'journal.json')['windows'],[])
        r=self.runner(folder,cl,resume=True)
        self.assertEqual(r.world['turn'],2)
        self.assertEqual(r.manual_prompts(),{})
        advance(r,cl,1)
        self.assertEqual(r.world['turn'],3)
        self.assertEqual(len(r.j['windows']),1)
        self.assertEqual(r.j['windows'][0]['new_round'],1)

    def test_interrupted_inflight_callback_is_never_dispatched_a_second_time(self):
        _,folder=self.setup_prepared(automatic=True)
        cl=FakeClock(200);called=[];release=threading.Event();seen=threading.Event()
        def blocked(req):
            called.append(req.request_id)
            if len(called)==4:seen.set()
            release.wait(1)
            return tm.canonical_decision(req,json.dumps(action(req.observation)),'test')
        self.addCleanup(release.set)
        r=self.runner(folder,cl,adapters={s:blocked for s in engine.SEATS})
        advance(r,cl,0)
        self.assertTrue(seen.wait(1))
        started=deepcopy(called)
        r2=self.runner(folder,cl,resume=True,adapters={s:blocked for s in engine.SEATS})
        self.assertTrue(all(q['status']=='interrupted_call' for q in r2.j['pending']['seats'].values()))
        advance(r2,cl,1)
        release.set()
        self.assertEqual(called,started)
        self.assertEqual(r2.j['windows'][0]['turn'],3)
        self.assertTrue(all(q['status']=='interrupted_call' for q in r2.j['windows'][0]['seats'].values()))
        self.assertEqual(len(r2.records),3)

    def test_parent_archive_folders_remain_private_and_real_execution_is_not_implied(self):
        _,folder=self.setup_prepared()
        self.assertEqual((folder/fork.PARENT_FILE).stat().st_mode&0o777,0o600)
        self.assertEqual((folder/fork.FORK_FILE).stat().st_mode&0o777,0o600)
        spec=fork.open_context(folder)
        with self.assertRaisesRegex(ValueError,'private Studio-local native launch gate'):
            tm.Runner(folder,spec.config,spec.schedule,spec.assignments,PIN,{},verified_fork=spec)
        folder.chmod(0o755)
        with self.assertRaisesRegex(ValueError,'owner-only'):fork.open_context(folder)
        folder.chmod(0o700)

    def test_programmatic_runner_interrupts_without_sealing_then_resumes_from_committed_file(self):
        _,folder=self.setup_prepared()
        clock=FakeClock(900)
        r=fork.run_prepared(folder,PIN,{},clock,testing=True,interrupt_after_windows=1)
        self.assertIsNone(r)
        self.assertFalse((folder/'clock-receipt.json').exists())
        self.assertEqual([x.name for x in (folder/'turns').iterdir()],['003.json'])
        r=fork.run_prepared(folder,PIN,{},clock,testing=True,resume=True)
        self.assertEqual(r['runtime']['timed']['committed_rounds'],3)
        self.assertEqual([x['turn'] for x in r['turns']],[1,2,3,4,5])
        self.assertEqual(r['runtime']['timed']['inherited_rounds'],2)
        self.assertEqual(len(r['runtime']['timed']['recoveries']),1)
        self.assertTrue(fork.verify_artifact(r,folder/fork.PARENT_FILE))

    def test_tampered_pending_clock_or_observation_cannot_reenter_runner(self):
        _,folder=self.setup_prepared();cl=FakeClock(200);r=self.runner(folder,cl)
        advance(r,cl,0);paste(r,seats={'a'})
        p=folder/'journal.json'; untouched=tm.read(p); altered=deepcopy(untouched)
        altered['pending']['seats']['a']['received_active_ns']=altered['pending']['deadline_ns']
        tm.write(p,altered)
        with self.assertRaisesRegex(ValueError,'saved deadline'):self.runner(folder,cl,resume=True)
        altered=deepcopy(untouched)
        altered['pending']['seats']['a']['observation_sha256']='f'*64
        tm.write(p,altered)
        with self.assertRaisesRegex(ValueError,'bind the stored observation'):self.runner(folder,cl,resume=True)
