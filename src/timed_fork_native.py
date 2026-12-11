"""Private Studio-only local GGUF continuation; no external adapters or test clocks."""
from host_policy import studio_host_allowed
from contextlib import ExitStack
from copy import deepcopy
import argparse
import json
from pathlib import Path
import shutil
import socket

import engine
import live
from match_clock import S, Schedule
import timed_fork_runner as forkio
import timed_match
import studio_timed_lease

PIN = 'native-launch-pin.json'
SCENARIO = 'child-native-scenario.json'
PROFILE = 'studio-local-fork-smoke-v1'
LOCAL_FIELDS = ('machine','backend','api_spend_usd','assignments','llama_version',
                'temperature','context_tokens','max_tokens','attempt_limit')


def parent_clock(fork):
    return forkio.parse_parent(forkio.read_bytes(fork.ancestor_path))['runtime']['timed']


def assignments(fork):
    expected={s:{'mode':'local','provider':'llama.cpp','model':m,'label':label,'seed_base':seed}
              for s,(m,label,seed) in live.MODELS.items()}
    if fork.assignments!=expected or fork.schedule.policy!='automatic':
        raise ValueError('Native fork requires the exact supported parent local assignments and seeds')
    if (fork.schedule.preset_minutes is not None or not 60*S<=fork.schedule.duration_ns<=180*S
            or not 1<=fork.schedule.count<=3):
        raise ValueError('This native profile allows only 60–180 seconds, at most three non-preset windows')
    return live.MODELS


def source_delta(parent,current):
    return {name:{'parent':parent.get(name),'child':current.get(name)}
            for name in sorted(set(parent)|set(current)) if parent.get(name)!=current.get(name)}


def verify_pins(fork,pin):
    roster=assignments(fork)
    parent=parent_clock(fork)
    if parent['evidence']!='studio-real-clock' or parent['host']!='Mac-Studio.local':
        raise ValueError('Native fork needs exact sealed real Studio parent')
    if set(pin)!={'profile','ancestry_sha256','scenario_sha256','llama_binary_sha256',
                 'local','sources','source_changes','era'} or pin['profile']!=PROFILE:
        raise ValueError('Unknown native fork receipt profile')
    if (pin['ancestry_sha256']!=engine.digest(fork.manifest)
            or pin['scenario_sha256']!=fork.manifest['child_scenario_sha256']):
        raise ValueError('Native runtime pin does not cover this exact child scenario/ancestry')
    before=parent['runtime_pins']['local']
    after=pin['local']
    if any(before[k]!=after[k] for k in LOCAL_FIELDS) or after['api_spend_usd']!=0:
        raise ValueError('Installed model identity, weights, seeds, controls, or backend differ from parent')
    if (set(after['assignments'])!=set(roster) or after['machine']!='Mac-Studio.local'
            or after['backend']!='llama.cpp native local (Metal)'):
        raise ValueError('Only supported Studio-local models are allowed')
    hashes=[pin['llama_binary_sha256'],after['scenario_file_sha256'],*pin['sources'].values()]
    if not pin['sources'] or any(type(v) is not str or len(v)!=64 or set(v)-set('abcdef0123456789') for v in hashes):
        raise ValueError('Native provenance hashes invalid')
    delta=source_delta(parent['runtime_pins']['sources'],pin['sources'])
    if (pin['source_changes']!=delta or not delta
            or pin['era']!='inherited-parent-semantics-verified/new-run-code-era'):
        raise ValueError('Parent and child source eras must be recorded separately')
    if any(after[k]!=pin['sources'][v] for k,v in (
            ('engine_sha256','engine.py'),('runner_sha256','live.py'),('transport_source_sha256','../match.py'))):
        raise ValueError('Native runtime/source pins disagree')
    return True


def _studio():
    if not studio_host_allowed():raise ValueError('Native launch is Mac Studio only')


