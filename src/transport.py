"""Opt-in fictional port construction and consensual one-way civilian freight.

Ports and route legs in this module belong to the order ledger, not military units.
Coordinates and costs are abstract game values, with no real-world calibration.
"""
from __future__ import annotations

from copy import deepcopy

import geography as geo

ORDERS=('build_port','work_port','cancel_port','offer_freight','accept_freight')
REROUTE_ORDERS=('reroute_freight',)
RELIEF_ORDER='accept_relief'
WORKSHOP_POST='offer_workshop_freight'
WORKSHOP_ACCEPT='accept_workshop_freight'
WORKSHOP_DECLINE='decline_workshop_freight'
WORKSHOP_RECALL='cancel_held_workshop_freight'
RECALL_PROMPT=("Either named participant may cancel_held_workshop_freight by ID once the opening snapshot "
               "shows a committed held round. The exchange unwinds before rerouting or movement: seller's "
               "booked timber and buyer's booked tokens return once. No delivery, customs or workshop credit occurs. "
               "A merely offered, traveling, already delivered or already refunded shipment cannot be canceled this way.")
WORKSHOP_ORDERS=(WORKSHOP_POST,WORKSHOP_ACCEPT,WORKSHOP_DECLINE)
WORKSHOP_TERMS={'timber':4,'tokens':3}
WORKSHOP_PROMPT=("Workshop freight is an optional addressed sale of four timber for three tokens. "
                 "Only a receiving port at the buyer's home workshop qualifies. The buyer may accept or decline "
                 "the listed freight ID; acceptance checks the shared physical route and escrows both assets. "
                 "Timber only reaches the buyer's restricted workshop yard after physical delivery and customs; "
                 "tokens only reach the seller on delivery. The next observed workshop recipe can spend yard timber "
                 "before ordinary timber. Foreign balances remain private. Held freight has not settled.")
RELIEF_PROMPT=("A receiving governor may accept_relief by the same offered freight ID instead of accept_freight. "
               "The same shipment travels and can be held; none is available before delivery. On actual arrival "
               "after customs, net shipment food fills your public reserve up to capacity; any excess stays in private "
               "stock. Existing reserve policy controls releases: hold banks food; supplement_meals serves unmet meals. "
               "Ordinary acceptance, refusal and waiting remain available.")
REROUTE_RULES={'effort':1,'max_changes':2}
REROUTE_PROMPT=("The sender may reroute a held shipment that is at a waypoint: reroute_freight by its listed shipment ID, "
                "1 effort and this round of travel. The alternative must bypass the last blocked leg using only mutually charted links. "
                "This never books a second payload, changes its recipient, or promises a route. Leaving it held is also a choice.")
RULES={'port_effort':3,'port_timber':5,'port_food':2,'port_work_effort':2,
       'port_work_turns':2,'max_ports':2,'freight_food':4,'offer_duration':2}
PROMPT=(
    "Civilian freight (separate from barter): build_port on a listed owned land@water pair "
    "(3 effort, 5 timber, 2 food once); work_port twice in later turns (2 effort each) or cancel "
    "with no refund. offer_freight lists source-port@destination-port. Only the receiving port's "
    "governor may accept_freight by offer ID before expiry. Acceptance reserves four sender food "
    "only if both governors share a route, dispatches it next turn, and credits the recipient "
    "only on arrival. Published channels and ports are public. Other route features require "
    "knowledge on both sides. Frozen leg times depend on dispatch season; disruptions may hold cargo."
)


def pid(tile):
    return 'port-'+tile


def _geom(c,sea_tiles):
    return [{**t,'terrain':'sea'} if t['id'] in sea_tiles else t for t in c['tiles']]


def _index(c):
    return {t['id']:t for t in c['tiles']}


def _adj(index,a,b):
    if a not in index or b not in index:return False
    return abs(index[a]['x']-index[b]['x'])+abs(index[a]['y']-index[b]['y'])==1


def _tile_list(raw,key,index,allowed):
    rows=raw.get(key,[])
    if not isinstance(rows,list) or any(not isinstance(k,str) or k not in index or index[k]['terrain'] not in allowed for k in rows):
        raise ValueError(f'{key} must be a list of existing {"/".join(sorted(allowed))} tiles')
    if len(set(rows))!=len(rows):raise ValueError(f'{key} contains duplicates')
    return sorted(rows)


