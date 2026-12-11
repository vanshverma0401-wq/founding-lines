"""Verify a finished neutral local 30/60/90 matrix from its pinned Studio source."""
from host_policy import studio_host_allowed
import argparse
from collections import Counter
from statistics import median
import json
from pathlib import Path
import socket
import subprocess
import sys

def decision_trace(receipt,replay):
    result={}
    for seat in 'abcd':
        r={'eligible_opened_windows':0,'accepted_committed_choices':0,'chosen_no_secondary_order':0,
           'statuses':Counter(),'engine_orders':Counter(),'resolution_events_attributed':Counter(),'discarded':Counter()}
        latencies=[]
        for w in receipt['windows']:
            committed=w['status']=='committed'
            row=w.get('seats',{}) if committed else (w.get('observed_but_uncommitted') or {}).get('seats',{})
            x=row.get(seat)
            if x is None:continue
            status=x['status'];r['statuses'][status]+=1
            r['eligible_opened_windows']+=int(status!='eliminated')
            if not committed:continue
            t=replay['turns'][w['turn']-1];d=t['decisions'][seat]
            r['engine_orders'][d['action']['order']]+=1
            if status=='accepted':
                r['accepted_committed_choices']+=1
                r['chosen_no_secondary_order']+=int(d['action']['order']=='none')
                if 'started_active_ns' in x and 'received_active_ns' in x:
                    latencies.append((x['received_active_ns']-x['started_active_ns'])/1e9)
            for event in t['events']:
                if event.get('seat')==seat:r['resolution_events_attributed'][event['kind']]+=1
        for x in receipt.get('discarded_responses',[]):
            if x.get('seat')==seat:r['discarded'][x.get('reason','unspecified')]+=1
        r['accepted_latency_seconds']={'sample_count':len(latencies),'median':median(latencies) if latencies else None,
                                       'max':max(latencies,default=None)}
        result[seat]=r
    return result

def verify(frozen:Path, checker:Path):
    if not studio_host_allowed():
        raise ValueError('Verification must run on Mac Studio')
    queue=json.loads((frozen/'ops'/'preset-queue.json').read_text())
    receipts=[]
    for duration in (30,60,90):
        label=f'preset-{duration}'
        row=queue['runs'].get(label,{})
        if row.get('status')!='verified':
            raise ValueError(f'{label} is {row.get("status","queued")}, not sealed and verified')
        folder=frozen/label
        cmd=[sys.executable,str(checker),str(folder),'--source',str(frozen),'--preset',str(duration)]
        r=subprocess.run(cmd,capture_output=True,text=True,check=True)
        data=json.loads(r.stdout)
        replay=json.loads((folder/'replay.json').read_text())
        clock=json.loads((folder/'clock-receipt.json').read_text())
        if row['replay_sha256']!=replay['replay_sha256'] or clock['replay_sha256']!=replay['replay_sha256']:
            raise ValueError(f'{label} queue and replay disagree')
        if len(replay['turns'])!=row['committed_rounds']:
            raise ValueError(f'{label} round count disagreement')
        receipts.append({'duration_minutes':duration,'expected_source':queue['source_revision'],
                         'replay_sha256':replay['replay_sha256'],'scenario_sha256':replay['scenario_sha256'],
                         'commits':len(replay['turns']),'status':'verified','proof':data,'per_seat_trace':decision_trace(clock,replay)})
    if len({x['scenario_sha256'] for x in receipts})!=1:
        raise ValueError('Presets did not use the same frozen scenario')
    return {'schema_version':1,'runtime_scope':'automatic local model timing, not hosted or four-distinct research',
            'host':socket.gethostname(),'source_revision':queue['source_revision'],'presets':receipts,
            'interpreter_note':'Pacing outcomes and legal choices are distinct; events include automatic consequences, not only chosen orders. Excluding later rounds does not undo earlier fallback effects.'}

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('freeze',type=Path)
    p.add_argument('--output',type=Path,required=True)
    a=p.parse_args()
    try:
        r=verify(a.freeze.resolve(),Path(__file__).resolve().parent/'tests'/'release_acceptance_clock.py')
        with a.output.open('x') as f:json.dump(r,f,indent=2)
    except (ValueError,OSError,subprocess.CalledProcessError) as e:
        p.exit(2,str(e)+'\n')