def _collect(fork, scenario):
    _studio()
    roster=assignments(fork)
    if scenario.is_symlink() or timed_match.read(scenario)!=engine.scenario_state(fork.config):
        raise ValueError('Local scenario file differs from independently verified child')
    binary=shutil.which('llama-server')
    if not binary:raise ValueError('Pinned local llama-server installation unavailable')
    before=parent_clock(fork)['runtime_pins']['sources']
    current=timed_match.source_pins()
    weights=live.pins(scenario,fork.config['turns'],roster)
    # Bind disk bits for this child. Parent recorded a version, not an executable digest.
    pin={'profile':PROFILE,'ancestry_sha256':engine.digest(fork.manifest),
        'scenario_sha256':fork.manifest['child_scenario_sha256'],
        'llama_binary_sha256':live.sha(binary),'local':weights,'sources':current,
        'source_changes':source_delta(before,current),
        'era':'inherited-parent-semantics-verified/new-run-code-era'}
    verify_pins(fork,pin)
    return pin


def prepare(folder,parent,cut,future,schedule):
    _studio()
    folder=Path(folder)
    candidate=forkio.VerifiedFork.build(forkio.read_bytes(parent),cut,future,schedule,parent)
    assignments(candidate)
    forkio.prepare_folder(folder,parent,cut,future,schedule)
    with timed_match.exclusive(folder):
        fork=forkio.open_context(folder)
        timed_match.write(folder/SCENARIO,engine.scenario_state(fork.config))
        pin=_collect(fork,folder/SCENARIO)
        timed_match.write(folder/PIN,pin)
        return deepcopy(pin)


def verify_native_attempts(fork, child):
    """Check accepted native outputs against the suffix's actual prompt/control era."""
    for turn,row in enumerate(child['turns'][len(fork.inherited):],len(fork.inherited)+1):
        for seat,decision in row['decisions'].items():
            if decision.get('source')!='model':continue
            observation=row['observations'][seat]
            assignment=fork.assignments[seat]
            prompt=engine.prompt(observation)
            controls=engine.digest(live.inference_controls(observation))
            attempts=decision['attempts']
            if not 1<=len(attempts)<=live.ATTEMPT_LIMIT:
                raise ValueError('Invalid native attempt count')
            error=None
            for retry,item in enumerate(attempts):
                expected=prompt+(f'\nPrevious order was invalid: {error}. Return a fresh legal order.' if error else '')
                if (item.get('input')!=expected or item.get('prompt')!=expected
                        or item.get('model')!=assignment['label'] or item.get('interface_sha256')!=controls
                        or item.get('seed')!=assignment['seed_base']+17*(turn-1)+retry
                        or type(item.get('rendered_prompt')) is not str
                        or not item['rendered_prompt'] or 'timings' not in item or 'transport' in item):
                    raise ValueError('Accepted native trace does not match pinned model, seed, interface, or prompt')
                error=item.get('error')
    return True


class _NativeSession:
    # Internal capability. No caller-supplied adapter, clock or URLs are accepted
    # by the native CLI. This is app provenance, not protection against code tampering.
    def __init__(self, folder, fork, pin, stack):
        self.fork=fork;self.pin=pin
        roster=assignments(fork)
        urls={m:stack.enter_context(live.server(m,folder/'local-logs')) for m in sorted({v[0] for v in roster.values()})}
        def make(m,label,seed):
            return lambda req: live.choose(urls[m],label,seed+17*(req.turn-1),req.observation,req.deadline_monotonic)
        self.adapters={s:make(*row) for s,row in roster.items()}

    def _allows(self,fork,pin,adapters,clock):
        return (fork is self.fork and pin is self.pin and adapters is self.adapters and clock is None)


