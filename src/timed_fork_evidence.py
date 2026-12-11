"""Execute engineered synthetic child slots against a real archived Studio parent.

The callbacks below are authored fixtures only; this command has no inference
adapter and cannot emit real timed-preset or production provider evidence.
"""
from __future__ import annotations
import argparse
import json
from pathlib import Path
import time

import engine
from match_clock import S, Schedule
import timed_fork_runner as fork
import timed_match as tm


class EvidenceClock:
    def __init__(self):self.step=0
    def sample(self):
        return {'mono':(10000+self.step)*S,'wall':(90000+self.step)*S,'boot':'timed-fork-engineering-fixture'}


def exercise(parent_path,folder,cutoff,future):
    clock=EvidenceClock()
    parent=fork.parse_parent(fork.read_bytes(parent_path))
    assignment=parent['runtime']['timed']['assignments']
    if parent['runtime']['timed']['schedule']['policy']!='automatic' or any(x['mode']=='manual' for x in assignment.values()):
        raise ValueError('This reproduction covers an automatic archived parent only')
    schedule=Schedule(20*S,10*S,2*S,'automatic')
    manifest=fork.prepare_folder(folder,parent_path,cutoff,future,schedule)
    requests=[]
    def adapter(req):
        requests.append((req.turn,req.seat,engine.digest(req.observation)))
        labor=req.observation['own']['workers']
        text=json.dumps({'farm':labor,'wood':0,'effort':0,'order':'none','target':'',
                         'priority':'Timed fork engineering fixture','statement':'Synthetic, not a model choice.'})
        return tm.canonical_decision(req,text,provider='synthetic-fork-audit')
    adapters={s:adapter for s in engine.SEATS};pins={'sources':tm.source_pins(),'fixture_only':True}
    with tm.exclusive(folder):
        def restored(resume):
            f=fork.open_context(folder)
            return tm.Runner(folder,f.config,f.schedule,f.assignments,pins,adapters,clock,
                             testing=True,resume=resume,verified_fork=f)
        r=restored(False)
        for slot in range(schedule.count):
            clock.step=slot*10;r.tick()
            end=time.monotonic()+10
            while r.j['pending'] and time.monotonic()<end:
                r.tick();time.sleep(.002)
            if r.j['pending']:raise RuntimeError('Synthetic callbacks did not settle')
            if slot==0:
                # Exact private ancestor and committed child world file are read again.
                r=restored(True)
        clock.step=20;r.tick()
        child=r.export()
    trace=child['runtime']['timed']
    if (trace['committed_rounds']!=2 or trace['inherited_rounds']!=cutoff or
        sorted({n for n,_,_ in requests})!=[cutoff+1,cutoff+2] or trace['evidence']!='synthetic'):
        raise AssertionError('Unexpected synthetic suffix counters')
    return {'synthetic_only':True,'parent_replay_sha256':manifest['parent_replay_sha256'],
            'inherited':cutoff,'new_world_turns':sorted({n for n,_,_ in requests}),
            'new_committed_rounds':trace['committed_rounds'],'new_active_clock_ns':trace['active_elapsed_ns'],
            'restart_count':len(trace['recoveries']),'parent_receipt_sha256':manifest['parent_clock_sha256'],
            'child_replay_sha256':child['replay_sha256']}


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--parent',type=Path,required=True);p.add_argument('--folder',type=Path,required=True)
    p.add_argument('--turn',type=int,required=True);p.add_argument('--future',type=Path,required=True)
    a=p.parse_args()
    print(json.dumps(exercise(a.parent,a.folder,a.turn,tm.read(a.future)),sort_keys=True))