def prepare(c,raw):
    if not isinstance(raw,dict):raise ValueError('transport must be a configuration object')
    if not c.get('extended'):raise ValueError('transport requires extended world rules')
    if set(raw)-{'sea_tiles','river_reaches','public_water_tiles','public_port_sites','disruptions','rerouting','reserve_freight','workshop_freight','workshop_recall'}:
        raise ValueError('unrecognized transport configuration field')
    if 'rerouting' in raw and type(raw['rerouting']) is not bool:raise ValueError('transport.rerouting must be boolean')
    if 'reserve_freight' in raw and type(raw['reserve_freight']) is not bool:
        raise ValueError('transport.reserve_freight must be boolean')
    if raw.get('reserve_freight') and not (c.get('civic') and c.get('society')):
        raise ValueError('transport.reserve_freight requires civic reserves and households')
    if 'workshop_freight' in raw and type(raw['workshop_freight']) is not bool:
        raise ValueError('transport.workshop_freight must be boolean')
    if raw.get('workshop_freight') and not c.get('market'):
        raise ValueError('transport.workshop_freight requires workshops and the local token ledger')
    if 'workshop_recall' in raw and type(raw['workshop_recall']) is not bool:
        raise ValueError('transport.workshop_recall must be boolean')
    if raw.get('workshop_recall') and not raw.get('workshop_freight'):
        raise ValueError('transport.workshop_recall requires workshop_freight')
    index=_index(c)
    sea=_tile_list(raw,'sea_tiles',index,{'river'})
    public=_tile_list(raw,'public_water_tiles',index,{'river'})
    ports=_tile_list(raw,'public_port_sites',index,geo.LAND)
    reaches=raw.get('river_reaches',[])
    if not isinstance(reaches,list) or any(not isinstance(r,dict) or set(r)!={'from','to'} for r in reaches):
        raise ValueError('river_reaches use explicit adjacent from/to records')
    # The common topology validator rejects sea-tagged river reaches, invalid links and duplicate IDs.
    _,_,_,river_edges,_=geo.plan_routes(_geom(c,sea),rivers=reaches)
    connected=set(sea)|{t for e in river_edges.values() for t in (e['a'],e['b'])}
    for p in ports:
        if not any(_adj(index,p,q) for q in connected):
            raise ValueError('public port sites must border a configured waterway')
    if any(k not in connected for k in public):
        raise ValueError('public channel tiles must belong to sea or a configured river reach')
    events=raw.get('disruptions',[])
    if not isinstance(events,list):raise ValueError('disruptions must be a list')
    seen=set()
    for item in events:
        if (not isinstance(item,dict) or set(item)!={'turn','edge'} or
            type(item['turn']) is not int or not 1<=item['turn']<=c['turns'] or not isinstance(item['edge'],str)):
            raise ValueError('disruptions require a valid turn and canonical edge ID')
        edge=item['edge']
        if ':' not in edge:raise ValueError('disruption edge needs a named mode')
        mode,tid=edge.rsplit(':',1); tiles=tid.split('@')
        if len(tiles)!=2 or not _adj(index,*tiles) or geo.edge_id(mode,*tiles)!=edge:
            raise ValueError('disruption edge must be canonical and adjacent')
        if mode=='road':
            ok=all(index[t]['terrain'] in geo.LAND for t in tiles)
        elif mode=='river':ok=edge in river_edges
        elif mode=='sea':ok=all(t in sea for t in tiles)
        elif mode.startswith('port:'):
            ok=any(mode=='port:'+pid(a) and index[a]['terrain'] in geo.LAND and b in connected
                   for a,b in (tiles,tiles[::-1]))
        else:ok=False
        if not ok or (item['turn'],edge) in seen:
            raise ValueError('invalid or duplicate transport disruption')
        seen.add((item['turn'],edge))
    return {'sea_tiles':sea,'river_reaches':sorted(deepcopy(reaches),key=lambda r:(r['from'],r['to'])),
            'public_water_tiles':public,'public_port_sites':ports,
            'disruptions':sorted(deepcopy(events),key=lambda r:(r['turn'],r['edge'])),
            **({'rerouting':True} if raw.get('rerouting') else {}),
            **({'reserve_freight':True} if raw.get('reserve_freight') else {}),
            **({'workshop_freight':True} if raw.get('workshop_freight') else {}),
            **({'workshop_recall':True} if raw.get('workshop_recall') else {})}


def initialize(w):
    if 'transport' in w:raise ValueError('transport already initialized')
    w['transport']={'projects':{},'ports':{},'offers':{},'freight':{}}
    return w


