"""Verify and embed both replay formats; package after release checks."""
import argparse
import json
from pathlib import Path
import sys
from zipfile import ZIP_DEFLATED, ZipFile

ROOT=Path(__file__).resolve().parent
BASE=ROOT.parent
import engine
sys.path.append(str(BASE))
from sim import verify as legacy_verify

def parsed_replays(paths):
    all_replays=[]
    for p in paths:
        p=Path(p)
        data=json.loads(p.read_text())
        v=data.get('schema_version')
        (engine.verify if v==2 else legacy_verify)(data)
        all_replays.append(data)
    return all_replays

def build(paths):
    all_replays=parsed_replays(paths)
    body=json.dumps(all_replays,ensure_ascii=True,separators=(',',':')).replace('<',r'\u003c')
    tpl=(ROOT/'viewer-v1.template.html').read_text()
    token='__V1_REPLAYS__'
    if tpl.count(token)!=1: raise ValueError('One inline payload token expected')
    viewer=ROOT/'dist'/'Founding-Lines-V1.html'
    viewer.parent.mkdir(exist_ok=True)
    viewer.write_text(tpl.replace(token,body),encoding='utf-8')
    print(f'{viewer.name}: {len(all_replays)} verified replays, {viewer.stat().st_size:,} bytes')

def bundle(paths):
    out=ROOT/'dist'/'Founding-Lines-V1.zip'
    members={f'replays/{Path(p).name}':Path(p) for p in paths}
    members.update({
      'Founding-Lines-V1.html':ROOT/'dist'/'Founding-Lines-V1.html',
      'START-HERE.md':BASE/'README.md',
      'Verification.md':ROOT/'dist'/'Verification.md',
      'Reproducibility.json':ROOT/'dist'/'Reproducibility.json',
      'scenario.json':ROOT/'scenario.json',
      'Long-Run-Pins.json':ROOT/'manifests'/'long-run-pins.json',
    })
    for f in (ROOT/'dist').glob('*.png'): members['screenshots/'+f.name]=f
    with ZipFile(out,'w',ZIP_DEFLATED,compresslevel=9) as z:
        for name,path in sorted(members.items()): z.write(path,name)
    with ZipFile(out) as z:
        assert z.testzip() is None
        assert z.read('Founding-Lines-V1.html')==members['Founding-Lines-V1.html'].read_bytes()
        assert set(z.namelist())==set(members)
    print(f'{out.name}: {len(members)} members checked, {out.stat().st_size:,} bytes')

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--bundle',action='store_true')
    p.add_argument('paths',nargs='+')
    a=p.parse_args()
    if a.bundle: bundle(a.paths)
    else: build(a.paths)
