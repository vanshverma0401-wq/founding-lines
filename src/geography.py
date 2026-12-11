"""Illustrative Earth coastline import and separate fictional civilian freight routing.

There is intentionally no dependency on the Riven Vale engine, any model or a unit.
Earth coordinates never set real route durations or historical parameters.
"""
from __future__ import annotations

from collections import defaultdict
from heapq import heappop, heappush
from pathlib import Path
import argparse
import hashlib
import itertools
import json
import math

FORMAT = 'illustrative-coastline/1'
LAND = {'plains', 'forest', 'ridge'}
MODES = ('road', 'river', 'sea')
SEASONS = ('spring', 'summer', 'autumn', 'winter')
ROAD_BASE = {'plains':1, 'forest':2, 'ridge':3}
ROAD_SURCHARGE = {'spring':1, 'summer':0, 'autumn':0, 'winter':1}
RIVER_SURCHARGE = {'spring':0, 'summer':1, 'autumn':0, 'winter':None}
SEA_SURCHARGE = {'spring':1, 'summer':0, 'autumn':1, 'winter':2}
TRANSFER = 1

PROMPT = ("Civilian freight: roads connect adjacent land, navigable river reaches have direction-dependent "
          "cost and close in winter, and sea freight advances over adjacent sea tiles. Only a recorded open "
          "port with a listed berth transfers cargo between land and water. Seasonal durations are fictional "
          "turns; plan under the announced season and usable edges, then freeze the quoted steps.")


def canonical_hash(obj):
    return hashlib.sha256(json.dumps(obj,sort_keys=True,separators=(',',':'),ensure_ascii=True,allow_nan=False).encode()).hexdigest()


def cell_id(x,y):
    return f't-{x:02d}-{y:02d}'


def num(v,lo,hi):
    return type(v) in (int,float) and lo<=v<=hi and math.isfinite(v)


def checked_bbox(box):
    if type(box) not in (tuple,list) or len(box)!=4:
        raise ValueError('bbox must contain west, south, east, and north')
    w,s,e,n=box
    if not (num(w,-180,180) and num(e,-180,180) and num(s,-90,90) and num(n,-90,90) and w<e and s<n):
        raise ValueError('bbox must be valid and cannot cross the antimeridian')
    # Work in reproducible exact input values within ordinary regional ranges.
    return tuple(float(x) for x in (w,s,e,n))


def _ring(points):
    if not isinstance(points,(list,tuple)) or len(points)<4:
        raise ValueError('a polygon ring requires at least four positions')
    result=[]
    for p in points:
        if not isinstance(p,(list,tuple)) or len(p)<2 or not num(p[0],-180,180) or not num(p[1],-90,90):
            raise ValueError('positions must be valid longitude and latitude')
        result.append((p[0],p[1]))
    if result[0]!=result[-1] or len(set(result[:-1]))<3:
        raise ValueError('a ring must be closed and have three distinct vertices')
    if abs(sum(a*d-c*b for (a,b),(c,d) in zip(result,result[1:])))<1e-12:
        raise ValueError('polygon ring has no measurable area')
    return result


def _source_geometries(geo):
    if not isinstance(geo,dict):
        raise ValueError('expected a GeoJSON object')
    kind=geo.get('type')
    if kind=='FeatureCollection':
        if not isinstance(geo.get('features'),list):
            raise ValueError('FeatureCollection needs a feature list')
        for f in geo['features']:
            yield from _source_geometries(f)
    elif kind=='Feature':
        yield from _source_geometries(geo.get('geometry'))
    elif kind in ('Polygon','MultiPolygon'):
        raw=geo.get('coordinates')
        if not isinstance(raw,list) or not raw:
            raise ValueError('coordinates must be a nonempty list')
        polys=[raw] if kind=='Polygon' else raw
        for p in polys:
            if not isinstance(p,list) or not p:
                raise ValueError('polygon requires an outer ring')
            yield [_ring(r) for r in p]
    else:
        raise ValueError('only Polygon and MultiPolygon land geometries are supported')


def _ring_has(x,y,ring):
    # Interior-only parity with a deterministic closed boundary.
    crossing=False
    for (a,b),(c,d) in zip(ring,ring[1:]):
        col=(c-a)*(y-b)-(d-b)*(x-a)
        if abs(col)<1e-12 and min(a,c)<=x<=max(a,c) and min(b,d)<=y<=max(b,d):
            return True
        if (b>y)!=(d>y):
            pivot=(c-a)*(y-b)/(d-b)+a
            if x<pivot:crossing=not crossing
    return crossing