def start(folder, *, resume=False, interrupt_after_windows=None):
    _studio()
    folder=Path(folder)
    forkio._private_folder(folder)
    with studio_timed_lease.acquire(timed_match.ROOT.parent,consume_handoff=True), timed_match.exclusive(folder), ExitStack() as stack:
        fork=forkio.open_context(folder)
        guard=folder/PIN
        if guard.is_symlink() or not guard.is_file():
            raise ValueError('Run native prepare before start')
        pin=timed_match.read(guard)
        if (folder/'journal.json').exists()!=resume:
            raise ValueError('Use --resume only with an existing launch journal')
        if pin!=_collect(fork,folder/SCENARIO):
            raise ValueError('Native launch pin drifted: no local model started')
        if resume:
            journal=timed_match.read(folder/'journal.json')
            if journal['guard']['source']!=pin:
                raise ValueError('Native resume journal no longer matches exact launch pin')
            if journal['status'] in ('ended','terminal'):
                raise ValueError('Already sealed; verify the existing child')
        native=_NativeSession(folder,fork,pin,stack)
        return timed_match.run(folder,fork.config,fork.schedule,fork.assignments,pin,native.adapters,
                               resume=resume,already_locked=True,verified_fork=fork,native_session=native,
                               interrupt_after_windows=interrupt_after_windows)


def verify(folder):
    folder=Path(folder);forkio._private_folder(folder)
    for name in (PIN,SCENARIO,'replay.json','clock-receipt.json'):
        path=folder/name
        if path.is_symlink() or not path.is_file():
            raise ValueError('Private native evidence file is missing or symlinked')
    r=timed_match.read(folder/'replay.json')
    forkio.verify_artifact(r,folder/forkio.PARENT_FILE,allow_native=True)
    clock=r['runtime']['timed']
    if (clock['evidence']!='studio-real-clock'
            or timed_match.read(folder/PIN)!=clock['runtime_pins']
            or live.sha(folder/SCENARIO)!=clock['runtime_pins']['local']['scenario_file_sha256']
            or timed_match.read(folder/SCENARIO)!=r['scenario']
            or timed_match.read(folder/'clock-receipt.json')!={**clock,'replay_sha256':r['replay_sha256']}):
        raise ValueError('Private native launch pin or separate clock receipt drifted')
    return r


def main():
    p=argparse.ArgumentParser(description=__doc__)
    subs=p.add_subparsers(dest='cmd',required=True)
    pp=subs.add_parser('prepare');pp.add_argument('folder',type=Path)
    pp.add_argument('--parent',type=Path,required=True);pp.add_argument('--turn',type=int,required=True)
    pp.add_argument('--future',type=Path,required=True);pp.add_argument('--seconds',type=int,default=120)
    pp.add_argument('--cadence',type=int,default=60);pp.add_argument('--resolution',type=int,default=5)
    st=subs.add_parser('start');st.add_argument('folder',type=Path);st.add_argument('--resume',action='store_true')
    st.add_argument('--interrupt-after-windows',type=int)
    vr=subs.add_parser('verify');vr.add_argument('folder',type=Path)
    a=p.parse_args()
    try:
        if a.cmd=='prepare':
            q=prepare(a.folder,a.parent,a.turn,timed_match.read(a.future),Schedule(a.seconds*S,a.cadence*S,a.resolution*S))
            print(json.dumps({'pinned':True,'launched':False,'model_calls':0,'source_changes':sorted(q['source_changes']),
                              'era':q['era'],'weights':q['local']['assignments']}))
            return 0
        if a.cmd=='start':
            r=start(a.folder,resume=a.resume,interrupt_after_windows=a.interrupt_after_windows)
            if r is None:
                print('Interrupted; no receipt sealed.')
                return 75
        else:r=verify(a.folder)
        c=r['runtime']['timed'];print(json.dumps({'verified':True,'replay_sha256':r['replay_sha256'],
            'inherited_rounds':c['inherited_rounds'],'new_committed_rounds':c['committed_rounds'],
            'accepted_decisions':c['accepted_decisions'],'evidence':c['evidence'],
            'active_seconds':c['active_elapsed_ns']/S,'era':c['runtime_pins']['era']}))
        return 0
    except (ValueError, TypeError, KeyError, OSError, RuntimeError) as e:p.exit(2,str(e)+'\n')


if __name__=='__main__':
    from timed_fork_native import main as canonical_main
    raise SystemExit(canonical_main())