def _port_visible(c,w,s,obs):
    known={k for k,v in obs['tiles'].items() if v.get('status')=='known'}
    public=set(c['transport']['public_port_sites'])
    return {k:deepcopy(p) for k,p in sorted(w['transport']['ports'].items())
            if p['seat']==s or p['tile'] in public or p['tile'] in known and p['berth'] in known}


def _known_tiles(c,obs,ports):
    # Old surveyed coordinates remain static terrain. Dynamic roads and ports
    # still require separate, current recorded visibility.
    return set(obs['tiles'])|set(c['transport']['public_water_tiles'])|{
        k for p in ports.values() for k in (p['tile'],p['berth'])}


def observation(c,w,s,obs):
    spec=c['transport']; current=w['transport']; index=_index(c)
    ports=_port_visible(c,w,s,obs)
    known=_known_tiles(c,obs,ports)
    visible_now=set(spec['public_water_tiles'])|{k for k,v in obs['tiles'].items() if v.get('status')=='known'}
    connected=set(spec['sea_tiles'])|{e[k] for e in spec['river_reaches'] for k in ('from','to')}
    channels={'sea_tiles':sorted(known & set(spec['sea_tiles'])),
              'river_reaches':[deepcopy(e) for e in spec['river_reaches'] if e['from'] in known and e['to'] in known]}
    jobs={k:deepcopy(p) for k,p in sorted(current['projects'].items()) if p['seat']==s}
    own_active=sum(1 for p in current['ports'].values() if p['seat']==s and p['open'])
    queue=[]
    if not jobs and own_active<RULES['max_ports']:
        for land in obs['own_tiles']:
            if index[land]['terrain'] not in geo.LAND or pid(land) in current['ports']:continue
            queue.extend(f'{land}@{water}' for water in sorted(connected & visible_now) if _adj(index,land,water))
    offers={k:deepcopy(p) for k,p in sorted(current['offers'].items()) if s in (p['sender'],p['recipient'])
            and p['expires']>=obs['turn']}
    partners={k:deepcopy(p) for k,p in sorted(current['freight'].items()) if s in (p['sender'],p['recipient'])}
    offer_targets=[];workshop_targets=[]
    for origin,a in ports.items():
        if not a['open'] or a['seat']!=s:continue
        for dest,b in ports.items():
            if not b['open'] or b['seat']==s:continue
            existing=[x for x in offers.values() if x['sender']==s and a['id']==x['origin'] and b['id']==x['destination']]
            if not any('timber' not in x for x in existing):offer_targets.append(origin+'@'+dest)
            if (spec.get('workshop_freight') and b['tile']==home(w,b['seat'])
                and not any('timber' in x for x in existing)):
                workshop_targets.append(origin+'@'+dest)
    obs['transport']={'projects':jobs,'ports':ports,'channels':channels,'offers':offers,
                      'freight':partners,'rules':deepcopy(RULES),
                      'public_disruptions':[e['edge'] for e in spec['disruptions'] if e['turn']==obs['turn']]}
    obs['targets'].update(build_port=queue,work_port=sorted(jobs),cancel_port=sorted(jobs),
                          offer_freight=offer_targets,
                          accept_freight=[k for k,p in offers.items() if p['recipient']==s and 'timber' not in p])
    if spec.get('rerouting'):
        obs['transport']['rerouting']=deepcopy(REROUTE_RULES)
        obs['targets']['reroute_freight']=sorted(k for k,p in partners.items() if _may_reroute(p,s))
    if spec.get('reserve_freight'):
        from civic import RULES as civic_rules
        reserve=w['civic']['reserves'][s]
        obs['transport']['reserve_freight']={
            'public_capacity':civic_rules['reserve_capacity'],'current_public_food':reserve['food'],
            'current_reserve_policy':reserve['policy'],'charge_effort':0,
            'credit':'net arrival only; excess to private stock'}
        obs['targets'][RELIEF_ORDER]=obs['targets']['accept_freight'].copy()
    if spec.get('workshop_freight'):
        wallet=w['market']['workshops'][s]
        obs['transport']['workshop_freight']={'terms':deepcopy(WORKSHOP_TERMS),'available_payment_tokens':wallet['tokens'],
                                             'yard_timber':wallet['yard_timber']}
        addressed=[k for k,p in offers.items() if p['recipient']==s and 'timber' in p]
        obs['targets'].update({WORKSHOP_POST:workshop_targets,WORKSHOP_ACCEPT:addressed,WORKSHOP_DECLINE:addressed.copy()})
    if spec.get('workshop_recall'):
        obs['transport']['workshop_recall']=True
        obs['targets'][WORKSHOP_RECALL]=[k for k,p in partners.items() if _can_recall(p,s,obs['turn'])]
    return obs