def rasterize(geo,bbox,width,height):
    """Classify rectangular cell centers as land or ocean; holes remain water.

    This regional equirectangular picture is not appropriate for area measurements,
    historical simulation, political inference, navigation, or real-world routing.
    """
    w,s,e,n=checked_bbox(bbox)
    if any(type(v) is not int or not 2<=v<=120 for v in (width,height)):
        raise ValueError('width and height must be integers in the range 2–120')
    pieces=[]
    for p in _source_geometries(geo):
        xx,yy=zip(*p[0]); ext=(min(xx),min(yy),max(xx),max(yy))
        if ext[0]>e or ext[2]<w or ext[1]>n or ext[3]<s:
            continue
        pieces.append((p,ext))
    if not pieces:
        raise ValueError('no source land polygons intersect these bounds')
    def contains(x,y):
        for p,(w0,s0,e0,n0) in pieces:
            if w0<=x<=e0 and s0<=y<=n0 and _ring_has(x,y,p[0]) and not any(_ring_has(x,y,hole) for hole in p[1:]):
                return True
        return False
    ground=set()
    for yy in range(height):
        for xx in range(width):
            if contains(w+(xx+.5)*(e-w)/width,n-(yy+.5)*(n-s)/height):
                ground.add((xx,yy))
    result=[]
    for yy in range(height):
        for xx in range(width):
            loc=(xx,yy)
            neighbors={(xx+1,yy),(xx-1,yy),(xx,yy+1),(xx,yy-1)}
            ocean_adjacent=any(k not in ground and 0<=k[0]<width and 0<=k[1]<height for k in neighbors)
            result.append({'id':cell_id(xx,yy),'x':xx,'y':yy,'terrain':'plains' if loc in ground else 'sea',
                           'coast':loc in ground and ocean_adjacent})
    body={'schema':FORMAT,'projection':'regional equirectangular, north up','bbox':[w,s,e,n],
          'width':width,'height':height,'tiles':result,
          'interpretation':'coastline silhouette only; no elevation, rivers, or historical calibration'}
    return {**body,'grid_sha256':canonical_hash(body)}


def plan_tiles(tiles):
    index={};positions={}
    if not isinstance(tiles,(list,tuple)):
        raise ValueError('tiles must be a list')
    for t in tiles:
        if not isinstance(t,dict) or not isinstance(t.get('id'),str) or not t['id'] or '@' in t['id']:
            raise ValueError('tile ID must be nonempty and cannot contain @')
        pos=(t.get('x'),t.get('y'))
        if any(type(k) is not int or k<0 for k in pos) or pos in positions or t['id'] in index:
            raise ValueError('tile IDs and nonnegative integer positions must be unique')
        if not isinstance(t.get('terrain'),str) or t['terrain'] not in LAND|{'river','sea'}:
            raise ValueError('tile terrain is not supported')
        positions[pos]=t['id'];index[t['id']]={k:t[k] for k in ('id','x','y','terrain')}
    return index,positions


def _adj(index,a,b):
    if a not in index or b not in index:return False
    return abs(index[a]['x']-index[b]['x'])+abs(index[a]['y']-index[b]['y'])==1


def edge_id(mode,a,b):
    return mode+':'+'@'.join(sorted((a,b)))


def _mode(terrain):
    return 'road' if terrain in LAND else terrain


def plan_routes(tiles,roads=(),rivers=(),ports=()):
    """Validate an opt-in fictional transport graph; records never refer to units.

    Roads use {id?, a, b, open?}; river reaches use {id?, from, to, open?},
    where from → to is downstream. Ports use {id, land, berths: [tile IDs], open?}.
    An uncharted lake or its shoreline is not implicitly a river or port.
    """
    index,pos=plan_tiles(tiles)
    road_map={};river_map={};port_map={}
    def is_open(row):
        if type(row.get('open',True)) is not bool:raise ValueError('open flag must be a boolean')
        return row.get('open',True)
    for mode,rows,own,ends in (('road',roads,road_map,('a','b')),('river',rivers,river_map,('from','to'))):
        for row in rows:
            if not isinstance(row,dict):raise ValueError('route edge must be an object')
            a,b=(row.get(k) for k in ends)
            if not isinstance(a,str) or not isinstance(b,str) or not _adj(index,a,b):
                raise ValueError(f'{mode} links must use adjacent existing tiles')
            if any(_mode(index[k]['terrain'])!=mode for k in (a,b)):
                raise ValueError(f'{mode} links cross invalid terrain')
            eid=edge_id(mode,a,b)
            if row.get('id',eid)!=eid or eid in own:
                raise ValueError(f'{mode} ID must be canonical and unique')
            own[eid]={'id':eid,'a':a,'b':b,'open':is_open(row)}
    connected_river={k for row in river_map.values() for k in (row['a'],row['b'])}
    for port in ports:
        if not isinstance(port,dict):raise ValueError('port must be an object')
        pid=port.get('id');land=port.get('land');berths=port.get('berths')
        if not isinstance(pid,str) or not pid or '@' in pid or pid in port_map:
            raise ValueError('ports require distinct nonempty IDs')
        if not isinstance(land,str) or land not in index or index[land]['terrain'] not in LAND:
            raise ValueError('the port must stand on land')
        if not isinstance(berths,list) or not berths or any(not isinstance(x,str) for x in berths) or len(set(berths))!=len(berths):
            raise ValueError('each port needs unique water berth IDs')
        for x in berths:
            if not _adj(index,land,x) or (index[x]['terrain']!='sea' and x not in connected_river):
                raise ValueError('port berths must be adjacent sea or connected navigable river')
        port_map[pid]={'land':land,'berths':sorted(berths),'open':is_open(port)}
    return index,pos,road_map,river_map,port_map


