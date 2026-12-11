"""Opt-in economic affordances grounded in committed field work and public route charts."""
from __future__ import annotations

from copy import deepcopy

import civic

ORDERS=('plant_cycle','stop_cycle','counter_barter')
COSTS={'plant_cycle':(2,1),'stop_cycle':(0,0),'counter_barter':(0,0)}
FIELD_ORDERS=('plant','plant_cycle','stop_cycle','tend','harvest')
PROMPT=(
    "A planted cycle explicitly assigns one of your chosen FARM workers to its existing field, instead of "
    "ordinary direct food production, on each later round with FARM at least one. Two such work turns bring "
    "an automatic harvest, applying actual water and soil. Other main orders remain free; direct field orders "
    "skip standing work that round. You may stop the commitment while keeping the crop for manual work. "
    "Field reports are costs and conditional ranges, not a suggested priority. Commercial charters publish only "
    "their listed peers and static terrain; no foreign inventories, plans or sightings are exposed. Recorded route "
    "previews show dispatch times, not arrival guarantees. counter_barter proposes new terms on an addressed offer; "
    "the older offer remains distinct until expiry or acceptance."
)


def prepare(c,value,homes):
    if not c.get('extended') or type(value) is not dict or set(value)-{'public_land_charts','development_roles'}:
        raise ValueError('economic_play requires extended play and recognized rules')
    if 'development_roles' in value and type(value['development_roles']) is not bool:
        raise ValueError('development_roles must be boolean')
    charts=value.get('public_land_charts',[])
    if type(charts) is not list or len(charts)>6:
        raise ValueError('Use at most six public land charts')
    if charts and not c.get('civic'):
        raise ValueError('Public land charts require civic cargo')
    index={q['id']:q for q in c['tiles']}
    result=[];peers=set()
    for q in charts:
        if type(q) is not dict or set(q)!={'parties','path'} or type(q['parties']) is not list or len(q['parties'])!=2:
            raise ValueError('Each public chart needs a parties pair and path')
        a,b=q['parties'];path=q['path']
        if type(a) is not str or type(b) is not str or a not in homes or b not in homes or a==b:
            raise ValueError('Unknown/repeated public charter seat')
        pair=tuple(sorted((a,b)))
        if pair in peers:raise ValueError('Duplicate public charter pair')
        peers.add(pair)
        if (type(path) is not list or not 2<=len(path)<=40 or
            any(type(k) is not str or k not in index or index[k]['terrain'] not in civic.COSTS for k in path)
                or len(set(path))!=len(path) or path[0]!=homes[a] or path[-1]!=homes[b]
                or any(not civic.adjacent(u,v) for u,v in zip(path,path[1:]))):
            raise ValueError('Public chart must be an adjacent land route connecting the listed homes')
        result.append({'parties':list(pair),'path':list(path if a==pair[0] else reversed(path))})
    return {'public_land_charts':sorted(result,key=lambda r:r['parties']),
            **({'development_roles':True} if value.get('development_roles') else {})}


def charter(c,a,b):
    return next((q for q in c.get('economic_play',{}).get('public_land_charts',[])
                 if q['parties']==sorted((a,b))),None)


def route(c,a,b):
    q=charter(c,a,b)
    if q is None:return None
    path=list(q['path'] if q['parties'][0]==a else reversed(q['path']))
    index={z['id']:z['terrain'] for z in c['tiles']}
    return path,[max(civic.COSTS[index[u]],civic.COSTS[index[v]]) for u,v in zip(path,path[1:])]


def cycle_work(w,action,s):
    """At most one chosen farm worker on one active, known standing plot."""
    if action['farm']<=0 or action['order'] in FIELD_ORDERS:return None
    return next((fid for fid,f in sorted(w['fields'].items()) if f['seat']==s and f.get('standing')
                 and f['status'] in ('planted','tended')),None)


def _stock(ob,kind,food,timber):
    own=ob['own']
    return own['food']>=food if kind=='offer_food' else own['timber']>=timber


