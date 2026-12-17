"""Make a local private viewer candidate only after three independently audited Studio presets."""
from host_policy import receipt_host_trusted, studio_host_allowed
import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import shutil
import socket
import tempfile
from zipfile import ZipFile

from build_studio_candidate import build, ROOT
import replay_archive
import research_metrics

DURATIONS=(30,60,90)
EXAMPLES=('scripted-economic-openings.json','scripted-watershed-rights.json',
          'scripted-federation.json','scripted-crown-loss.json',
          'scripted-government-forms.json','scripted-service-continuity.json')

def read(path):
    return json.loads(path.read_bytes())

def collect(run, output):
    if not studio_host_allowed():
        raise ValueError('Use only Mac Studio')
    state=read(run/'status.json')
    if state.get('phase')!='sealed':
        raise ValueError('No sealed queue; leave the existing preview unchanged')
    inputs={}
    evidence=[ROOT.parent/'docs'/'release-evidence.md',run/'status.json',run/'founding-fairness.log',run/'full-suite.log']
    recorded_steps={x.get('step'):x.get('exit') for x in state.get('steps',[]) if isinstance(x,dict)}
    audited=['full-suite','founding-fairness','smoke','smoke-audit','study-comparison']
    audited.extend(f'{prefix}-{n}' for n in DURATIONS for prefix in ('run','audit'))
    if not receipt_host_trusted(state.get('host')) or any(recorded_steps.get(label)!=0 for label in audited):
        raise ValueError('Sealed queue is missing successful Studio stages')
    demos=[]
    for n in DURATIONS:
        src=run/f'preset-{n}'/'replay.json'
        audit=run/f'audit-{n}.log'
        r,a=read(src),read(audit)
        if (a['replay_sha256']!=r['replay_sha256'] or a['stage']!=f'{n}-minute-real-preset' or
            a['active_seconds']!=n*60 or not a['same_boot'] or a['paused_seconds']!=0 or
            a.get('real_seconds',0)<n*60 or a.get('committed',0)<={30:30,60:60,90:90}[n] or
            r.get('mode')!='timed-models'):
            raise ValueError(f'{n}-minute replay does not match its verified clock')
        inputs[n]=src;evidence.append(audit);demos.append(r)
    with tempfile.TemporaryDirectory(prefix='fl-release-local-') as tmp:
        tmp=Path(tmp)
        local=[]
        for n,src in inputs.items():
            dst=tmp/f'preset-{n}.json';shutil.copyfile(src,dst);local.append(dst)
        comparison=tmp/'timed-preset-comparison.json'
        report=research_metrics.compare(demos)
        if [r['replay_sha256'] for r in report['runs']] != [r['replay_sha256'] for r in demos]:
            raise ValueError('Study comparison inputs differ from sealed replay identities')
        comparison.write_text(json.dumps(report,indent=2,sort_keys=True)+'\n')
        research_metrics.export_csv(report,tmp/'timed-preset-comparison.csv')
        evidence.extend([comparison,tmp/'timed-preset-comparison.csv',run/'study-comparison.log'])
        # Pin only tracked authored release examples here. Other local evidence remains
        # private on the Studio and can be added once independently checked.
        digest=build(output,[ROOT/'replays'/n for n in EXAMPLES],local,evidence,
                     status='private-studio-preview-not-final-release')
        restored=tmp/'restored';restored.mkdir()
        with ZipFile(output) as z:
            for name in z.namelist():
                p=PurePosixPath(name)
                if p.is_absolute() or '..' in p.parts:
                    raise ValueError('Unsafe ZIP member')
            z.extractall(restored)
        for row in (restored/'SHA256SUMS.txt').read_text().splitlines():
            expected, name=row.split('  ',1)
            if hashlib.sha256((restored/name).read_bytes()).hexdigest()!=expected:
                raise ValueError('Extracted SHA256 differs: '+name)
        for (n,src),original in zip(inputs.items(),demos):
            reconstructed=replay_archive.verify(restored/'archives'/f'preset-{n}')
            if reconstructed!=original:
                raise ValueError(f'{n}-minute restored replay differs')
        return {'bundle':output.name,'sha256':digest,'timed_revision':state['commit'],
                'exact_restores':list(inputs),'browser_verified':False,
                'status':'Local candidate only; require extracted Chrome acceptance before delivery'}

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('runs',type=Path)
    p.add_argument('bundle',type=Path)
    a=p.parse_args()
    print(json.dumps(collect(a.runs.resolve(),a.bundle.resolve()),indent=2))