def home(w,s):
    return next(t['tile'] for t in w['settlements'] if t['id']==f'home-{s}')


def _roads(w):
    return [{'a':r['endpoints'][0],'b':r['endpoints'][1],'open':r['condition']=='open'}
            for r in w.get('civic',{}).get('roads',{}).values()]


def _shared_route(c,w,obs,p,*,waypoint=None,avoid=()):
    s,t=p['sender'],p['recipient']
    views=[obs[peer] for peer in (s,t)]
    a,b=(w['transport']['ports'][p[k]] for k in ('origin','destination'))
    ports=w['transport']['ports']
    cfg=c['transport']
    common=set.intersection(*[_known_tiles(c,v,v['transport']['ports']) for v in views])
    known_ports=set(views[0]['transport']['ports']) & set(views[1]['transport']['ports'])
    known_road_records=set(views[0].get('civic',{}).get('roads',{})) & set(views[1].get('civic',{}).get('roads',{}))
    known_roads={'road:'+k for k in known_road_records}
    rivers={geo.edge_id('river',e['from'],e['to']) for e in cfg['river_reaches']
            if e['from'] in common and e['to'] in common}
    visibility={'tiles':common,'ports':known_ports,'rivers':rivers,'roads':known_roads}
    network=geo.plan_routes(_geom(c,cfg['sea_tiles']),roads=_roads(w),rivers=cfg['river_reaches'],
                            ports=[{'id':v['id'],'land':v['tile'],'berths':[v['berth']],'open':v['open']}
                                   for v in ports.values()])
    season=views[0]['season'].split()[0].lower()
    start=waypoint or a['tile']
    if start==b['tile']:return None
    return geo.quote(network,start,b['tile'],season,visibility=visibility,
                     closed_edges=set(views[0]['transport']['public_disruptions'])|set(avoid))


def _may_reroute(f,s):
    return (f['sender']==s and f['status']=='held' and f['step_elapsed']==0
            and f.get('held_edge') and len(f.get('route_updates',[]))<REROUTE_RULES['max_changes'])


def _can_recall(f,s,now):
    return (s in (f['sender'],f['recipient']) and f['status']=='held' and
            f['accepted_turn']<now and f.get('timber_reserved',0)>0 and f.get('tokens_reserved',0)>0)


def _recall(w,out,active,obs,now,ev):
    claims={}
    for s,a in sorted(active.items()):
        if a['order']!=WORKSHOP_RECALL:continue
        fid=a['target'];prior=w['transport']['freight'].get(fid)
        if not prior or fid not in obs[s]['targets'].get(WORKSHOP_RECALL,[]) or not _can_recall(prior,s,now):
            ev('transport_deferred',s,'Only a listed, already held workshop shipment can be canceled.',
               order=WORKSHOP_RECALL,reason_code='target_unavailable',choice_id=fid,private_to=[s],deltas={})
            continue
        claims.setdefault(fid,[]).append(s)
    for fid,requesters in sorted(claims.items()):
        f=out['transport']['freight'][fid]
        seller,buyer=f['sender'],f['recipient']
        timber,tokens=f['timber_reserved'],f['tokens_reserved']
        f.update(status='cancelled',cancelled_turn=now,timber_reserved=0,tokens_reserved=0,
                 cancel_requested_by=requesters)
        f.pop('held_edge',None)
        out['seats'][seller]['timber']+=timber
        out['market']['workshops'][buyer]['tokens']+=tokens
        ev('workshop_freight_cancelled',seller,'The held workshop escrow was unwound once by a named participant.',
           where=f['tile'],freight=fid,peer=buyer,requesters=requesters,payment_seat=buyer,
           participants=sorted((seller,buyer)),privacy='participants',
           deltas={'timber':timber,'freight_timber':-timber,'tokens':tokens,'freight_tokens':-tokens})


