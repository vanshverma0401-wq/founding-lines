"""Build a standalone offline checkpoint without touching the delivered V1."""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import zipfile
import engine
import experiment

ROOT=Path(__file__).resolve().parent
TEMPLATE=ROOT/'viewer-v1.template.html'
DIST=ROOT/'dist'
VIEW='Founding-Lines-Completion-Checkpoint.html'
ZIP='Founding-Lines-Completion-Checkpoint.zip'
V1=ROOT.parent/'v1'
BASE=ROOT.parent


def script_legacy(p):
    subprocess.run([__import__('sys').executable,'-c',
                    'import sim,json,sys; sim.verify(json.load(open(sys.argv[1])))',
                    str(p.resolve())],cwd=BASE,check=True)


def build(paths):
    data=[]
    names=set()
    for p in paths:
        if p.name in names:
            raise ValueError('Replay filenames must be unique')
        names.add(p.name)
        r=json.loads(p.read_text())
        if r.get('schema_version')==1: script_legacy(p)
        else: experiment.verify_replay(p)
        data.append(r)
    tpl=TEMPLATE.read_text();token='__V1_REPLAYS__'
    if tpl.count(token)!=1: raise ValueError('Single replay payload token required')
    payload=json.dumps(data,ensure_ascii=True,separators=(',',':')).replace('<',r'\u003c')
    DIST.mkdir(exist_ok=True)
    output=DIST/VIEW
    output.write_text(tpl.replace(token,payload),encoding='utf-8')
    return output


def bundle(paths,extra,imports=()):
    build(paths)
    members={'README.md':BASE/'README.md','LICENSE':BASE/'LICENSE','CONTRIBUTIONS.md':BASE/'CONTRIBUTIONS.md',
             'docs/technical-report.md':BASE/'docs/technical-report.md',
             'docs/release-evidence.md':BASE/'docs/release-evidence.md',
             'docs/reproducibility.md':BASE/'docs/reproducibility.md',
             VIEW:DIST/VIEW, 'scenarios/scenario-completion.json':ROOT/'scenario-completion.json'}
    for scenario in ROOT.glob('scenario-*.json'):members['scenarios/'+scenario.name]=scenario
    for geo in (ROOT/'data'/'geography').glob('*'):
        if geo.is_file() and not geo.is_symlink():members['geography/'+geo.name]=geo
    members.update({f'replays/{p.name}':p for p in paths})
    for p in imports:
        experiment.verify_replay(p)
        name=f'imports/{p.name}'
        if name in members:raise ValueError('Duplicate import '+name)
        members[name]=p
    for p in extra:
        if p.suffix.lower()=='.png': name='screenshots/'+p.name
        elif p.suffix.lower()=='.csv': name='metrics/'+p.name
        else: name=p.name
        if name in members: raise ValueError('Duplicate ZIP member '+name)
        members[name]=p
    hashes=''.join(f'{sha256(p.read_bytes()).hexdigest()}  {name}\n'
                   for name,p in sorted(members.items()))
    output=DIST/ZIP
    with zipfile.ZipFile(output,'w',zipfile.ZIP_DEFLATED,compresslevel=9) as z:
        for name,path in sorted(members.items()): z.write(path,name)
        z.writestr('SHA256SUMS.txt',hashes)
    with zipfile.ZipFile(output) as z:
        if z.testzip() is not None or set(z.namelist()) != set(members)|{'SHA256SUMS.txt'}:
            raise ValueError('ZIP verification failed')
        for line in hashes.splitlines():
            digest,name=line.split('  ',1)
            if sha256(z.read(name)).hexdigest()!=digest:
                raise ValueError('Read-back hash failed: '+name)
    return output


if __name__=='__main__':
    p=ArgumentParser(description=__doc__);p.add_argument('replays',nargs='+',type=Path)
    p.add_argument('--zip',action='store_true');p.add_argument('--extra',nargs='*',type=Path,default=[])
    p.add_argument('--imports',nargs='*',type=Path,default=[])
    a=p.parse_args();out=bundle(a.replays,a.extra,a.imports) if a.zip else build(a.replays)
    print(out,sha256(out.read_bytes()).hexdigest())
