import copy
import json
from pathlib import Path
import tempfile
import subprocess
import sys
import threading
import time
import unittest

import engine
from match_clock import S, Schedule, StudioClock, elapsed
from timed_match import Runner, canonical_decision, exclusive, read, read_clock_status

STUDIO_ROOT=Path(__file__).resolve().parents[1]


class FakeClock:
    def __init__(self):
        self.mono=100*S;self.wall=200*S;self.boot='fake-studio-boot'
    def sample(self):return {'mono':self.mono,'wall':self.wall,'boot':self.boot}
    def advance(self,n):self.mono+=int(n*S);self.wall+=int(n*S)
    def wait(self,n):self.advance(n)


def action(obs):
    return {'farm':obs['own']['workers'],'wood':0,'effort':0,'order':'none','target':'',
            'priority':'Voluntary hold','statement':'Operator/model: just procure food this season.'}


def reply(req):
    return canonical_decision(req,json.dumps(action(req.observation)),provider='engine-test')


class TimedMatchTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.folder=Path(self.tmp.name)/'receipt'
        self.clock=FakeClock()
        self.c=engine.load_config(STUDIO_ROOT/'scenario-full-smoke.json')
        self.assign={s:{'mode':'fixture','provider':'engine-test','model':s} for s in engine.SEATS}
        self.pins={'fixture_version':1}

    def make(self,policy='automatic',resume=False,adapters=None):
        schedule=Schedule(32*S,10*S,2*S,policy)
        active={s:reply for s,v in self.assign.items() if v['mode']!='manual'} if adapters is None else adapters
        return Runner(self.folder,self.c,schedule,self.assign,self.pins,active,self.clock,testing=True,resume=resume)

    def until(self,p,r):
        for _ in range(200):
            r.tick()
            if p():return
            time.sleep(.002)
        self.fail(f'Progress stuck: {r.j["pending"]}')

    def test_timed_runner_refuses_a_verified_fork_recipe_instead_of_starting_at_turn_zero(self):
        self.c['lineage']={'committed_turn':3}
        with self.assertRaisesRegex(ValueError, 'Timed replay forks are preview-only'):
            self.make()
        self.assertFalse(self.folder.exists())

    def test_exact_preset_schedulability(self):
        self.assertEqual([Schedule.preset(i).count for i in (30,60,90)],[32,65,98])
        self.assertEqual(Schedule.preset(30,50).count,36)
        self.assertEqual(Schedule.preset(30).window(31)['close_ns'],1760*S)
        with self.assertRaises(ValueError):Schedule.preset(90,50)
        with self.assertRaises(ValueError):Schedule.preset(30,60)

    def test_exact_seal_control_and_voluntary_hold_provenance(self):
        r=self.make()
        for opened in range(3):
            self.until(lambda:len(r.records)==opened+1,r)
            self.assertEqual(r.records[opened]['decisions']['a']['source'],'model')
            self.assertEqual(r.records[opened]['decisions']['a']['clock_status'],'accepted')
            self.clock.advance(10)
        r.tick();self.assertEqual(r.j['status'],'active')
        self.clock.advance(2);r.tick()
        exported=r.export()
        self.assertTrue(engine.verify(exported))
        self.assertEqual(read(self.folder/'clock-receipt.json')['active_elapsed_ns'],32*S)
        self.assertEqual(exported['runtime']['timed']['accepted_decisions'],12)
        self.assertEqual(exported['runtime']['timed']['evidence'],'synthetic')

    def test_immutable_equal_option_and_simultaneous_concurrent_collection(self):
        got={};gate=threading.Event();lock=threading.Lock()
        self.addCleanup(gate.set)
        def adapter(req):
            with lock:got[req.seat]=req
            gate.wait(5)
            return reply(req)
        r=self.make(adapters={s:adapter for s in engine.SEATS})
        self.until(lambda:len(got)==4,r)
        self.assertEqual(len(r.records),0)
        self.assertEqual(len({x.deadline_monotonic for x in got.values()}),1)
        self.assertEqual({x.turn for x in got.values()},{1})
        frozen=copy.deepcopy(r.j['pending']['observations'])
        got['b'].observation['own']['food']=170
        gate.set()
        self.until(lambda:len(r.records)==1,r)
        self.assertEqual(r.records[0]['observations'],frozen)

    def test_exclusive_deadline_and_no_late_reuse(self):
        gates={s:threading.Event() for s in engine.SEATS}
        for g in gates.values():self.addCleanup(g.set)
        def adapter(req):
            if req.window_id==0:gates[req.seat].wait(5)
            return reply(req)
        r=self.make(adapters={s:adapter for s in engine.SEATS})
        r.tick();self.clock.advance(8)
        gates['a'].set()
        self.until(lambda:len(r.records)==1,r)
        self.assertEqual([r.records[0]['decisions'][s]['clock_status'] for s in engine.SEATS],4*['deadline_missed'])
        # Next window must use its own identifiers; old in-flight requests block rather than overlap.
        self.clock.advance(2);r.tick()
        for s in ('b','c','d'):
            self.assertEqual(r.j['pending']['seats'][s]['status'],'overlap_hold')
        for g in gates.values():g.set()
        self.until(lambda:len(r.records)==2,r)
        self.assertTrue(r.j.get('discarded_responses'))

    def test_strict_manual_expiry_is_not_a_voluntary_wait(self):
        self.assign['a']={'mode':'manual','provider':'Any','model':'Operator Declared'}
        r=self.make('strict-manual');r.tick()
        rid=r.manual_prompts()['a']['request_id']
        with self.assertRaisesRegex(ValueError,'misassigned'):r.submit('a',rid+'wrong','bad')
        self.clock.advance(8)
        with self.assertRaisesRegex(ValueError,'elapsed'):r.submit('a',rid,'bad')
        self.until(lambda:len(r.records)==1,r)
        self.assertFalse(r.j['pauses'])
        self.assertEqual(r.records[0]['decisions']['a']['clock_status'],'deadline_missed')

    def test_assisted_pause_resume_exact_reply_and_separate_clocks(self):
        self.assign['a']={'mode':'manual','provider':'Any','model':'Operator Declared'}
        r=self.make('assisted');r.tick()
        self.until(lambda:all(r.j['pending']['seats'][s]['status']=='accepted' for s in 'bcd'),r)
        self.clock.advance(9);r.tick()
        self.assertEqual(r.j['status'],'paused')
        self.clock.advance(9)
        restarted=self.make('assisted',resume=True)
        self.assertEqual(restarted._times(),(8*S,18*S,10*S))
        rid=restarted.manual_prompts()['a']['request_id']
        with self.assertRaises(ValueError):restarted.submit('a',rid,'bad exact JSON')
        o=restarted.j['pending']['observations']['a']; body='  ```json\n'+json.dumps(action(o))+'\n```  '
        restarted.submit('a',rid,body)
        restarted.tick()
        self.assertEqual(restarted.j['status'],'active')
        self.assertEqual(len(restarted.records),1)
        manual=restarted.records[0]['decisions']['a']
        self.assertEqual([a['output'] for a in manual['attempts']],['bad exact JSON',body])
        self.assertEqual(manual['source'],'manual-external')
        self.assertEqual(restarted.j['recoveries'][0]['recovered_accepted'],['b','c','d'])
        # Reopen and resolve the later windows with exact replies.
        for at in (2,10):
            self.clock.advance(at);restarted.tick()
            p=restarted.j['pending']
            restarted.submit('a',restarted.manual_prompts()['a']['request_id'],json.dumps(action(p['observations']['a'])))
            n=len(restarted.records)
            self.until(lambda:len(restarted.records)==n+1,restarted)
        self.clock.advance(12);restarted.tick()
        rr=restarted.export()['runtime']['timed']
        self.assertEqual((rr['active_elapsed_ns'],rr['paused_elapsed_ns'],rr['real_elapsed_ns']),(32*S,10*S,42*S))
        self.assertEqual(rr['pauses'][0]['ended_real_ns'],18*S)

    def test_recovery_keeps_accepted_and_never_resends_uncertain_call(self):
        gate=threading.Event();self.addCleanup(gate.set)
        def delayed(req):
            gate.wait(5)
            return reply(req)
        r=self.make(adapters={'a':delayed,**{s:reply for s in 'bcd'}})
        self.until(lambda:all(r.j['pending']['seats'][s]['status']=='accepted' for s in 'bcd'),r)
        old=read(self.folder/'journal.json')
        self.assertEqual(old['pending']['seats']['a']['status'],'started')
        self.clock.advance(1)
        restarted=self.make(resume=True)
        restarted.tick()
        self.assertEqual(restarted.records[0]['decisions']['a']['clock_status'],'interrupted_call')
        self.assertEqual(len(restarted.records),1)
        again=self.make(resume=True)
        again.tick()
        self.assertEqual(again.records[0],restarted.records[0])
        self.assertEqual(len(again.records),1)

    def test_strict_downtime_skips_windows_never_reuses_responses(self):
        r=self.make()
        self.until(lambda:len(r.records)==1,r)
        self.clock.advance(29)
        recovered=self.make(resume=True);recovered.tick()
        self.assertEqual([w['status'] for w in recovered.j['windows']],['committed','missed','missed'])
        self.clock.advance(4);recovered.tick()
        rr=recovered.export()['runtime']['timed']
        self.assertEqual(rr['missed_windows'],2)
        self.assertEqual(rr['active_elapsed_ns'],32*S)
        self.assertEqual(rr['real_elapsed_ns'],33*S)

    def test_recovery_before_dispatch_keeps_same_deadline(self):
        r=self.make()
        r._start_calls=lambda p:None
        r.tick()
        self.assertTrue(all(v['status']=='waiting' for v in read(r.path)['pending']['seats'].values()))
        self.clock.advance(4)
        got=[]
        def adapter(req):
            got.append(req)
            return reply(req)
        resumed=self.make(resume=True,adapters={s:adapter for s in engine.SEATS})
        self.until(lambda:len(resumed.records)==1,resumed)
        self.assertEqual({x.deadline_monotonic for x in got},{108})
        self.assertEqual({x.turn for x in got},{1})
        self.assertEqual({x['clock_status'] for x in resumed.records[0]['decisions'].values()},{'accepted'})

    def test_orphan_transition_is_never_applied_twice(self):
        r=self.make()
        original_save=r._save
        def crash_when_committing():
            if r.j['windows']:raise OSError('simulated crash after staging turn but before commit pointer')
            original_save()
        r._save=crash_when_committing
        with self.assertRaisesRegex(OSError,'simulated crash'):
            for _ in range(100):
                r.tick()
                time.sleep(.002)
        staged=read(r._recordfile(1))
        self.assertEqual(read(r.path)['windows'],[])
        calls=[]
        def forbidden(req):
            calls.append(req)
            return reply(req)
        restarted=self.make(resume=True,adapters={s:forbidden for s in engine.SEATS})
        restarted.tick();restarted.tick()
        self.assertEqual(restarted.records,[staged])
        self.assertNotEqual(staged['before'],staged['after'])
        self.assertFalse(calls)

    def test_exclusive_journal_writer(self):
        with exclusive(self.folder):
            with self.assertRaises(BlockingIOError):
                with exclusive(self.folder):pass

    def test_valid_checksum_cannot_make_a_late_trace_accepted(self):
        r=self.make()
        for i in range(3):
            self.until(lambda:len(r.records)==i+1,r)
            self.clock.advance(10)
        self.clock.advance(2);r.tick()
        forged=r.export();t=forged['runtime']['timed'];w=t['windows'][0]
        w['seats']['b']['received_active_ns']=w['deadline_ns']
        forged['replay_sha256']=engine.digest({k:v for k,v in forged.items() if k!='replay_sha256'})
        with self.assertRaisesRegex(ValueError,'Late response'):engine.verify(forged)

    def test_adapter_timeout_is_bounded_inside_shared_window(self):
        self.assign['a']['timeout_seconds']=2
        gate=threading.Event();self.addCleanup(gate.set)
        received=[]
        def adapter(req):
            received.append(req)
            gate.wait(5)
            return reply(req)
        r=self.make(adapters={'a':adapter,**{s:reply for s in 'bcd'}})
        self.until(lambda:len(received)==1,r)
        self.assertEqual(received[0].deadline_monotonic,102)
        self.assertEqual(r.j['pending']['deadline_ns'],8*S)
        self.clock.advance(2)
        self.until(lambda:len(r.records)==1,r)
        saved=r.j['windows'][0]['seats']['a']
        self.assertEqual((saved['status'],saved['adapter_deadline_ns']),('deadline_missed',2*S))
        self.assertEqual(r.j['windows'][0]['seats']['b']['status'],'accepted')

    def test_retired_seat_never_receives_adapter_call_with_real_governance_prefix(self):
        try:from politics_fixture import fixture
        except ImportError:self.skipTest('Legacy neutral source does not include optional politics')
        replay=fixture()
        self.c=engine.prepare(replay['scenario'])
        r=self.make();r.world=copy.deepcopy(replay['turns'][17]['after'])
        r.records=copy.deepcopy(replay['turns'][:18])
        seen={}
        def adapter(req):
            seen[req.seat]=req
            return reply(req)
        r.adapters={s:adapter for s in engine.SEATS}
        self.until(lambda:len(r.records)==19,r)
        self.assertEqual(set(seen),{'b','c','d'})
        self.assertEqual(r.records[-1]['decisions']['a']['source'],'inactive')
        self.assertFalse(r.records[-1]['decisions']['a']['attempts'])
        self.assertEqual(r.j['windows'][0]['seats']['a']['status'],'eliminated')

    @unittest.skipUnless(sys.platform=='darwin','Studio clock uses Darwin boot metadata')
    def test_real_studio_clock_shares_epoch_across_processes(self):
        clk=StudioClock()
        before=clk.sample()
        child=json.loads(subprocess.check_output([sys.executable,'-c',
            'import json; from match_clock import StudioClock; print(json.dumps(StudioClock().sample()))'
        ],cwd=STUDIO_ROOT,text=True))
        after=clk.sample()
        self.assertEqual(child['boot'],before['boot'])
        self.assertEqual(child['clock_source'],'CLOCK_MONOTONIC')
        self.assertLessEqual(before['mono'],child['mono'])
        self.assertLessEqual(child['mono'],after['mono'])

    def test_public_clock_reads_only_sanitized_scalars(self):
        r=self.make();r.tick()
        self.clock.advance(2)
        out=read_clock_status(self.folder,clock=self.clock,process_running=False)
        self.assertEqual((out['status'],out['remaining_ns'],out['committed_rounds']),
                         ('interrupted',30*S,0))
        self.assertEqual(set(out),{'schema_version','status','clock_policy','scheduled_windows','committed_rounds',
            'duration_ns','active_elapsed_ns','paused_elapsed_ns','real_elapsed_ns','remaining_ns','settlement_season'})
        self.assertNotIn('pending',repr(out))
        self.assertNotIn('prompt',repr(out))

    def test_same_boot_wall_edit_is_ignored_cross_boot_is_explicit(self):
        a=self.clock.sample();self.clock.advance(3);self.clock.wall+=100*S
        self.assertEqual(elapsed(a,self.clock.sample()),3*S)
        self.clock.boot='other'
        self.assertEqual(elapsed(a,self.clock.sample()),103*S)


if __name__=='__main__':unittest.main()
