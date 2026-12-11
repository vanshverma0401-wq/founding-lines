"""Chunked replay archive, independently verifiable exact and public projections."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import tempfile

SCHEMA='founding-lines/chunked-replay/1'
MAX_CHUNK=128*1024*1024
MAX_TURNS=5000
SEATS=set('abcd')
TILE=re.compile(r't-[0-9]{2,4}-[0-9]{2,4}')
IDENT=re.compile(r'[A-Za-z0-9_-]{1,48}')
PUBLIC_EVENTS={
    'field_planted','field_tended','field_harvested','project_completed','project_started',
    'cargo_dispatched','cargo_delivered','freight_dispatched','freight_delivered',
    'group_moved','group_recruited','group_trained','contested','contest_defended','expanded',
    'road_built','port_opened','settlement_founded','settlement_grown','scout_moved',
    # The names the engine records for these public map changes. project_started, road_built,
    # settlement_founded and settlement_grown above are never recorded by this engine, so without the
    # names below a spectator copy never showed a finished or worn road, a founded colony, a guarding
    # or disbanded group, or a port closing and reopening. Each is a change any town can see on the map.
    'road_completed','road_worn','colony_founded','group_guarding','group_disbanded','port_closed','port_reopened',
}
ENGINE_MAP_EVENTS=frozenset({'road_completed','road_worn','colony_founded','group_guarding','group_disbanded','port_closed','port_reopened'})
PUBLIC_ENTITIES={
    'settlements':('tile','seat','level','population'),
    'fields':('tile','seat','status','progress','water'),
    'units':('tile','seat','status','members'),
}

def encode(d):
    return (json.dumps(d,ensure_ascii=True,sort_keys=True,separators=(',',':'),allow_nan=False)+'\n').encode()

def digest(raw): return sha256(raw).hexdigest()

def _board_state(s):
    # Public export is a map-only omniscient projection, never a representation of a model POV.
    # No user/model-authored labels, notes, observations, orders, provider metadata or raw values.
    out={'ownership':{k:v for k,v in s.get('ownership',{}).items() if TILE.fullmatch(k) and v in SEATS},
         'seats':{k:{a:v[a] for a in ('population','workers') if type(v.get(a)) is int}
                  for k,v in s.get('seats',{}).items() if k in SEATS}}
    # 'tended' (a field) and 'guarding' (a group) are engine statuses; they used to be dropped.
    statuses={'planted','growing','ready','harvested','fallow','training','moving','dry','irrigated','watered','tended','guarding'}
    for name,keys in PUBLIC_ENTITIES.items():
        rows=s.get(name,{})
        out[name]=[]
        for v in (rows.values() if isinstance(rows,dict) else rows):
            if not isinstance(v.get('tile'),str) or not TILE.fullmatch(v['tile']) or v.get('seat') not in SEATS: continue
            record={k:v[k] for k in ('tile','seat')}
            for k in keys[2:]:
                value=v.get(k)
                if type(value) is int and 0<=value<=10000000 or isinstance(value,str) and value in statuses:
                    record[k]=value
            out[name].append(record)
    return out

def _public_event(e):
    if (e.get('kind') not in PUBLIC_EVENTS
            or any(e.get(k) not in (None,'public') for k in ('visibility','privacy'))
            or any(k in e for k in ('private_to','visible_to','audience','recipient','participants'))):
        return None
    # Never copy a message body or event-specific text, even when the kind is public.
    return {k:v for k,v in e.items() if
           k=='kind' or k in ('seat','target_seat') and isinstance(v,str) and v in SEATS or
           k in ('tile','target_tile') and isinstance(v,str) and TILE.fullmatch(v)}

def public_projection(data):
    h={'title':'Founding Lines • spectator export','mode':'public-map-only','schema_version':1,
       'scope':'Omniscient fictional map and allowlisted public events; no seat perspective or private data.',
       'tiles':[{k:t[k] for k in ('id','x','y','terrain')} for t in data['tiles']
                 if TILE.fullmatch(t['id']) and type(t['x']) is int and type(t['y']) is int and t['terrain'] in
                 {'grass','forest','hill','hills','water','plains','mountain','coast','wetland','ridge','river'}],
       'initial':_board_state(data['initial'])}
    turns=[{'turn':t['turn'],'season':t['season'] if isinstance(t['season'],str) and re.fullmatch(r'(?:Spring|Summer|Autumn|Winter) · Year [0-9]{1,4}',t['season']) else None,
            'after':_board_state(t['after']),'events':[x for e in t['events'] if (x:=_public_event(e))]}
           for t in data['turns']]
    return h,turns

def write(data, dest, *, public=False, batch=8):
    if not 1<=batch<=64 or len(data['turns'])>MAX_TURNS: raise ValueError('archive size invalid')
    dest=Path(dest)
    if dest.exists(): raise FileExistsError(dest)
    dest.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.fl-archive-',dir=dest.parent) as tmp:
        root=Path(tmp)/'data';root.mkdir(mode=0o700)
        if public: h,turns=public_projection(data)
        else: h={k:v for k,v in data.items() if k!='turns'};turns=data['turns']
        index={'schema':SCHEMA,'classification':'public-map-only' if public else 'private-exact',
               'header':h,'turn_count':len(turns),'chunks':[],'canonical_digest':digest(encode({**h,'turns':turns}))}
        raw_header=encode(h)
        index['header_sha256']=digest(raw_header)
        index['header_file']='header.json'
        (root/index['header_file']).write_bytes(raw_header)
        for i in range(0,len(turns),batch):
            file=f'rounds-{i+1:05d}.json';chunk=turns[i:i+batch];raw=encode(chunk)
            if len(raw)>MAX_CHUNK: raise ValueError('chunk size invalid')
            (root/file).write_bytes(raw)
            index['chunks'].append(dict(file=file,first=i+1,last=i+len(chunk),size=len(raw),sha256=digest(raw)))
        (root/'manifest.json').write_bytes(encode(index))
        verify(root)
        root.rename(dest)
    return index

def manifest(root):
    root=Path(root)
    p=root/'manifest.json'
    if p.is_symlink() or p.stat().st_size>MAX_CHUNK:raise ValueError('invalid manifest')
    m=json.loads(p.read_bytes())
    if m.get('schema')!=SCHEMA or m.get('classification') not in ('public-map-only','private-exact'):raise ValueError('unknown archive schema')
    if type(m.get('turn_count')) is not int or not 0<=m['turn_count']<=MAX_TURNS:raise ValueError('invalid turn count')
    if digest(encode(m['header']))!=m.get('header_sha256'):raise ValueError('header digest mismatch')
    if 'header_file' in m:
        if m['header_file']!='header.json':raise ValueError('invalid header reference')
        h=root/'header.json'
        if h.is_symlink() or h.stat().st_size>MAX_CHUNK or digest(h.read_bytes())!=m['header_sha256']:
            raise ValueError('standalone header digest mismatch')
    n=1
    for c in m['chunks']:
        if c['file']!=f'rounds-{n:05d}.json' or c['first']!=n or type(c['last']) is not int or not n<=c['last']<=min(n+63,m['turn_count']):
            raise ValueError('invalid chunk index')
        n=c['last']+1
    if n-1!=m['turn_count']:raise ValueError('incomplete chunk index')
    return m

def _chunk(root,c):
    p=Path(root)/c['file']
    if p.is_symlink() or not 0<p.stat().st_size==c['size']<=MAX_CHUNK:raise ValueError('chunk size invalid')
    raw=p.read_bytes()
    if digest(raw)!=c['sha256']:raise ValueError('chunk digest mismatch')
    x=json.loads(raw)
    if not isinstance(x,list) or [t['turn'] for t in x]!=list(range(c['first'],c['last']+1)):raise ValueError('out of order turns')
    return x

def read_turn(root,n):
    m=manifest(root)
    if type(n) is not int or not 1<=n<=m['turn_count']:raise ValueError('unknown turn')
    c=next(c for c in m['chunks'] if c['first']<=n<=c['last'])
    return _chunk(root,c)[n-c['first']]

def verify(root):
    m=manifest(root)
    data={**m['header'],'turns':[turn for c in m['chunks'] for turn in _chunk(root,c)]}
    if digest(encode(data))!=m['canonical_digest']:raise ValueError('archive canonical digest mismatch')
    return data

def main():
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest='command',required=True)
    out=sub.add_parser('write');out.add_argument('replay',type=Path);out.add_argument('dir',type=Path);out.add_argument('--public',action='store_true')
    get=sub.add_parser('restore');get.add_argument('dir',type=Path);get.add_argument('destination',type=Path)
    get=sub.add_parser('seek');get.add_argument('dir',type=Path);get.add_argument('turn',type=int)
    a=p.parse_args()
    if a.command=='write':
        import experiment
        data=experiment.verify_replay(a.replay)
        m=write(data,a.dir,public=a.public);print(m['classification'],m['turn_count'],m['canonical_digest'])
    elif a.command=='restore':
        restored=verify(a.dir)
        with a.destination.open('xb') as f: f.write(encode(restored))
    else: print(encode(read_turn(a.dir,a.turn)).decode(),end='')

if __name__=='__main__': main()
