"""Build a checksummed private checkpoint, not a release sign-off."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import tempfile
import zipfile
import experiment
import replay_archive

ROOT=Path(__file__).resolve().parent

def build(out,embeds,archives=(),evidence=(),status='development-checkpoint'):
    out=Path(out); out.parent.mkdir(parents=True,exist_ok=True)
    if out.exists():raise FileExistsError(out)
    all_paths=[Path(p) for p in [*embeds,*archives]]
    if len({p.name for p in all_paths})!=len(all_paths):raise ValueError('Duplicate replay names')
    manifest=[]
    with tempfile.TemporaryDirectory(prefix='.studio-candidate-',dir=out.parent) as tmp:
        root=Path(tmp)
        files={}; replays=[]
        for i,p in enumerate(all_paths):
            r=experiment.verify_replay(p)
            manifest.append({'name':p.name,'turns':len(r['turns']),'mode':r['mode'],'replay_sha256':r.get('replay_sha256'),
                             'scenario_sha256':r.get('scenario_sha256'),'storage':'embed' if i<len(embeds) else 'exact-archive'})
            if i<len(embeds):
                replays.append(r); files['examples/'+p.name]=p
            else:
                key=Path('archives')/p.stem
                archive_root=root/key
                replay_archive.write(r,archive_root)
                files.update({str(key/f.name):f for f in archive_root.iterdir()})
        template=(ROOT/'viewer-v1.template.html').read_text()
        token='__V1_REPLAYS__'
        if template.count(token)!=1:raise ValueError('Invalid viewer token')
        payload=json.dumps(replays,ensure_ascii=True,separators=(',',':')).replace('<',r'\u003c')
        if len(payload)>20*1024*1024:raise ValueError('Use an indexed archive instead of embedding this replay')
        revision=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()
        state=subprocess.check_output(['git','status','--porcelain','--untracked-files=no'],cwd=ROOT,text=True).strip()
        def add(name,data):
            p=root/name;p.write_text(data);files[name]=p
        add('Founding-Lines-Studio-Candidate.html',template.replace(token,payload))
        files['Founding-Lines-Archive-Library.html']=ROOT/'archive-viewer.html'
        files['Founding-Lines-Study-Comparison.html']=ROOT/'study-viewer.html'
        files.update({'scenarios/'+p.name:p for p in ROOT.glob('scenario-*.json')})
        for p in evidence:
            p=Path(p);name='evidence/'+p.name
            if name in files:raise ValueError('Duplicate evidence filename')
            files[name]=p
        add('MANIFEST.json',json.dumps({'schema':'founding-lines/studio-checkpoint/1','status':status,'revision':revision,
                                      'tracked_worktree_diff':bool(state),'viewer_template_sha256':sha256(template.encode()).hexdigest(),
                                      'privacy':'PRIVATE exact examples and archives; do not redistribute as redacted.',
                                      'replays':manifest},indent=2)+'\n')
        add('START-HERE.md','''# Founding Lines · Studio development checkpoint

This archive is **private** and is **not a final release**. It may contain exact research observations and decisions.

1. Unzip and open **Founding-Lines-Studio-Candidate.html** in Chrome for authored examples and the main world viewer.
2. If the bundle contains indexed archives, open **Founding-Lines-Archive-Library.html** and use **Archive folder** to select one extracted folder inside archives. Use the timeline to seek; checksums are verified as each chunk is read.
3. Open **Founding-Lines-Study-Comparison.html** and select **evidence/timed-preset-comparison.json** if present to compare recorded opportunities and outcomes. The three different duration presets are descriptive, not a controlled ranking.
4. The scenario/clock settings, actual evidence, original model labels and known gaps are recorded separately. An authored replay proves mechanics; it is not free play. A smoke does not count as a full-duration test.
''')
        sums=''.join(f'{sha256(path.read_bytes()).hexdigest()}  {name}\n' for name,path in sorted(files.items()))
        ztmp=root/'candidate.zip'
        with zipfile.ZipFile(ztmp,'w',zipfile.ZIP_DEFLATED,compresslevel=6) as z:
            for name,path in sorted(files.items()):z.write(path,name)
            z.writestr('SHA256SUMS.txt',sums)
        with zipfile.ZipFile(ztmp) as z:
            if z.testzip() or set(z.namelist())!=set(files)|{'SHA256SUMS.txt'}:raise ValueError('ZIP integrity failure')
            for line in sums.splitlines():
                digest,name=line.split('  ',1)
                if sha256(z.read(name)).hexdigest()!=digest:raise ValueError(f'ZIP member hash mismatch: {name}')
        ztmp.rename(out)
    return sha256(out.read_bytes()).hexdigest()

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output',required=True,type=Path)
    p.add_argument('--examples',nargs='+',required=True,type=Path)
    p.add_argument('--archives',nargs='*',default=[],type=Path)
    p.add_argument('--evidence',nargs='*',default=[],type=Path)
    a=p.parse_args()
    print(build(a.output,a.examples,a.archives,a.evidence))
