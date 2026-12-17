"""Independently reconcile timed run receipt, exact replay, schedule and file pins."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
NS = 10**9


def file_sha(path):
    digest = hashlib.sha256()
    with path.open('rb') as fp:
        for block in iter(lambda: fp.read(1048576), b''):
            digest.update(block)
    return digest.hexdigest()


def require(ok, message):
    if not ok:
        raise ValueError(message)


def audit(folder, source, preset=None):
    sys.path.insert(0, str(source))
    import engine
    from host_policy import receipt_host_trusted

    replay = json.loads((folder / 'replay.json').read_text())
    clock = json.loads((folder / 'clock-receipt.json').read_text())
    exact = clock.pop('replay_sha256')
    require(replay['mode'] == 'timed-models' and replay['replay_sha256'] == exact, 'Replay or timed receipt mismatch')
    require(replay['runtime']['timed'] == clock, 'Detached receipt differs from embedded receipt')
    engine.verify(replay)
    require(receipt_host_trusted(clock['host']) and clock['evidence'] == 'studio-real-clock', 'Not real Studio execution')

    schedule = clock['schedule']
    duration = schedule['duration_ns']
    cadence = schedule['cadence_ns']
    reserve = schedule['resolution_ns']
    require(type(duration) is type(cadence) is type(reserve) is int and 0 < reserve < cadence <= duration, 'Invalid schedule arithmetic')
    require(clock['sealed'] and clock['status'] in {'ended','terminal'}, 'Unsealed clock')
    start, seal = clock['origin'], clock['sealed_sample']
    same_boot = start['boot'] == seal['boot']
    delta = seal['mono'] - start['mono'] if same_boot else seal['wall'] - start['wall']
    require(delta >= clock['real_elapsed_ns'] >= 0, 'Recorded interval exceeds clock sample distance')
    require(clock['active_elapsed_ns'] == min(duration, clock['real_elapsed_ns']-clock['paused_elapsed_ns']), 'Active/pause samples do not reconcile')
    require(clock['scheduled_windows'] == duration//cadence, 'Scheduled window count mismatch')
    committed, missed, opened = 0, 0, 0
    statuses, events, chosen = Counter(), Counter(), Counter()
    for i, win in enumerate(clock['windows']):
        require((win['index'], win['open_ns'], win['deadline_ns'], win['close_ns']) ==
                (i, i*cadence, (i+1)*cadence-reserve, (i+1)*cadence), 'Reordered or shifted deadline')
        if win['status'] == 'missed':
            require(win['turn'] is None and bool(win['reason']), 'Missed window has a transition or no cause')
            opened += 'observed_but_uncommitted' in win
            missed += 1
            continue
        require(win['status'] == 'committed', 'Unknown window status')
        opened += 1
        committed += 1
        rec = replay['turns'][committed-1]
        require(rec['turn'] == win['turn'] == committed, 'Duplicated/lost committed transition')
        require(win['checkpoint_sha256'] == rec['checkpoint_sha256'], 'Round state seal differs')
        require(win['open_ns'] <= win['opened_active_ns'] <= win['committed_active_ns'] <= win['close_ns'], 'Transition outside window')
        for seat, status in win['seats'].items():
            decision = rec['decisions'][seat]
            statuses[status['status']] += 1
            if status['status'] == 'accepted':
                chosen[decision['action']['order']] += 1
                require(status['received_active_ns'] >= win['opened_active_ns'], 'Response predates observation')
                if not status.get('assisted'):
                    require(status['received_active_ns'] < win['deadline_ns'], 'Late response committed')
            if status['status'] == 'eliminated':
                require(not decision.get('attempts'), 'Eliminated seat got inference attempts')
        events.update(ev['kind'] for ev in rec['events'])
    require(committed == clock['committed_rounds'] == len(replay['turns']), 'Committed counters differ')
    require(opened == clock['opened_windows'] and missed == clock['missed_windows'], 'Open/missed counter mismatch')
    require(statuses['accepted'] == clock['accepted_decisions'] and sum(statuses.values())-statuses['accepted'] == clock['recorded_holds'], 'Decision/hold counters differ')
    if preset is not None:
        require(schedule['preset_minutes'] == preset and schedule['policy'] == 'automatic', 'Not requested automatic preset')
        require(clock['status'] == 'ended' and clock['active_elapsed_ns'] == preset*60*NS and clock['paused_elapsed_ns'] == 0 and not clock['pauses'], 'Preset was interrupted/paused/terminated before full active duration')
        require(same_boot and len(clock['windows']) == clock['scheduled_windows'], 'Preset needs its full same-boot monotonic journal')
        if preset == 30:
            require(committed > 30, '30-minute reference committed at most 30 rounds')
    runtime = clock['runtime_pins']
    pins = runtime['sources']
    for name, digest in pins.items():
        require(name in {'../match.py','../sim.py'} or Path(name).name == name, 'Unsafe source file pin')
        require(file_sha(source/name) == digest, 'Pinned source bytes differ: '+name)
    require(bool(pins) and 'engine.py' in pins and 'timed_match.py' in pins, 'Incomplete runtime pinning')

    return {'replay_sha256':exact,'real_seconds':clock['real_elapsed_ns']/NS,
            'active_seconds':clock['active_elapsed_ns']/NS,'paused_seconds':clock['paused_elapsed_ns']/NS,
            'same_boot':same_boot,'stage':f'{preset}-minute-real-preset' if preset else 'smoke-only',
            'committed':committed,'opened':opened,'missed':missed,'status_counts':statuses,
            'accepted_order_kinds':chosen,'events':events,'verified_source_files':len(pins)}


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('run',type=Path)
    p.add_argument('--source',type=Path,default=ROOT)
    p.add_argument('--preset',type=int,choices=(30,60,90))
    a=p.parse_args()
    print(json.dumps(audit(a.run.resolve(),a.source.resolve(),a.preset),indent=2))