def _reroute(c,w,out,active,obs,now,ev):
    loc=out['transport'];paused=set()
    for s,a in sorted(active.items()):
        if a['order']!='reroute_freight':continue
        fid=a['target'];prior=w['transport']['freight'].get(fid)
        def fail(code,text):
            ev('transport_deferred',s,'reroute_freight: '+text+'.',order='reroute_freight',
               reason=text,reason_code=code,private_to=[s],choice_id=fid,deltas={})
        if not prior or fid not in obs[s]['targets'].get('reroute_freight',[]) or not _may_reroute(prior,s):
            fail('target_unavailable','only listed sender shipments held at a waypoint may be rerouted');continue
        if loc['freight'][fid]['status']=='cancelled':
            fail('shipment_cancelled','the already-held shipment was canceled before route changes');continue
        if a['effort']<REROUTE_RULES['effort']:
            fail('insufficient_effort','rerouting requires one effort');continue
        dst=loc['ports'].get(prior['destination'])
        if not dst or not dst['open'] or dst['seat']!=prior['recipient']:
            fail('port_unavailable','the original receiving port is unavailable');continue
        p=loc['freight'][fid]; avoid=prior['held_edge']
        reroute=_shared_route(c,out,obs,prior,waypoint=prior['tile'],avoid=(avoid,))
        if not reroute:
            fail('no_shared_alternative','no alternative route is mutually charted');continue
        old_eta=p['eta_turn'];new_eta=now+reroute['duration_turns']
        p.setdefault('route_updates',[]).append({'turn':now,'tile':p['tile'],'avoided':avoid,
            'old_eta_turn':old_eta,'eta_turn':new_eta,'effort':REROUTE_RULES['effort']})
        p.update(route=reroute,step_index=0,step_elapsed=0,status='traveling',eta_turn=new_eta,last_turn=now)
        p.pop('held_edge',None);paused.add(fid)
        audience=sorted((s,p['recipient']))
        ev('freight_rerouted',s,'Booked a detour from the current waypoint; the original payload remains reserved.',
           where=p['tile'],target_tile=dst['tile'],freight=fid,peer=p['recipient'],
           participants=audience,privacy='participants',private_to=audience,
           avoided_edge=avoid,old_eta_turn=old_eta,eta_turn=new_eta,effort=REROUTE_RULES['effort'],deltas={})
    return paused


def _progress(c,out,now,ev,paused=()):
    loc=out['transport']
    closed={j['edge'] for j in c['transport']['disruptions'] if j['turn']==now}
    for eid in sorted(closed):
        t1,t2=eid.rsplit(':',1)[1].split('@')
        ev('freight_disruption',None,'A publicly announced fictional freight edge is closed this season.',
           where=t1,target_tile=t2,edge=eid,deltas={})
    for fid,f in sorted(loc['freight'].items()):
        if f['status'] in ('delivered','cancelled') or f['accepted_turn']>=now or fid in paused:continue
        segment=f['route']['steps'][f['step_index']]
        def ev2(kind,actor,desc,**details):
            peer=f['sender'] if actor==f['recipient'] else f['recipient']
            ev(kind,actor,desc,where=segment['from'],target_tile=segment['to'],freight=fid,
               mode=segment['mode'],peer=peer,participants=sorted((f['sender'],f['recipient'])),privacy='participants',**details)
        port=loc['ports'].get(segment.get('port'))
        port_lost=segment['mode']=='transfer' and (not port or not port['open'] or
             out['ownership'].get(port['tile'])!=port['seat'])
        final=f['step_index']==len(f['route']['steps'])-1
        destination=loc['ports'][f['destination']]
        lost_destination=final and (not destination['open'] or out['ownership'].get(destination['tile'])!=f['recipient'])
        road=out.get('civic',{}).get('roads',{}).get(segment['id'].removeprefix('road:')) if segment['mode']=='road' else None
        blocked_road=segment['mode']=='road' and (not road or road['condition']!='open')
        if segment['id'] in closed or port_lost or lost_destination or blocked_road:
            f['status']='held';f['eta_turn']+=1
            if c['transport'].get('rerouting'):f['held_edge']=segment['id']
            ev2('freight_held',f['sender'],'Cargo remains booked in transit; this edge or port is unavailable.',
                eta_turn=f['eta_turn'],edge=segment['id'],deltas={})
            continue
        f['status']='traveling'
        if c['transport'].get('rerouting'):f.pop('held_edge',None)
        f['step_elapsed']+=1;f['last_turn']=now
        if f['step_elapsed']<segment['turns']:continue
        f['tile']=segment['to'];f['step_index']+=1;f['step_elapsed']=0
        if final:
            if 'timber' in f:
                amount,payment=f['timber_reserved'],f['tokens_reserved']
                out['seats'][f['recipient']]['timber']+=amount
                out['market']['workshops'][f['sender']]['tokens']+=payment
                f.update(status='delivered',timber_reserved=0,tokens_reserved=0,delivered_turn=now)
                ev2('freight_delivered',f['recipient'],'The paid timber reached its workshop port.',
                    timber=amount,deltas={'timber':amount,'freight_timber':-amount})
                ev2('workshop_freight_paid',f['sender'],'Arrival released the held payment to the timber supplier once.',
                    tokens=payment,deltas={'tokens':payment,'freight_tokens':-payment})
            else:
                amount=f['food_reserved']
                out['seats'][f['recipient']]['food']+=amount
                f.update(status='delivered',food_reserved=0,delivered_turn=now)
                ev2('freight_delivered',f['recipient'],'The one-way civilian shipment arrived and credited the recipient once.',
                    food=amount,deltas={'food':amount,'freight_food':-amount})
        else:
            ev2('freight_moved',f['sender'],'Cargo completed a quoted route leg.',from_tile=segment['from'],
                to_tile=segment['to'],deltas={})


