"""Private versioned timed-fork lifecycle. CLI prepares/verifies; no adapter startup."""
from __future__ import annotations

import argparse
from copy import deepcopy
from dataclasses import dataclass
from hashlib import sha256
import json
import os
from pathlib import Path

import branching
import engine
from match_clock import Schedule
import timed_match

MODE='timed-fork'
SCHEMA=1
MAX_PARENT_BYTES=256*1024*1024
PARENT_FILE='parent-replay.json'
FORK_FILE='fork-manifest.json'


def _unique(pairs):
    out={}
    for key,value in pairs:
        if key in out:raise ValueError('Parent contains duplicate JSON keys')
        out[key]=value
    return out


def parse_parent(raw):
    if type(raw) is not bytes or not raw or len(raw)>MAX_PARENT_BYTES:
        raise ValueError('Provide the exact private parent replay JSON (up to 256 MiB)')
    parent=json.loads(raw,object_pairs_hook=_unique)
    if type(parent) is not dict or parent.get('mode')!='timed-models' or 'lineage' in parent.get('scenario',{}):
        raise ValueError('Use an independently verifiable root v1 timed parent; fork-of-fork is not enabled')
    return parent


def read_bytes(path):
    if path.is_symlink() or not path.is_file() or path.stat().st_size>MAX_PARENT_BYTES:
        raise ValueError('Exact private parent archive is missing, symlinked, or exceeds the verifier limit')
    return path.read_bytes()


@dataclass(frozen=True)
class VerifiedFork:
    """Prepared only from independently checked, intact parent bytes."""
    config:dict
    inherited:list
    assignments:dict
    manifest:dict
    schedule:Schedule
    ancestor_path:Path

    @classmethod
    def build(cls,parent_bytes,cutoff,future,schedule,ancestor_path):
        parent=parse_parent(parent_bytes)
        # Verifies the parent's own receipt, restores the exact prefix against
        # the changed candidate, and rejects changes at or before the cutoff.
        scenario,rows=branching.branch(parent,cutoff,future=future,preview_timed=True)
        clock=parent['runtime']['timed']
        if clock.get('schema_version')!=1 or not clock.get('sealed'):
            raise ValueError('Parent clock is not an exact sealed version-1 run')
        if schedule.policy!=clock['schedule']['policy']:
            raise ValueError('A timed fork keeps the parent assignment and clock policy')
        if cutoff+schedule.count>scenario['turns']:
            raise ValueError('New windows exceed remaining configured world seasons')
        origins=[{'parent_window':w['index'],'world_turn':w['turn'],'checkpoint_sha256':w['checkpoint_sha256']}
                 for w in clock['windows'] if w['status']=='committed' and w['turn']<=cutoff]
        if [o['world_turn'] for o in origins]!=list(range(1,cutoff+1)) or (
            [x['checkpoint_sha256'] for x in origins]!=[r['checkpoint_sha256'] for r in rows]
        ):raise ValueError('Inherited world turns were not proved by the parent clock')
        pin=clock['runtime_pins']
        manifest={'schema_version':SCHEMA,'kind':'timed-fork-ancestry','parent_filename':PARENT_FILE,
                  'parent_file_sha256':sha256(parent_bytes).hexdigest(),
                  'parent_replay_sha256':parent['replay_sha256'],
                  'parent_scenario_sha256':parent['scenario_sha256'],
                  'parent_clock_sha256':engine.digest(clock),'parent_run_id':clock['run_id'],
                  'parent_evidence':clock['evidence'],
                  'parent_checkpoint_sha256':rows[-1]['checkpoint_sha256'],
                  'parent_runtime_pins_sha256':engine.digest(pin),
                  'parent_local_pins_sha256':engine.digest(pin.get('local')),
                  'parent_assignment_sha256':engine.digest(clock['assignments']),
                  'inherited_rounds':cutoff,'inherited_prefix_sha256':engine.digest(rows),
                  'parent_windows':origins,'calendar_horizon':scenario['turns'],
                  'future':deepcopy(future),'child_scenario_sha256':engine.digest(scenario),
                  'child_schedule':deepcopy(schedule.__dict__)}
        return cls(engine.prepare(scenario),deepcopy(rows),deepcopy(clock['assignments']),
                   manifest,schedule,Path(ancestor_path))


