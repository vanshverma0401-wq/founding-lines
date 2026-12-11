"""Validate four explicitly authorized local model snapshots; never downloads weights."""
from hashlib import sha256
from pathlib import Path
import json
import re

HEX=re.compile(r'^[0-9a-f]{64}$')
SLUG=re.compile(r'^[A-Za-z0-9][A-Za-z0-9_.-]{0,79}$')


def digest(path):
    h=sha256()
    with path.open('rb') as f:
        for b in iter(lambda:f.read(8<<20),b''):h.update(b)
    return h.hexdigest()


def load(path,model_dir):
    repo=Path(model_dir).resolve()
    raw=json.loads(Path(path).read_text())
    if type(raw) is not list or len(raw)!=4:
        raise ValueError('Provide four explicitly authorized local snapshots in seat rotation order')
    out={}
    for x in raw:
        if type(x) is not dict or set(x)!={'local_id','snapshot','label','sha256'} or any(type(v) is not str for v in x.values()):
            raise ValueError('Each roster entry must include local_id, snapshot, label, sha256')
        k=x['local_id']
        if not SLUG.fullmatch(k) or not HEX.fullmatch(x['sha256']) or not x['snapshot'].strip() or not x['label'].strip():
            raise ValueError('Invalid local model or SHA-256 value')
        p=repo/(k+'.gguf')
        if k in out or not p.is_file() or p.is_symlink() or p.resolve().parent!=repo:
            raise ValueError(f'Authorized model file missing or not a regular local file: {k}.gguf')
        if digest(p)!=x['sha256']:raise ValueError(f'Weight checksum mismatch for {k}.gguf')
        out[k]=dict(x)
    if len({x['snapshot'] for x in out.values()})!=4 or len({x['sha256'] for x in out.values()})!=4:
        raise ValueError('Study roster requires four distinct snapshot identities and distinct weight files')
    return out