def quote(transport,start,finish,season,*,closed_edges=(),visibility=None):
    """Return sorted deterministic route evidence or None. Durations are game turns.

    An optional observer filter is closed by default per feature: provide explicit
    sets for tiles, roads, river reaches and ports. Route evidence is constructed
    only from visible geography and infrastructure; no hidden shortcuts.
    """
    if season not in SEASONS:raise ValueError('unknown season')
    index,positions,roads,rivers,ports=transport
    if not isinstance(start,str) or not isinstance(finish,str):
        raise ValueError('start and finish must be tile ID strings')
    if visibility is not None and not isinstance(visibility,dict):
        raise ValueError('visibility must be a mapping of known feature IDs')
    graph=defaultdict(list);closed=set(closed_edges)
    seen=lambda table: (set(visibility.get(table,())) if visibility is not None else None)
    known=seen('tiles')
    if known is not None and (start not in known or finish not in known):return None
    if start not in index or finish not in index:
        raise ValueError('start and finish must be existing tile IDs')
    if start==finish:raise ValueError('a route needs two different endpoints')
    def leg(a,b,name,mode,turns,**attrs):
        if name in closed or (known is not None and (a not in known or b not in known)):return
        graph[a].append({'id':name,'from':a,'to':b,'mode':mode,'turns':turns,**attrs})
    for mode,records in (('road',roads),('river',rivers)):
        allowed=seen('roads' if mode=='road' else 'rivers')
        for eid,item in sorted(records.items()):
            if not item['open'] or (allowed is not None and eid not in allowed):continue
            a,b=item['a'],item['b']
            if mode=='road':
                turns=max(ROAD_BASE[index[a]['terrain']],ROAD_BASE[index[b]['terrain']])+ROAD_SURCHARGE[season]
                leg(a,b,eid,mode,turns);leg(b,a,eid,mode,turns)
            elif RIVER_SURCHARGE[season] is not None:
                leg(a,b,eid,mode,1+RIVER_SURCHARGE[season],direction='downstream')
                leg(b,a,eid,mode,2+RIVER_SURCHARGE[season],direction='upstream')
    for a,t in sorted(index.items()):
        if t['terrain']!='sea':continue
        x,y=t['x'],t['y']
        for xy in ((x-1,y),(x+1,y),(x,y-1),(x,y+1)):
            b=positions.get(xy)
            if b and index[b]['terrain']=='sea':
                leg(a,b,edge_id('sea',a,b),'sea',2+SEA_SURCHARGE[season])
    known_ports=seen('ports')
    for pid,p in sorted(ports.items()):
        if not p['open'] or (known_ports is not None and pid not in known_ports):continue
        for berth in p['berths']:
            mode=_mode(index[berth]['terrain'])
            if mode=='river' and RIVER_SURCHARGE[season] is None:continue
            a=p['land'];eid=edge_id('port:'+pid,a,berth)
            leg(a,berth,eid,'transfer',TRANSFER,port=pid,next_mode=mode)
            leg(berth,a,eid,'transfer',TRANSFER,port=pid,next_mode='road')
    queue=[];serial=itertools.count()
    heappush(queue,(0,0,(),next(serial),start,()))
    done=set()
    while queue:
        cost,hops,key,_,a,path=heappop(queue)
        if a in done:continue
        done.add(a)
        if a==finish:
            return {'season':season,'origin':start,'destination':finish,'duration_turns':cost,
                    'tiles':[start]+[item['to'] for item in path],'steps':list(path)}
        for item in sorted(graph[a],key=lambda t:(t['id'],t['to'])):
            b=item['to']
            if b not in done:
                heappush(queue,(cost+item['turns'],hops+1,key+((item['id'],b),),next(serial),b,path+(item,)))
    return None


def main():
    cli=argparse.ArgumentParser(description='Render an illustrative regional coastline tile profile from polygon GeoJSON.')
    cli.add_argument('source',type=Path)
    cli.add_argument('output',type=Path)
    cli.add_argument('--bbox',type=float,nargs=4,required=True)
    cli.add_argument('--width',type=int,default=48)
    cli.add_argument('--height',type=int,default=30)
    args=cli.parse_args()
    raw=args.source.read_bytes()
    grid=rasterize(json.loads(raw),args.bbox,args.width,args.height)
    grid['source_sha256']=hashlib.sha256(raw).hexdigest()
    args.output.write_text(json.dumps(grid,sort_keys=True,separators=(',',':'))+'\n')
    print(grid['grid_sha256'])

if __name__=='__main__':
    main()