def _copy_bytes_exclusive(path,raw):
    # The parent is a separately retained private file, never embedded into
    # adapter prompts or a child viewer export. Recover an identical prior copy.
    if path.exists() or path.is_symlink():
        if read_bytes(path)!=raw:raise ValueError('Existing parent archive differs; use a new private output directory')
        return
    fd=os.open(path,os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW|os.O_WRONLY,0o600)
    with os.fdopen(fd,'wb') as handle:
        handle.write(raw);handle.flush();os.fsync(handle.fileno())
    d=os.open(path.parent,os.O_RDONLY)
    try:os.fsync(d)
    finally:os.close(d)


def _private_folder(folder):
    if folder.is_symlink() or not folder.is_dir() or (folder.stat().st_mode&0o077):
        raise ValueError('Choose a private owner-only directory for the exact parent archive')


def prepare_folder(folder,parent_path,cutoff,future,schedule):
    """Prepare once; cannot launch a child or invoke any provider."""
    folder=Path(folder); raw=read_bytes(Path(parent_path))
    built=VerifiedFork.build(raw,cutoff,future,schedule,folder/PARENT_FILE)
    if folder.exists() or folder.is_symlink():_private_folder(folder)
    with timed_match.exclusive(folder):
        _private_folder(folder)
        guard=folder/FORK_FILE
        if guard.exists() or guard.is_symlink() or (folder/'journal.json').exists():
            raise ValueError('This child directory already has a fork manifest or a running journal')
        _copy_bytes_exclusive(folder/PARENT_FILE,raw)
        timed_match.write(guard,built.manifest)
    return deepcopy(built.manifest)


def open_context(folder):
    folder=Path(folder);_private_folder(folder);p=folder/FORK_FILE
    if p.is_symlink() or not p.is_file():raise ValueError('An exact prepared private fork manifest is required')
    recorded=timed_match.read(p)
    raw=read_bytes(folder/PARENT_FILE)
    if sha256(raw).hexdigest()!=recorded.get('parent_file_sha256'):
        raise ValueError('Archived parent byte fingerprint changed')
    found=VerifiedFork.build(raw,recorded['inherited_rounds'],recorded['future'],
                             Schedule(**recorded['child_schedule']),folder/PARENT_FILE)
    if found.manifest!=recorded:raise ValueError('Prepared fork manifest no longer matches exact parent and patch')
    return found


