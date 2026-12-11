"""Verify final or rehearsal ZIP bytes, private labelling, and exact disk restores."""
import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import stat
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from release_acceptance_archive import read_bundle


def check(test,msg):
    if not test:
        raise ValueError(msg)


def file_sha(path):
    digest=hashlib.sha256()
    with path.open('rb') as fp:
        for block in iter(lambda:fp.read(1048576),b''):
            digest.update(block)
    return digest.hexdigest()


def audit(archive,source,presets,writer_cap):
    with ZipFile(archive) as z:
        names=z.namelist()
        check(len(names)==len(set(names)), 'Duplicate names in ZIP')
        for f in z.infolist():
            p=PurePosixPath(f.filename)
            check(not p.is_absolute() and '..' not in p.parts and '\\' not in f.filename and not stat.S_ISLNK(f.external_attr>>16),
                  'Unsafe archive entry')
        check(z.testzip() is None,'CRC mismatch')
        rows=z.read('SHA256SUMS.txt').decode().splitlines()
        hashes=dict(line.split('  ',1)[::-1] for line in rows)
        check(len(hashes)==len(rows) and set(hashes)==set(names)-{'SHA256SUMS.txt'},'Incorrect or incomplete manifest')
        for item,h in hashes.items():
            with z.open(item) as rd:
                digest=hashlib.sha256()
                for block in iter(lambda:rd.read(1048576),b''): digest.update(block)
                check(digest.hexdigest()==h,'ZIP bytes differ: '+item)
        m=json.loads(z.read('MANIFEST.json'))
        check('PRIVATE' in m.get('privacy','') and 'redacted' in m.get('privacy','') and 'privacy' in m,'Missing private exact label')
        check(any(k.startswith('archives/') for k in names) and not any('redact' in k.lower() for k in names),
              'Private rehearsal is misclassified or mixes separately deliverable redactions')
        for required in ('Founding-Lines-Studio-Candidate.html','Founding-Lines-Archive-Library.html','Founding-Lines-Study-Comparison.html'):
            check(required in names,'Missing expected standalone view: '+required)
        with TemporaryDirectory() as folder:
            p=Path(folder);z.extractall(p)
            checked={}
            for n in presets:
                raw=source/f'preset-{n}'/'replay.json'
                original=json.loads(raw.read_bytes())
                ix,replay=read_bundle(p/'archives'/f'preset-{n}','private-exact')
                check(replay==original,f'Restored {n} differs from original')
                declaration=[x for x in m['replays'] if x['name']==f'preset-{n}.json']
                check(len(declaration)==1 and declaration[0]['replay_sha256']==original['replay_sha256'],'Preset manifest replay mismatch')
                check(original['runtime']['timed']['schedule']['preset_minutes']==n and original['runtime']['timed']['sealed'],
                      'A smoke/old preset was substituted')
                checked[n]={'logical_replay_sha256':replay['replay_sha256'],'archive_canonical_sha256':ix['canonical_digest'],
                            'compressed_bytes':sum(z.getinfo(name).compress_size for name in names if name.startswith(f'archives/preset-{n}/')),
                            'chunk_count':len(ix['chunks'])}
        size=archive.stat().st_size
        return {'zip_sha256':file_sha(archive),'zip_bytes':size,'below_configured_byte_cap':size<=writer_cap,
                'configured_byte_cap':writer_cap,'verified_manifest_members':len(hashes),'archive_source_revision':m['revision'],
                'tracked_worktree_diff_at_build':m['tracked_worktree_diff'],'private_exact_restore':checked,
                'not_a_browser_receipt_or_external_transfer':True}


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('zip',type=Path)
    p.add_argument('runs',type=Path)
    p.add_argument('--presets',nargs='+',type=int,choices=(30,60,90),default=(30,60,90))
    p.add_argument('--byte-cap',type=int,default=20_000_000)
    a=p.parse_args()
    print(json.dumps(audit(a.zip,a.runs,a.presets,a.byte_cap),indent=2,sort_keys=True))