def observation(c,w,o):
    s=o['seat'];turn=o['turn'];targets=o['targets'];charters={}
    terrain={z['id']:z['terrain'] for z in c['tiles']}
    for q in c['economic_play']['public_land_charts']:
        if s not in q['parties']:continue
        peer=next(x for x in q['parties'] if x!=s)
        o['contacts'].setdefault(peer,c['names'][peer]);p,dt=route(c,s,peer)
        charters[peer]={'path':p,'edge_turns':dt,'eta_turns':sum(dt),'terrain':{k:terrain[k] for k in p},
                        'closed_now':sorted(civic.edge_id(l,r) for l,r in zip(p,p[1:])
                                            if civic.edge_id(l,r) in o.get('public_disruptions',[])),
                        'known_from':'founding public chart (terrain only)'}
    targets['contact']=sorted(o['contacts'])
    for order in ('offer_food','offer_timber'):
        if 'contract_terms' in c:
            terms=c['contract_terms']
            blocked={(x['to'],x.get('terms',{}).get('food'),x.get('terms',{}).get('timber')) for x in o['offers']
                     if x['kind']==order and x['from']==s}
            targets[order]=[f"{peer}@{t['food']}:{t['timber']}" for peer in sorted(o['contacts']) for t in terms
                            if (peer,t['food'],t['timber']) not in blocked]
        else:
            posted={x['to'] for x in o['offers'] if x['kind']==order and x['from']==s}
            targets[order]=[p for p in sorted(o['contacts']) if p not in posted]
    own_fields={fid:q for fid,q in o['fields'].items() if q['seat']==s}
    active=[fid for fid,q in sorted(own_fields.items()) if q.get('standing') and q['status']!='harvested']
    targets['plant_cycle']=list(targets['plant']) if not active else []
    targets['stop_cycle']=active
    for kind in ('tend','harvest'):
        targets[kind]=[fid for fid in targets[kind] if fid not in active]
    own_food=o['own']['food']; own_timber=o['own']['timber']
    report={}
    for x in o['offers']:
        terms=x.get('terms') or {'food':c['rules']['barter_food'],'timber':c['rules']['barter_timber']}
        sales=x['kind']=='offer_food'
        owner=x['from']==s
        own_role='seller' if sales==owner else 'buyer'
        peer=x['to'] if owner else x['from']
        route_=charters.get(peer)
        report[x['id']]={'peer':peer,'age_turns':turn-x['posted'],'expires':x['expires'],
           'own_role':own_role if x['kind']!='offer_treaty' else 'treaty', 'terms':deepcopy(terms),
           'own_current_stock_covers_terms': (own_food>=terms['food'] if own_role=='seller' else own_timber>=terms['timber'])
             if x['kind']!='offer_treaty' else None,
           'public_chart_eta_turns':route_['eta_turns'] if route_ else None,
           'counterparty_stock':'not disclosed'}
    offer_commitments={}
    for order in ('offer_food','offer_timber'):
        offered={}
        for target in targets[order]:
            peer=target.split('@',1)[0]
            if '@' in target:
                x,y=target.split('@',1)[1].split(':'); food,timber=int(x),int(y)
            else:
                food,timber=c['rules']['barter_food'],c['rules']['barter_timber']
            offered[target]={'own_stock_covers_terms':_stock(o,order,food,timber),
                             'public_chart_eta_turns':charters.get(peer,{}).get('eta_turns')}
        offer_commitments[order]=offered
    candidates=[]
    if 'contract_terms' in c:
        for q in o['offers']:
            if q['to']!=s or q['kind'] not in ('offer_food','offer_timber') or q['expires']<turn:continue
            other_kind='offer_timber' if q['kind']=='offer_food' else 'offer_food'
            for t in c['contract_terms']:
                if t!=q.get('terms') and f"{q['from']}@{t['food']}:{t['timber']}" in targets[other_kind]:
                    candidates.append(f"{q['id']}@{t['food']}:{t['timber']}")
    targets['counter_barter']=sorted(candidates)
    fields={}
    wm=c['rules']['world']
    for fid,f in sorted(own_fields.items()):
        fields[fid]={'tile':f['tile'],'status':f['status'],'work_done':f['progress'],
                     'work_required':wm['field_maturity'],'water_last':f.get('water'),'source_last':f.get('water_source'),
                     'standing_farm_workers':int(bool(f.get('standing') and f['status']!='harvested')),
                     'earliest_standing_harvest_turn':turn+max(0,wm['field_maturity']-f['progress']-1)
                         if fid in active else None,
                     'base_drought_dry':wm['field_yield_drought_dry'],'base_drought_watered':wm['field_yield_drought_watered'],
                     'base_regular_dry':wm['field_yield_normal'],'base_regular_watered':wm['field_yield_normal']+2,
                     'last_food_credited':f.get('reserve',0)}
    o['economy']={'public_charters':charters,'fields':fields,'offers':report,
                  'offer_options':offer_commitments,
                  'timing_basis':'No forecast of hidden weather, counterpart stocks or private route intelligence.'}
    return o


def counter(c,w,a,obs):
    """Translate a legal explicit counter into a separately scoped new offer."""
    ref,raw=a['target'].split('@',1)
    original=next(q for q in w['offers'] if q['id']==ref)
    f,t=map(int,raw.split(':'))
    return original['from'],('offer_timber' if original['kind']=='offer_food' else 'offer_food'),dict(food=f,timber=t),ref