def verify_artifact(child,ancestor_path,*,allow_native=False):
    """Verify full model/state traces from exact independent parent + child archive."""
    if type(child) is not dict or child.get('mode')!=MODE:raise ValueError('Not a timed-fork child')
    content={k:v for k,v in child.items() if k!='replay_sha256'}
    if child.get('schema_version')!=engine.VERSION or child.get('engine_version')!=engine.ENGINE or (
        engine.digest(content)!=child.get('replay_sha256')
    ):raise ValueError('Child replay mode or digest mismatch')
    runtime=child['runtime']
    if set(runtime)!={'timed','fork'}:raise ValueError('Invalid child runtime envelope')
    manifest=runtime['fork']
    raw=read_bytes(ancestor_path)
    if sha256(raw).hexdigest()!=manifest.get('parent_file_sha256'):
        raise ValueError('Archived parent byte fingerprint changed')
    found=VerifiedFork.build(raw,manifest['inherited_rounds'],manifest['future'],
                             Schedule(**manifest['child_schedule']),ancestor_path)
    if found.manifest!=manifest:raise ValueError('Child ancestry does not match exact parent, timing, and patch')
    c=found.config; cut=manifest['inherited_rounds']; clock=runtime['timed']
    if child['scenario']!=engine.scenario_state(c) or child['scenario_sha256']!=manifest['child_scenario_sha256']:
        raise ValueError('Candidate scenario is not the independently verified future-only fork')
    if clock['assignments']!=found.assignments or clock['schedule']!=manifest['child_schedule'] or (
        clock['run_id']==manifest['parent_run_id']
    ):raise ValueError('Child used changed assignments or the parent run clock')
    if clock['evidence']!='synthetic':
        if not allow_native or clock['evidence']!='studio-real-clock':
            raise ValueError('This child verifier cannot attest real execution: only synthetic fork evidence is supported')
        from timed_fork_native import verify_pins, verify_native_attempts
        verify_pins(found,clock['runtime_pins'])
        verify_native_attempts(found,child)
    if child['turns'][:cut]!=found.inherited or clock['inherited_rounds']!=cut:
        raise ValueError('Child history differs from the exact committed ancestry')
    seats={s:{'name':c['names'][s],'home':engine.founding_sites(c)[s],
              'policy':a.get('label',a['model'])} for s,a in found.assignments.items()}
    if child['tiles']!=c['tiles'] or child['initial']!=engine.start(c) or child['title']!=c['title'] or (
        child['complete']!=(len(child['turns'])==c['turns']) or child['seats']!=seats
    ):raise ValueError('Child calendar, map, display assignment or initial state mismatch')
    timed_match._verify_clock_segment(child,inherited=cut)
    engine.resume(c,child['turns'])
    return True


def run_prepared(folder,pins,adapters,clock=None,*,testing=False,resume=False,interrupt_after_windows=None):
    """Programmatic child with injected approved adapters; no implicit provider access."""
    with timed_match.exclusive(Path(folder)):
        fork=open_context(folder)
        return timed_match.run(folder,fork.config,fork.schedule,fork.assignments,pins,adapters,clock,
            testing=testing,resume=resume,already_locked=True,interrupt_after_windows=interrupt_after_windows,
            verified_fork=fork)


def main():
    p=argparse.ArgumentParser(description=__doc__); subs=p.add_subparsers(dest='cmd',required=True)
    pp=subs.add_parser('prepare');pp.add_argument('folder',type=Path);pp.add_argument('--parent',type=Path,required=True)
    pp.add_argument('--turn',type=int,required=True);pp.add_argument('--future',type=Path,required=True)
    pp.add_argument('--preset',type=int,choices=(30,60,90),required=True)
    pp.add_argument('--cadence',type=int)
    v=subs.add_parser('verify');v.add_argument('folder',type=Path)
    args=p.parse_args()
    try:
        if args.cmd=='prepare':
            policy=parse_parent(read_bytes(args.parent))['runtime']['timed']['schedule']['policy']
            data=prepare_folder(args.folder,args.parent,args.turn,timed_match.read(args.future),
                                Schedule.preset(args.preset,args.cadence,policy=policy))
            print(json.dumps({'prepared':True,'launched':False,'inherited_rounds':data['inherited_rounds'],
                  'first_world_turn':data['inherited_rounds']+1,'new_clock_receipt':None}))
        else:
            d=timed_match.read(args.folder/'replay.json')
            verify_artifact(d,args.folder/PARENT_FILE)
            proof=timed_match.read(args.folder/'clock-receipt.json')
            if proof!={**d['runtime']['timed'],'replay_sha256':d['replay_sha256']}:
                raise ValueError('Separate child clock receipt differs from replay')
            print(json.dumps({'verified':True,'child_replay_sha256':d['replay_sha256'],
                  'inherited_rounds':proof['inherited_rounds'],'new_committed_rounds':proof['committed_rounds']}))
    except (ValueError,TypeError,KeyError,OSError) as error:p.exit(2,f'{error}\n')


if __name__=='__main__':main()
