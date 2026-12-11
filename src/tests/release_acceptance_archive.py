"""Check detached chunk packs for exact private restore and physical redaction."""
import argparse
import hashlib
import json
from pathlib import Path
import re

ALLOWED_TILE = re.compile(r't-[0-9]{2,4}-[0-9]{2,4}')
ALLOWED_SEAT = set('abcd')
STATUSES = {'planted','growing','ready','harvested','fallow','training','moving',
            'dry','irrigated','watered','tended','guarding'}
KINDS = {
    'field_planted','field_tended','field_harvested','project_completed','project_started',
    'cargo_dispatched','cargo_delivered','freight_dispatched','freight_delivered',
    'group_moved','group_recruited','group_trained','contested','contest_defended','expanded',
    'road_built','port_opened','settlement_founded','settlement_grown','scout_moved',
    # the engine's own names for public map changes; kept here by hand, separately from replay_archive.py
    'road_completed','road_worn','colony_founded','group_guarding','group_disbanded','port_closed','port_reopened'
}
TERRAIN = {'grass','forest','hill','hills','water','plains','mountain','coast','wetland','ridge','river'}


def sha(data): return hashlib.sha256(data).hexdigest()


def fail_unless(test, label):
    if not test:
        raise ValueError(label)


def canonical(obj):
    return (json.dumps(obj, ensure_ascii=True, sort_keys=True, separators=(',', ':'), allow_nan=False)+'\n').encode()


def read_bundle(folder, classification):
    m = json.loads((folder / 'manifest.json').read_bytes())
    fail_unless(m['classification'] == classification and m['schema'] == 'founding-lines/chunked-replay/1', 'Manifest classification mismatch')
    fields = {'schema','classification','header','turn_count','chunks','canonical_digest','header_sha256'}
    fail_unless(set(m) in (fields, fields | {'header_file'}), 'Unexpected manifest fields')
    fail_unless(sha(canonical(m['header']))==m['header_sha256'], 'Header bytes do not match canonical digest')
    expected_files = {'manifest.json'}
    if 'header_file' in m:
        h = folder / 'header.json'
        fail_unless(m['header_file'] == 'header.json' and not h.is_symlink(), 'Unexpected standalone header')
        fail_unless(h.read_bytes() == canonical(m['header']), 'Standalone header mismatch')
        expected_files.add('header.json')
    turns, pos = [], 1
    for ref in m['chunks']:
        fail_unless(set(ref)=={'file','first','last','size','sha256'}, 'Unexpected index fields')
        fail_unless(ref['first']==pos and ref['file']==f'rounds-{pos:05d}.json', 'Passed an unexpected index/filename')
        path=folder/ref['file']
        fail_unless(not path.is_symlink(), 'Symlink in archive chunk')
        raw=path.read_bytes()
        fail_unless(len(raw)==ref['size'] and sha(raw)==ref['sha256'], 'Archive chunk byte mismatch')
        batch=json.loads(raw)
        fail_unless([x['turn'] for x in batch]==list(range(pos, ref['last']+1)), 'Archive chunk order mismatch')
        pos=ref['last']+1
        turns.extend(batch)
    fail_unless(set(x.name for x in folder.iterdir()) == expected_files | {c['file'] for c in m['chunks']}, 'Unindexed file in archive')
    fail_unless(len(turns)==m['turn_count'], 'Incomplete index')
    all_data={**m['header'], 'turns':turns}
    fail_unless(sha(canonical(all_data))==m['canonical_digest'], 'Archive digest mismatch')
    return m, all_data


def audit_public(p):
    fail_unless(set(p)=={'title','mode','schema_version','scope','tiles','initial','turns'}, 'Unexpected public header fields')
    fail_unless(p['title']=='Founding Lines • spectator export' and p['schema_version']==1 and p['mode']=='public-map-only', 'Unpinned public header text')
    fail_unless(p['scope']=='Omniscient fictional map and allowlisted public events; no seat perspective or private data.', 'Unpinned public scope text')
    def tid(x): return type(x) is str and ALLOWED_TILE.fullmatch(x)
    for t in p['tiles']:
        fail_unless(set(t)=={'id','x','y','terrain'} and tid(t['id']) and t['terrain'] in TERRAIN and type(t['x']) is type(t['y']) is int, 'Public tile not allowlisted')
    for t in p['turns']:
        fail_unless(set(t)=={'turn','season','after','events'} and type(t['turn']) is int and (t['season'] is None or isinstance(t['season'], str) and re.fullmatch(r'(?:Spring|Summer|Autumn|Winter) · Year [0-9]{1,4}', t['season'])), 'Unexpected public turn fields')
        for e in t['events']:
            fail_unless(e['kind'] in KINDS and set(e)<={'kind','seat','target_seat','tile','target_tile'}, 'Private/custom event fields survived redaction')
            fail_unless(all(e[k] in ALLOWED_SEAT for k in set(e)&{'seat','target_seat'}), 'Public event seat outside allowlist')
            fail_unless(all(tid(e[k]) for k in set(e)&{'tile','target_tile'}),'Public tile outside allowlist')
    for state in [p['initial'], *(x['after'] for x in p['turns'])]:
        fail_unless(set(state)=={'ownership','seats','settlements','fields','units'}, 'Private state branches survived')
        fail_unless(all(tid(k) and v in ALLOWED_SEAT for k,v in state['ownership'].items()), 'Public owner outside allowlist')
        fail_unless(all(k in ALLOWED_SEAT and set(v)<={'workers','population'} and all(type(x) is int for x in v.values()) for k,v in state['seats'].items()), 'Private seat data survived')
        for name, fields in {'settlements':{'level','population'},'fields':{'status','progress','water'},'units':{'status','members'}}.items():
            for item in state[name]:
                fail_unless({'tile','seat'} <= set(item) <= {'tile','seat'}|fields and tid(item['tile']) and item['seat'] in ALLOWED_SEAT, 'Public entity outside allowlist')
                fail_unless(all(type(item[k]) is int and 0<=item[k]<=10000000 or type(item[k]) is str and item[k] in STATUSES for k in set(item)&fields), 'Unvetted entity data survived')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('archive',type=Path)
    p.add_argument('--private-original',type=Path)
    args=p.parse_args()
    mode='private-exact' if args.private_original else 'public-map-only'
    manifest,data=read_bundle(args.archive,mode)
    if args.private_original:
        fail_unless(data==json.loads(args.private_original.read_bytes()), 'Private restore not equal to the original JSON')
    else:
        audit_public(data)
    print(json.dumps({'mode':mode,'turns':len(data['turns']),'chunks':len(manifest['chunks']),
                      'manifest_sha256':sha((args.archive/'manifest.json').read_bytes()),'canonical_digest':manifest['canonical_digest']},indent=2))