def advance(c,w,out,active,obs,i,ev):
    """Run once after civilian production/property changes and before meals."""
    from affordances import denial
    now=i+1;loc=out['transport']
    # Ports are public physical sites if announced, but construction authority
    # and a queued project never transfer with a change in political ownership.
    for p in loc['ports'].values():
        if p['open'] and out['ownership'].get(p['tile'])!=p['seat']:
            p['open']=False
            ev('port_closed',p['seat'],'Authority changed; the civilian port is closed.',
               where=p['tile'],port=p['id'],deltas={})
        elif not p['open'] and out['ownership'].get(p['tile'])==p['seat']:
            p['open']=True
            ev('port_reopened',p['seat'],'Original authority was restored and the existing port reopened.',
               where=p['tile'],port=p['id'],deltas={})
    for k,p in sorted(list(loc['projects'].items())):
        if out['ownership'].get(p['tile'])!=p['seat']:
            del loc['projects'][k]
            ev('port_cancelled',p['seat'],'The applicant no longer controls the site; the unfinished project was canceled.',
               where=p['tile'],port=k,deltas={})
    if c['transport'].get('workshop_recall'):_recall(w,out,active,obs,now,ev)
    paused=_reroute(c,w,out,active,obs,now,ev) if c['transport'].get('rerouting') else ()
    _progress(c,out,now,ev,paused)

    acceptances=[]
    for s,a in sorted(active.items()):
        order,target=a['order'],a['target']
        if (order=='decline_freight' and 'affordances' in obs[s]) or (order==WORKSHOP_DECLINE and c['transport'].get('workshop_freight')):
            old=w['transport']['offers'].get(target)
            if old and target in obs[s]['targets'].get(order,[]):
                loc['offers'].pop(target,None)
                ev('freight_declined',s,'The recipient declined the freight offer without moving inventory.',
                   peer=old['sender'],freight=target,private_to=sorted((s,old['sender'])),deltas={})
            else:
                ev('transport_deferred',s,f'{order}: offer is not listed for refusal.',
                   order=order,reason='offer is not listed for refusal',deltas={},
                   **denial(obs[s],target,'offer_unavailable',channel='civilian_freight',order=order))
            continue
        extra=((RELIEF_ORDER,) if c['transport'].get('reserve_freight') else ()) + (
               WORKSHOP_ORDERS if c['transport'].get('workshop_freight') else ())
        if order not in ORDERS+extra:continue
        def fail(reason,code='transport_prerequisite'):
            ev('transport_deferred',s,f'{order}: {reason}.',order=order,reason=reason,deltas={},
               **denial(obs[s],target,code,channel='civilian_freight',order=order))
        if target not in obs[s]['targets'][order]:
            fail('target is not available in the recorded observation','target_unavailable');continue
        seat=out['seats'][s]
        if order=='build_port':
            land,water=target.split('@',1);name=pid(land);food,timber=RULES['port_food'],RULES['port_timber']
            if (out['ownership'].get(land)!=s or name in loc['projects'] or name in loc['ports'] or
                a['effort']<RULES['port_effort'] or seat['timber']<timber or seat['food']<food):
                fail('requires an owned coastal plot, funded supplies, and allotted construction effort');continue
            seat['timber']-=timber;seat['food']-=food
            loc['projects'][name]={'id':name,'seat':s,'tile':land,'berth':water,'started_turn':now,
                'work':0,'work_required':RULES['port_work_turns'],'paid_timber':timber,'paid_food':food,'status':'queued'}
            ev('port_queued',s,'Reserved construction materials once for the civilian port.',
               where=land,target_tile=water,port=name,deltas={'timber':-timber,'food':-food})
        elif order in ('work_port','cancel_port'):
            p=loc['projects'].get(target)
            if not p or p['seat']!=s:fail('project is no longer under your authority');continue
            if order=='cancel_port':
                del loc['projects'][target]
                ev('port_cancelled',s,'Cancelled the queued port; spent supplies were not refunded.',where=p['tile'],
                   port=target,deltas={})
                continue
            if a['effort']<RULES['port_work_effort'] or now<=p['started_turn']:
                fail('requires allotted work in a season after the project was started');continue
            p['work']+=1
            if p['work']>=p['work_required']:
                loc['ports'][target]={'id':target,'seat':s,'tile':p['tile'],'berth':p['berth'],'open':True,
                    'opened_turn':now}
                del loc['projects'][target]
                ev('port_opened',s,'Civilian port opened after its paid work queue.',
                   where=p['tile'],target_tile=p['berth'],port=target,deltas={})
            else:
                ev('port_worked',s,f"Advanced port work ({p['work']}/{p['work_required']}).",
                   where=p['tile'],target_tile=p['berth'],port=target,work=p['work'],deltas={})
        elif order in ('offer_freight',WORKSHOP_POST):
            origin,dest=target.split('@',1)
            a,b=(loc['ports'].get(k) for k in (origin,dest))
            if not a or not b or not a['open'] or not b['open'] or a['seat']!=s or b['seat']==s:
                fail('both announced ports must remain open and under the named authorities');continue
            mill=order==WORKSHOP_POST
            if mill and b['tile']!=home(out,b['seat']):
                fail('destination is not the buyer’s home workshop port');continue
            fid=f'freight-{now:03d}-{s}'
            loc['offers'][fid]={'id':fid,'sender':s,'recipient':b['seat'],'origin':origin,'destination':dest,
                'posted':now,'expires':now+RULES['offer_duration'],
                **(WORKSHOP_TERMS if mill else {'food':RULES['freight_food']})}
            text=('Offered a paid timber shipment to a receiving workshop; neither asset moved.' if mill else
                  'Offered four food as a one-way civilian shipment; no inventory moved.')
            ev('freight_offered',s,text,
               where=a['tile'],target_tile=b['tile'],freight=fid,peer=b['seat'],participants=sorted((s,b['seat'])),privacy='participants',deltas={})
        else:
            acceptances.append((s,target,order))

    # After applying independent seat actions, settle all acceptances against the
    # same stock snapshot; accept order never grants a lower seat ID first claim.
    ready=[]
    def reject(s,target,order,code,reason):
        ev('transport_deferred',s,f'{order}: {reason}.',order=order,reason=reason,deltas={},
           **denial(obs[s],target,code,channel='civilian_freight',order=order))
    for s,target,order in acceptances:
        p=w['transport']['offers'].get(target)
        if not p or p['recipient']!=s or target in loc['freight'] or p['expires']<now:
            reject(s,target,order,'offer_unavailable','offer expired, already dispatched, or belongs to another recipient');continue
        src,dst=(loc['ports'].get(p[k]) for k in ('origin','destination'))
        if not src or not dst or not src['open'] or not dst['open'] or dst['seat']!=s or src['seat']!=p['sender']:
            reject(s,target,order,'port_unavailable','both ports must remain open under the named authorities');continue
        route=_shared_route(c,w,obs,p)
        if not route:
            reject(s,target,order,'no_shared_route','no shared visible civilian route between the named ports');continue
        good='timber' if order==WORKSHOP_ACCEPT else 'food'
        if good not in p or (good=='timber' and dst['tile']!=home(out,s)):
            reject(s,target,order,'offer_unavailable','offer does not match this destination and delivery account');continue
        if out['seats'][p['sender']][good]<p[good]:
            message=('the sender does not have the promised timber' if good=='timber' else
                     'the sender does not have the promised food before meals')
            reject(s,target,order,'private_stock_shortfall',message);continue
        if good=='timber' and out['market']['workshops'][s]['tokens']<p['tokens']:
            reject(s,target,order,'own_token_shortfall','available buyer tokens cannot cover the payment');continue
        ready.append((s,target,p,src,dst,route,order,good))
    total={}
    for _,_,p,_,_,_,_,good in ready:
        key=(p['sender'],good);total[key]=total.get(key,0)+p[good]
    over={(s,g) for (s,g),demand in total.items() if out['seats'][s][g]<demand}
    for s,target,p,src,dst,route,order,good in ready:
        if (p['sender'],good) in over:
            message=('simultaneous recipients exceed the sender’s reserved-food budget' if good=='food' else
                     'simultaneous recipients exceed the sender’s reserved-timber budget')
            reject(s,target,order,'competing_reservations',message);continue
        source=out['seats'][p['sender']]
        source[good]-=p[good]
        mill=good=='timber'
        if mill:out['market']['workshops'][s]['tokens']-=p['tokens']
        loc['freight'][target]={**deepcopy(p),'status':'traveling','route':route,
            'accepted_turn':now,'eta_turn':now+route['duration_turns'],good+'_reserved':p[good],
            'tile':src['tile'],'step_index':0,'step_elapsed':0,'last_turn':now,
            **({'tokens_reserved':p['tokens']} if mill else {}),
            **({'delivery_account':'public_reserve'} if order==RELIEF_ORDER else {})}
        loc['offers'].pop(target,None)
        text=('Recipient accepted; timber and buyer tokens are reserved until physical delivery.' if mill else
              'Recipient accepted; four sender food are reserved in a frozen route.')
        ev('freight_dispatched',p['sender'],text,
           where=src['tile'],target_tile=dst['tile'],freight=target,initiator=s,eta_turn=now+route['duration_turns'],
           peer=s,participants=sorted((p['sender'],s)),privacy='participants',
           deltas={good:-p[good],'freight_'+good:p[good],**({'tokens':-p['tokens'],'freight_tokens':p['tokens']} if mill else {})},
           **({'payment_seat':s} if mill else {}))
    for fid,p in sorted(list(loc['offers'].items())):
        if p['expires']<=now:
            del loc['offers'][fid]
            ev('freight_offer_expired',p['sender'],'The freight offer expired without dispatch.',
               freight=fid,peer=p['recipient'],participants=sorted((p['sender'],p['recipient'])),privacy='participants',deltas={})


