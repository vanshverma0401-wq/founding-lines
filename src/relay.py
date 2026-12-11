"""Run a Studio match with external decisions pasted by hand. No provider/API calls."""
from host_policy import studio_host_allowed
from contextlib import ExitStack
from datetime import datetime,timezone
from pathlib import Path
import argparse
import json
import socket
import subprocess
import time

import engine
import politics
import seat_plan
from live import MODELS, atomic, choose, exclusive, pins, server, sha
from orders import interpret


def source_stamp():
    root=engine.ROOT
    return {p.name:sha(p) for p in sorted(root.glob('*.py'))}


def new(directory,scenario,assignment):
    plan=seat_plan.load(assignment);data=engine.scenario_state(engine.load_config(scenario))
    if not any(x['mode']=='manual' for x in plan['seats'].values()):
        raise ValueError('For all-local runs use live.py with --seat-plan')
    directory.mkdir(parents=False,exist_ok=False)
    atomic(data,directory/'scenario.json')
    atomic(plan,directory/'model-assignment.json')
    model_labels={m:l for m,l,_ in MODELS.values()}
    local={s:(p['model'],model_labels[p['model']],MODELS[s][2]) for s,p in plan['seats'].items()
           if p['mode']=='local'}
    guard={'source':source_stamp(),'scenario_sha256':engine.digest(data),'assignment_sha256':engine.digest(plan),
           'local_inference':pins(directory/'scenario.json',data['turns'],local) if local else None}
    write={'guard':guard,'records':[],'opened_utc':datetime.now(timezone.utc).isoformat(timespec='seconds')}
    atomic(write,directory/'journal.json')
    return load(directory)


def load(directory):
    plan=seat_plan.load(directory/'model-assignment.json')
    data=engine.load_config(directory/'scenario.json')
    old=json.loads((directory/'journal.json').read_text())
    g=old['guard']
    if (engine.digest(engine.scenario_state(data))!=g['scenario_sha256'] or
        engine.digest(plan)!=g['assignment_sha256'] or source_stamp()!=g['source']):
        raise ValueError('Runner, scenario or models changed. Keep this version or create a new run.')
    return plan,data,old


def prepare(directory,plan,c,journal):
    count=len(journal['records'])
    if count==c['turns']:return None
    w=engine.resume(c,journal['records'])
    folder=directory/f'turn-{count+1:03d}'
    folder.mkdir(exist_ok=True)
    for s,v in plan['seats'].items():
        if v['mode']=='manual' and politics.is_active(w,s):
            obs=engine.observe(c,w,s,count)
            path=folder/f'{s}-prompt.txt'
            prompt=engine.prompt(obs)
            if path.exists() and path.read_text()!=prompt:
                raise ValueError(f'Observed prompt mismatch for seat {s}')
            if not path.exists():path.write_text(prompt)
    return folder


def manual_decision(assignment,obs,submitted,rejected=()):
    raw=seat_plan.parse_pasted_reply(submitted)
    accepted=engine.validate(raw,obs)
    if obs.get('order_targets_version'):accepted=interpret(accepted,obs)
    log={'input':engine.prompt(obs),'output':submitted,'transport':'user-pasted'}
    return {'source':'manual-external','assignment':assignment,'action':accepted,'raw_action':raw,
            'attempts':list(rejected)+[log]}


def build_replay(c,plan,journal):
    r=engine.make_replay(c,seat_plan.labels(plan),journal['records'],'manual-relay',
                         {'machine':socket.gethostname(),'seat_plan':plan,'manual_model_identity':'declared by operator, not provider-attested',
                          'opened_utc':journal['opened_utc'],'api_spend_usd':0,'local_weight_pins':journal['guard']['local_inference'],
                          'runner_source_sha256':journal['guard']['source']})
    engine.verify(r)
    return r


def commit(directory,plan,c,journal):
    folder=prepare(directory,plan,c,journal)
    if folder is None:raise ValueError('This run has already finished')
    i=len(journal['records']); w=engine.resume(c,journal['records']);d={}
    obs={s:engine.observe(c,w,s,i) for s in engine.SEATS}
    for s,v in plan['seats'].items():
        if not politics.is_active(w,s):
            d[s]=politics.inactive_decision(obs[s]);continue
        if v['mode']!='manual':continue
        response=folder/f'{s}-response.json'
        if not response.exists():raise ValueError(f'Missing {response.name}; no turn was committed')
        if response.stat().st_size>16000:raise ValueError(f'{response.name} exceeds 16 KB; send only the JSON action')
        submitted=response.read_text()
        blocked=folder/f'{s}-rejected.json'
        bad=json.loads(blocked.read_text()) if blocked.exists() else []
        try:
            d[s]=manual_decision(v,obs[s],submitted,bad)
        except (ValueError,TypeError,KeyError) as error:
            note={'input':engine.prompt(obs[s]),'output':submitted,'transport':'user-pasted',
                  'error':str(error),'error_kind':'manual-validation'}
            if len(bad)>=20:raise ValueError('Too many invalid responses for this seat; start a new run')
            if note not in bad:atomic(bad+[note],blocked)
            raise ValueError(f'Seat {s} response was not accepted: {error}. No turn was committed.') from error
    configured={s:v for s,v in plan['seats'].items() if v['mode']=='local'}
    active={s:v for s,v in configured.items() if politics.is_active(w,s)}
    if active:
        defaults={m:l for m,l,_ in MODELS.values()}
        local={s:(v['model'],defaults[v['model']],MODELS[s][2]) for s,v in configured.items()}
        checked=pins(directory/'scenario.json',c['turns'],local)
        if checked!=journal['guard']['local_inference']:raise ValueError('Local inference weights or controls changed')
        with ExitStack() as stack:
            urls={m:stack.enter_context(server(m,directory/'local-logs')) for m in sorted({x['model'] for x in active.values()})}
            for s,v in active.items():
                m=v['model'];d[s]=choose(urls[m],defaults[m],MODELS[s][2]+17*i,obs[s],time.monotonic()+120)
    t=engine.record(c,w,d,i)
    data={**journal,'records':journal['records']+[t]}
    replay=build_replay(c,plan,data)
    atomic(data,directory/'journal.json')
    atomic(replay,directory/'replay.json')
    return len(data['records'])


def main():
    p=argparse.ArgumentParser(description=__doc__); subs=p.add_subparsers(dest='command',required=True)
    init=subs.add_parser('init');init.add_argument('directory',type=Path)
    init.add_argument('--scenario',type=Path,required=True);init.add_argument('--assignment',type=Path,required=True)
    for name in ('prepare','commit','export'):
        sub=subs.add_parser(name);sub.add_argument('directory',type=Path)
    a=p.parse_args()
    if not studio_host_allowed():p.error('Use Mac Studio')
    j=a.directory.resolve()
    try:
        if a.command=='init':
            plan,c,state=new(j,a.scenario,a.assignment)
            print('First observation exports:',prepare(j,plan,c,state));return
        with exclusive(j/'journal.json'):
            plan,c,state=load(j)
            if a.command=='prepare':print(prepare(j,plan,c,state) or 'All turns committed')
            if a.command=='commit':print('Committed turn',commit(j,plan,c,state))
            if a.command=='export':atomic(build_replay(c,plan,state),j/'replay.json');print(j/'replay.json')
    except (ValueError,OSError,TypeError,KeyError) as error:p.exit(2,str(error)+'\n')


if __name__=='__main__':main()
