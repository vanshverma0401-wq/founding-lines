"""Generate an explicitly fictional playable scenario from a pinned Earth coast mask."""
from pathlib import Path
import argparse
from hashlib import sha256
import json
import engine as e
import geography as g

BOUNDS=[-24,63.4,-14,66.6]
PORTS={'a':('t-07-04','t-07-03'),'b':('t-15-03','t-15-02'),
       'c':('t-05-11','t-04-11'),'d':('t-17-12','t-17-13')}

def generate():
    geo=e.ROOT/'data'/'geography'/'iceland-land.geojson'
    b=geo.read_bytes(); coast=g.rasterize(json.loads(b),BOUNDS,e.WIDTH,e.HEIGHT)
    base=e.scenario_state(e.load_config(e.ROOT/'scenario-completion.json'))
    water=[]
    initial={t['id']:t['terrain'] for t in e.basin(base['seed'])}
    changes={}
    for t in coast['tiles']:
        key=e.tile_id(t['x'],t['y'])
        if t['terrain']=='sea':
            water.append(key);keytype='river'
        else:keytype=initial[key] if initial[key] in g.LAND else 'plains'
        if keytype!=initial[key]:changes[key]=keytype
    base.update(title='Northwater • Fictional World on an Iceland Coast Mask',turns=56,drought_turns=[17,18,34],
                names={'a':'Northglass','b':'Larkhaven','c':'Skyridge','d':'Morrowbay'},
                terrain_overrides=changes,extended=True,market=True,society=True,revenue=True,
                transport={'sea_tiles':sorted(water),'public_water_tiles':sorted(water),
                           'public_port_sites':sorted(t[0] for t in PORTS.values())},
                earthly_geography={'source':'Natural Earth, public-domain 1:110m land',
                                   'source_sha256':sha256(b).hexdigest(),'coast_sha256':coast['grid_sha256'],
                                   'domain':BOUNDS,'units':'longitude/latitude degrees with orthogonal game cells',
                                   'year_label':'Fictional scenario; geography layer only'})
    return e.scenario_state(e.prepare(base))

def authored():
    data=generate();cfg=e.prepare(data);world=e.start(cfg);records=[]
    instructions={
     1:{'a':('expand','t-07-04',2),'b':('expand','t-16-04',2),'c':('expand','t-05-11',2),'d':('expand','t-17-12',2)},
     2:{'a':('build_port','@'.join(PORTS['a']),3),'b':('expand','t-15-04',2),'c':('build_port','@'.join(PORTS['c']),3),'d':('build_port','@'.join(PORTS['d']),3)},
     3:{'a':('work_port','port-'+PORTS['a'][0],2),'b':('expand','t-15-03',2),'c':('work_port','port-'+PORTS['c'][0],2),'d':('work_port','port-'+PORTS['d'][0],2)},
     4:{'a':('work_port','port-'+PORTS['a'][0],2),'b':('build_port','@'.join(PORTS['b']),3),'c':('work_port','port-'+PORTS['c'][0],2),'d':('work_port','port-'+PORTS['d'][0],2)},
     5:{'b':('work_port','port-'+PORTS['b'][0],2)},
     6:{'b':('work_port','port-'+PORTS['b'][0],2)},
     7:{'a':('offer_freight','port-'+PORTS['a'][0]+'@port-'+PORTS['b'][0],0),'b':('set_customs','customs-50',0),'d':('set_public_dues','dues-2',0)},
     8:{'b':('accept_freight','freight-007-a',0)},
    }
    for i in range(cfg['turns']):
        choices={}
        for s in e.SEATS:
            o,k,eff=instructions.get(i+1,{}).get(s,('none','',0));n=world['seats'][s]['workers']
            farm=min(n-eff,8)
            choices[s]={'source':'scripted','attempts':[],'action':dict(order=o,target=k,effort=eff,
               farm=farm,wood=n-eff-farm,priority='Authored fictional geography fixture',
               statement='Scripted actions, real coastline shape only, no historical claim.')}
        t=e.record(cfg,world,choices,i);world=t['after'];records.append(t)
    r=e.make_replay(cfg,{s:'Authored fixture' for s in e.SEATS},records,'scripted',
                   {'machine':'reference-host.local','purpose':'playable coastline pack and custom inventory assessment'})
    e.verify(r);return r

if __name__=='__main__':
    s=generate();e.write(s,e.ROOT/'scenario-northwater-earth.json')
    r=authored();e.write(r,e.ROOT/'replays'/'scripted-earth.json')
    print(r['replay_sha256'])
    for t in r['turns']:
        ev=[(x['kind'],x['seat'],x.get('reason')) for x in t['events'] if x['kind'] in
            ('freight_deferred','freight_dispatched','freight_delivered','customs_assessed','port_opened')]
        if ev:print(t['turn'],ev)