def admit_relief(before,out,now,ev):
    """Earmark just-delivered net food once, after customs and before meals.

    The recipient alone sees its reserve admission and private remainder. Donor
    still receives the participant-visible gross physical delivery receipt.
    """
    from civic import RULES as civic_rules
    prior=before['transport']['freight']
    for fid,row in sorted(out['transport']['freight'].items()):
        old=prior.get(fid)
        if (not old or old['status'] not in ('held','traveling') or row.get('delivery_account')!='public_reserve'
            or row['status']!='delivered' or row['delivered_turn']!=now or 'relief_admitted_turn' in row):
            continue
        s=row['recipient'];seat=out['seats'][s];reserve=out['civic']['reserves'][s]
        taxes=out.get('revenue',{}).get('assessments',{})
        tax=taxes.get(f'transport:{fid}:{s}:food',{}).get('collected',0)
        net=old['food_reserved']-tax
        quantity=max(0,min(net,seat['food'],civic_rules['reserve_capacity']-reserve['food']))
        seat['food']-=quantity
        reserve['food']+=quantity
        row['relief_admitted_turn']=now
        ev('freight_relief_admitted',s,'Transferred net delivered relief into the household reserve up to capacity.',
           where=row['tile'],freight=fid,gross_food=old['food_reserved'],customs_paid=tax,
           public_food=quantity,private_remainder=net-quantity,private_to=[s],
           deltas={'food':-quantity,'public_food':quantity})


def admit_workshop(before,out,now,ev):
    """Restrict just-delivered timber net of actual customs to the existing home workshop."""
    prior=before['transport']['freight']
    for fid,row in sorted(out['transport']['freight'].items()):
        old=prior.get(fid)
        if (not old or old['status'] not in ('held','traveling') or 'timber_reserved' not in old
            or row['status']!='delivered' or row['delivered_turn']!=now or 'yard_booked_turn' in row):
            continue
        s=row['recipient'];seat=out['seats'][s];shop=out['market']['workshops'][s]
        tax=out.get('revenue',{}).get('assessments',{}).get(f'transport:{fid}:{s}:timber',{}).get('collected',0)
        amount=old['timber_reserved']-tax
        if not 0<=amount<=seat['timber']:raise ValueError('Timber freight net credit is not present')
        seat['timber']-=amount;shop['yard_timber']+=amount
        row['yard_booked_turn']=now
        ev('workshop_freight_admitted',s,'Net delivered timber entered this workshop’s restricted yard once.',
           where=row['tile'],freight=fid,timber=amount,customs_paid=tax,private_to=[s],
           deltas={'timber':-amount,'yard_timber':amount})
