"""Back up reproducible Studio source, explicitly excluding keys and model weights."""
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
from hashlib import sha256
import argparse


def add_folder(out, root, prefix, patterns):
    for pattern in patterns:
        for p in sorted(root.glob(pattern)):
            if not p.is_file() or p.is_symlink():continue
            out[(Path(prefix)/p.relative_to(root)).as_posix()]=p


def build(root, output, freezes=()):
    root=root.resolve();base=root.parent;files={}
    add_folder(files,base,'civilization-simulation',['match.py','sim.py','models/*-manifest.json','replays/*.json'])
    add_folder(files,base/'v1','civilization-simulation/v1',
               ['engine.py','replays/scripted-v1.json','scenario.json','replays/live-v1.json','replays/smoke-v1.json'])
    add_folder(files,root,'civilization-simulation/completion',
               ['*.py','*.md','*.html','scenario*.json','tests/*.py','tests/*.mjs','spec/*.md','data/geography/*','replays/scripted-*.json',
                'replays/live-completion-*.json','replays/smoke-integrated*.json','replays/smoke-research-sandbox.json','replays/smoke-fork-after-turn10.json','replays/smoke-full-sandbox*.json',
                'replays/smoke-seat-assignment*.json','replays/manual-relay-test.json'])
    for freeze in freezes:
        add_folder(files,freeze,'civilization-simulation/'+freeze.name,
                    ['*.py','scenario*.json','probe-fixture.json'])
    if not files or any(n.endswith(('.gguf','.key','.env')) for n in files):raise ValueError('Unexpected backup scope')
    with ZipFile(output,'x',compression=ZIP_DEFLATED,compresslevel=9) as z:
        for n,p in sorted(files.items()):z.write(p,n)
        z.writestr('SHA256SUMS.txt',''.join(f'{sha256(p.read_bytes()).hexdigest()}  {n}\n' for n,p in sorted(files.items())))
    with ZipFile(output) as z:
        if z.testzip():raise ValueError('Backup CRC failure')
        for line in z.read('SHA256SUMS.txt').decode().splitlines():
            sha,file=line.split('  ',1)
            if sha256(z.read(file)).hexdigest()!=sha:raise ValueError(f'Backup contents changed: {file}')
    print(output,sha256(output.read_bytes()).hexdigest(),len(files))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('output',type=Path);p.add_argument('--freeze',nargs='*',type=Path,default=[])
    a=p.parse_args();build(Path(__file__).resolve().parent,a.output,a.freeze)
