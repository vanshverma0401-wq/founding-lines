"""Run a staged, local-only Studio candidate queue from a detached clean freeze."""
from host_policy import studio_host_allowed
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import socket
import subprocess
import sys


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('output',type=Path)
    p.add_argument('--scenario',default='scenario-full-scope-candidate.json')
    p.add_argument('--presets',type=int,nargs='+',choices=(30,60,90),default=[30,60,90])
    a=p.parse_args()
    root=Path(__file__).resolve().parent
    os.chdir(root)
    if not studio_host_allowed():
        p.error('Run on Mac Studio only')
    scenario=root/a.scenario
    if scenario.parent!=root or not scenario.is_file():
        p.error('Use the exact scenario committed in the Studio freeze')
    if subprocess.check_output(['git','status','--porcelain'],text=True).strip():
        p.error('Integrated source freeze must be clean')
    commit=subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip()
    out=a.output.resolve()
    if out==root or root in out.parents:
        p.error('Write journal outside the frozen source')
    os.umask(0o077)
    out.mkdir(parents=True,exist_ok=False)
    state={'host':socket.gethostname(),'commit':commit,'pid':os.getpid(),'scenario':scenario.name,'steps':[]}

    def write(phase):
        state.update(phase=phase,updated_utc=datetime.now(timezone.utc).isoformat())
        temp=out/'status.tmp';temp.write_text(json.dumps(state,indent=2)+'\n');os.replace(temp,out/'status.json')

    def step(label,cmd):
        write(label)
        with (out/(label+'.log')).open('x') as f:
            proc=subprocess.run([sys.executable,*cmd],stdout=f,stderr=subprocess.STDOUT,check=False)
        state['steps'].append({'step':label,'exit':proc.returncode})
        if proc.returncode:
            raise RuntimeError(label+' failed')

    try:
        step('full-suite',['-m','unittest','discover','-s','tests','-q'])
        step('founding-fairness',['tests/release_acceptance_founding_fairness.py',scenario.name])
        step('smoke',['timed_match.py','--scenario',scenario.name,'--smoke-seconds','180','--cadence','55','--folder',str(out/'smoke')])
        step('smoke-audit',['tests/release_acceptance_clock.py',str(out/'smoke'),'--source',str(root)])
        smoke=json.loads((out/'smoke-audit.log').read_text())
        if smoke['committed']!=3 or smoke['missed'] or smoke['status_counts']!={'accepted':12}:
            raise RuntimeError('Smoke did not establish twelve timely accepted local decisions')
        for n in a.presets:
            run=out/f'preset-{n}'
            step(f'run-{n}',['timed_match.py','--scenario',scenario.name,'--preset',str(n),'--folder',str(run)])
            step(f'audit-{n}',['tests/release_acceptance_clock.py',str(run),'--source',str(root),'--preset',str(n)])
        step('study-comparison',['tests/release_acceptance_study.py',*[str(out/f'preset-{n}'/'replay.json') for n in a.presets]])
    except BaseException as e:
        state['error']=str(e);write('stopped');raise
    write('sealed')


if __name__=='__main__':
    main()
