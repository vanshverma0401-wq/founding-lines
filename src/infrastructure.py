"""Optional fictional public service and a stock-accounted workshop cascade.

This is a tabletop economic supply graph, not a model of real utilities or
guidance for disrupting one. All shocks are neutral configured game events.
"""
from __future__ import annotations

from collections import defaultdict,deque
from copy import deepcopy
import hashlib

import geography

ORDERS=('install_hub','install_mill','install_joinery','repair_hub','pause_hub','resume_hub')
YARD_REPAIR='repair_hub_from_yard'
YARD_COST={'effort':3,'yard_timber':2,'fuel':1,'lead_time_rounds':1}
YARD_PROMPT=("When enabled, repair_hub_from_yard is an alternative for an observed faulted hub: 3 effort, 2 "
             "delivered workshop-yard timber and 1 actual fuel, paid once. It books a separate repair that closes "
             "in a later non-shock round; a new shock pauses completion without further spend. It creates no "
             "tools. Once reopened, ordinary connected production still pays all normal inputs.")
RULES={
    'install_hub':{'effort':3,'timber':4,'tools':1},
    'install_mill':{'effort':2,'timber':3,'tools':1},
    'install_joinery':{'effort':2,'timber':3,'tools':1},
    'repair_hub':{'effort':2,'timber':0,'tools':1},
    'fuel_per_service_turn':1,
    'mill_timber':2,
    'mill_boards':1,
    'joinery_boards':1,
    'joinery_tools':1,
    'board_capacity':3,
}
PROMPT=(
    "Fictional public workshop service: install_hub at your home, then install_mill and install_joinery "
    "at listed inhabited colonies connected by your open roads. Each paid installation uses the listed "
    "timber, existing tools and work. An enabled hub uses one existing fuel only when reachable work "
    "can occur. The mill consumes two timber to make one board; joinery consumes a board to make one "
    "market tool. Boards are a shared local buffer, not separate freight. pause_hub/resume_hub controls "
    "draw. A public shock faults installed hubs; repair_hub uses an existing tool and allotted effort. "
    "Only present or past shock state is known. All costs and infrastructure details are fictional."
)
# Opt-in energy sources (scenario field energy_sources). Absent, nothing below is used.
ENERGY_ORDERS=('install_water_wheel','install_wind_sails','set_works_power')
ENERGY_SOURCE={'install_water_wheel':'river','install_wind_sails':'wind'}
ENERGY_COST={'install_water_wheel':{'effort':2,'timber':3},'install_wind_sails':{'effort':2,'timber':3}}
ENERGY_RULES={
    'sources':['fuel','river','wind'],
    'river_inflow':{'normal':2,'drought':1,'frozen':0},
    'pond_per_run':2,'pond_max':2,
    'wind_draw_range':100,'wind_calm_below':35,
    'wind_terrain':['plains','ridge'],
    'river_bank':'the works tile is orthogonally next to a river map tile that is not configured sea',
}
ENERGY_PROMPT=(
    "Energy sources: each mill and joinery runs on one source. fuel (the default) is the paid hub service "
    "above. install_water_wheel fits a listed works beside a river; install_wind_sails fits a listed works on "
    "plains or ridge; each costs 2 effort and 3 timber, holds one free source per works and switches that "
    "works to it. A wheel fills a mill pond by 2 each round, only 1 in a drought round, up to 2; a run "
    "spends 2, and ice empties the pond while rivers are frozen in winter. Sails run only in rounds the "
    "seeded public wind blows; that round's wind is drawn after orders. Free sources burn no fuel and need "
    "no hub or road. set_works_power switches a listed works@source; fuel stays the paid, reliable option."
)


def prepare(c,raw):
    if not isinstance(raw,dict) or set(raw)-{'shock_turns','yard_repair'}:
        raise ValueError('infrastructure accepts only shock_turns and yard_repair configuration fields')
    if not all(c.get(k) for k in ('civic','market','colonies')):
        raise ValueError('infrastructure requires civic roads, market stock, and inhabited colonies')
    shocks=raw.get('shock_turns',[])
    if (not isinstance(shocks,list) or any(type(x) is not int or not 1<=x<=c['turns'] for x in shocks)
        or len(set(shocks))!=len(shocks)):
        raise ValueError('shock_turns must be distinct 1-based scenario turns')
    if 'yard_repair' in raw and type(raw['yard_repair']) is not bool:
        raise ValueError('infrastructure.yard_repair must be boolean')
    if raw.get('yard_repair') and not c.get('transport',{}).get('workshop_freight'):
        raise ValueError('infrastructure.yard_repair requires paid workshop freight')
    return {'shock_turns':sorted(shocks),**({'yard_repair':True} if raw.get('yard_repair') else {})}


def initialize(w):
    if 'infrastructure' in w:raise ValueError('infrastructure already initialized')
    if not all(k in w for k in ('civic','market','settlement_development')):
        raise ValueError('requires the route, settlement and market ledgers')
    w['infrastructure']={s:{'hub':None,'mill':None,'joinery':None,'boards':0}
                         for s in sorted(w['seats'])}
    return w


def initialize_energy(w):
    if 'infrastructure' not in w or 'energy' in w:raise ValueError('energy sources need fresh infrastructure')
    w['energy']={'last_wind':None}
    return w


def season_name(c,i):
    """Season of 0-based round i under the scenario calendar, as geography spells it."""
    if 'calendar_profile' in c:
        from calendar_profile import phase
        return geography.SEASONS[phase(i,c['calendar_profile'])['season_index']]
    return geography.SEASONS[i%4]


def river_now(c,i):
    """River state for 0-based round i: frozen when geography closes rivers that season."""
    season=season_name(c,i);frozen=geography.RIVER_SURCHARGE[season] is None
    drought=i+1 in c['drought_turns'];flow=ENERGY_RULES['river_inflow']
    return {'season':season,'frozen':frozen,'drought':drought,
            'inflow':flow['frozen'] if frozen else flow['drought'] if drought else flow['normal']}


def wind_draw(seed,now):
    """One public wind draw per round, fixed by the scenario seed and the 1-based round."""
    raw=hashlib.sha256(f'founding-lines:wind:v1:{seed}:{now}'.encode()).hexdigest()
    draw=int(raw[:8],16)%ENERGY_RULES['wind_draw_range']
    return {'round':now,'draw':draw,'wind':'calm' if draw<ENERGY_RULES['wind_calm_below'] else 'blowing'}


def legal_sources(c,tile):
    """Free sources a works on this map tile may install: river beside a river tile, wind on open ground."""
    index={t['id']:t for t in c['tiles']};here=index[tile]
    sea=set(c.get('transport',{}).get('sea_tiles',()))
    bank=any(t['terrain']=='river' and t['id'] not in sea and
             abs(t['x']-here['x'])+abs(t['y']-here['y'])==1 for t in c['tiles'])
    return (['river'] if bank else [])+(['wind'] if here['terrain'] in ENERGY_RULES['wind_terrain'] else [])


def _homes(w,s):
    return next(t for t in w['settlements'] if t['id']==f'home-{s}')


def _live_site(w,place,s,home=False):
    p=next((x for x in w['settlements'] if x['id']==place),None)
    if not p or p['seat']!=s or w['ownership'].get(p['tile'])!=s or p.get('population',0)<=0:
        return None
    if home and p['id']!=f'home-{s}':return None
    if not home and p.get('development')!='inhabited':return None
    return p


def _civic_edges(w,s):
    adj=defaultdict(list)
    for eid,r in sorted(w['civic']['roads'].items()):
        if r['seat']!=s or r['condition']!='open':continue
        a,b=r['endpoints']
        if not all(w['ownership'].get(k)==s for k in (a,b)):continue
        adj[a].append((b,eid));adj[b].append((a,eid))
    return adj


def _connected(w,s,origin,dest):
    if origin==dest:return []
    graph=_civic_edges(w,s);seen={origin};queue=deque([(origin,[])])
    while queue:
        a,p=queue.popleft()
        for b,eid in sorted(graph[a]):
            if b==dest:return p+[eid]
            if b not in seen:
                seen.add(b);queue.append((b,p+[eid]))
    return None


def observation(c,w,s,obs):
    own=w['infrastructure'][s];hub=own['hub'];home=_homes(w,s)
    sites=sorted(p['id'] for p in w['settlements'] if _live_site(w,p['id'],s) and hub and
                 _connected(w,s,hub['tile'],p['tile']) is not None)
    shock=obs['turn'] in c['infrastructure']['shock_turns']
    ready=_live_site(w,home['id'],s,True)
    obs['targets'].update({
        'install_hub':[home['id']] if not hub and ready else [],
        'install_mill':sites if not own['mill'] else [],
        'install_joinery':sites if not own['joinery'] else [],
        'repair_hub':[hub['id']] if hub and hub['faulted'] and not shock else [],
        'pause_hub':[hub['id']] if hub and hub['enabled'] else [],
        'resume_hub':[hub['id']] if hub and not hub['enabled'] else [],
    })
    obs['infrastructure']={**deepcopy(own),'rules':deepcopy(RULES),'shock_now':shock}
    if c['infrastructure'].get('yard_repair'):
        pending=deepcopy(own.get('yard_repair_pending'))
        stock=w['market']['workshops'][s]
        obs['infrastructure']['yard_repair']={'costs':deepcopy(YARD_COST),'pending':pending,
                                                'available_yard_timber':stock['yard_timber'],'available_fuel':stock['fuel']}
        obs['targets'][YARD_REPAIR]=[hub['id']] if hub and hub['faulted'] and not shock and not pending else []
        if pending:obs['targets']['repair_hub']=[]
    if c.get('energy_sources'):_energy_observation(c,w,s,obs)
    return obs


def _energy_observation(c,w,s,obs):
    own=w['infrastructure'][s];works=[own[k] for k in ('mill','joinery') if own[k]]
    legal={a['id']:legal_sources(c,a['tile']) for a in works}
    open_site=lambda a:not a.get('free_source') and _live_site(w,a['settlement'],s) is not None
    obs['infrastructure']['energy']={'rules':deepcopy(ENERGY_RULES),'costs':deepcopy(ENERGY_COST),
        'river_now':river_now(c,obs['turn']-1),'last_wind':deepcopy(w['energy']['last_wind']),
        'legal_free_sources':legal}
    obs['targets'].update({
        'install_water_wheel':[a['id'] for a in works if open_site(a) and 'river' in legal[a['id']]],
        'install_wind_sails':[a['id'] for a in works if open_site(a) and 'wind' in legal[a['id']]],
        'set_works_power':[f"{a['id']}@{src}" for a in works for src in ('fuel',a.get('free_source'))
                           if src and src!=a['power']],
    })


def _stock(w,s):
    return {**{k:w['market']['workshops'][s][k] for k in ('fuel','tools')},
            'timber':w['seats'][s]['timber'],'boards':w['infrastructure'][s]['boards'],
            **({'yard_timber':w['market']['workshops'][s]['yard_timber']}
               if 'yard_timber' in w['market']['workshops'][s] else {})}


def _modify(out,s,deltas):
    loc=out['infrastructure'][s];assets=out['market']['workshops'][s];seat=out['seats'][s]
    expected=_stock(out,s)
    if any(k not in expected or expected[k]+n<0 for k,n in deltas.items()):
        raise ValueError('infrastructure resources cannot overdraw')
    for k,n in deltas.items():
        bucket=assets if k in ('fuel','tools','yard_timber') else loc if k=='boards' else seat
        bucket[k]+=n


def _record(ev,s,kind,desc,asset=None,**kw):
    if asset is None:
        ev(kind,s,desc,module='infrastructure',**kw)
    else:
        ev(kind,s,desc,where=asset['tile'],site=asset['id'],module='infrastructure',**kw)


def _event_state(ev,s,asset,on,reason,now,kind):
    before=asset['online']
    asset.update(online=on,reason=reason,last_turn=now)
    if before!=on:
        _record(ev,s,f"{kind}_{'on' if on else 'off'}",
                f"{kind.capitalize()} turned {'on' if on else 'off'}: {reason}.",
                asset,reason=reason,deltas={})


def _update_service(w,out,s,now,ev):
    own=out['infrastructure'][s];hub=own['hub']
    if not hub:return
    mill,joinery=own['mill'],own['joinery']
    home=_live_site(out,hub['settlement'],s,True)
    def path(assets):
        if not assets or not _live_site(out,assets['settlement'],s):return None
        return _connected(out,s,hub['tile'],assets['tile'])
    a_path,b_path=path(mill),path(joinery)
    a_linked,b_linked=a_path is not None,b_path is not None
    stock=_stock(out,s);boards=stock['boards']
    # Buffer stays finite; joinery can free space on the same complete service turn.
    # At capacity, consume an existing board and replace it only if both workshops operate.
    mill_can=a_linked and stock['timber']>=RULES['mill_timber'] and (
        boards<RULES['board_capacity'] or b_linked and boards>=RULES['joinery_boards'])
    joinery_can=b_linked and boards+(RULES['mill_boards'] if mill_can else 0)>=RULES['joinery_boards']
    if not home:reason='hub site no longer inhabited and owned'
    elif hub['faulted']:reason='configured shock fault requires repair'
    elif not hub['enabled']:reason='governor paused the service'
    elif not mill_can and not joinery_can:reason='no reachable workshop can use inputs'
    elif stock['fuel']<RULES['fuel_per_service_turn']:reason='private fuel stock is empty'
    else:reason='paid service available'
    on=reason=='paid service available'
    _event_state(ev,s,hub,on,reason,now,'service')
    for asset,reachable,can,p in ((mill,a_linked,mill_can,a_path),(joinery,b_linked,joinery_can,b_path)):
        if not asset:continue
        why=(reason if not on else 'owned road corridor is unavailable' if not reachable
             else 'required input or buffer unavailable' if not can else 'service and inputs available')
        asset['road_edges']=p if p is not None else []
        # Isolated workshops should report the physical issue even when their
        # isolation also prevents the hub from consuming fuel.
        if not reachable and home and hub['enabled'] and not hub['faulted']:
            why='owned road corridor is unavailable'
        _event_state(ev,s,asset,on and can,why,now,'workshop')
    if not on:return
    fueled={'fuel':-RULES['fuel_per_service_turn']}
    _modify(out,s,fueled)
    _record(ev,s,'service_paid','One game fuel token funded this whole service turn.',hub,deltas=fueled)
    if joinery_can and boards>=RULES['board_capacity']:
        # Drain the existing buffer first so explicit intermediate records remain bounded.
        change={'boards':-RULES['joinery_boards'],'tools':RULES['joinery_tools']}
        _modify(out,s,change)
        _record(ev,s,'joinery_produced','Existing boards yielded one market tool.',joinery,deltas=change)
        joinery_can=False
    if mill_can:
        change={'timber':-RULES['mill_timber'],'boards':RULES['mill_boards']}
        _modify(out,s,change)
        _record(ev,s,'mill_produced','Service and timber yielded a buffered board.',mill,deltas=change)
    if joinery_can:
        change={'boards':-RULES['joinery_boards'],'tools':RULES['joinery_tools']}
        _modify(out,s,change)
        _record(ev,s,'joinery_produced','A board from the connected service graph yielded one market tool.',
                joinery,deltas=change)
    assert 0<=own['boards']<=RULES['board_capacity']


# Production records keep the legacy wording when fuel powered the works.
TEXT={'mill':('Free power and timber yielded a buffered board.','Service and timber yielded a buffered board.'),
      'joinery':('A buffered board and free power yielded one market tool.',
                 'A board from the connected service graph yielded one market tool.')}


def _update_energy(c,out,s,now,ev):
    """_update_service when works may run on river or wind power instead of the paid hub.

    Works left on fuel follow the legacy rule exactly. A free source powers only its own works: it
    needs neither the hub nor a road, and it burns no fuel. One works_power record per works and
    round names the source and whether it ran; stock changes stay on the production records.
    """
    own=out['infrastructure'][s];hub=own['hub']
    if not hub:return
    river=river_now(c,now-1);wind=out['energy']['last_wind'];cap=RULES['board_capacity']
    home=_live_site(out,hub['settlement'],s,True)
    stock=_stock(out,s);boards=stock['boards']
    rows={}
    for key in ('mill','joinery'):
        a=own[key]
        if not a:continue
        live=_live_site(out,a['settlement'],s) is not None
        p=_connected(out,s,hub['tile'],a['tile']) if live else None
        a['road_edges']=p if p is not None else []
        pond=None
        if a.get('free_source')=='river':
            before=a['pond'];iced=before if river['frozen'] else 0
            filled=min(ENERGY_RULES['pond_max'],before-iced+river['inflow'])
            pond={'before':before,'inflow':river['inflow'],'iced':iced,
                  'spilled':before-iced+river['inflow']-filled,'used':0,'after':filled}
            a['pond']=filled
        src=a['power']
        if src=='fuel':linked=p is not None
        elif not live:linked=False
        elif src=='river':linked=a['pond']>=ENERGY_RULES['pond_per_run']
        else:linked=wind['wind']=='blowing'
        rows[key]={'asset':a,'source':src,'live':live,'path':p,'linked':linked,'pond':pond}
    def can_run(mill_ok,joinery_ok):
        # Same buffer rule as the legacy service: at capacity the mill waits for the joinery.
        mill_can=mill_ok and stock['timber']>=RULES['mill_timber'] and (
            boards<cap or joinery_ok and boards>=RULES['joinery_boards'])
        return mill_can,joinery_ok and boards+(RULES['mill_boards'] if mill_can else 0)>=RULES['joinery_boards']
    ok=lambda key,fuel=True:key in rows and rows[key]['linked'] and (fuel or rows[key]['source']!='fuel')
    mill_can,joinery_can=can_run(ok('mill'),ok('joinery'))
    on_fuel=lambda key:key in rows and rows[key]['source']=='fuel'
    fuel_need=mill_can and on_fuel('mill') or joinery_can and on_fuel('joinery')
    if not home:reason='hub site no longer inhabited and owned'
    elif hub['faulted']:reason='configured shock fault requires repair'
    elif not hub['enabled']:reason='governor paused the service'
    elif not fuel_need:
        reason=('no reachable workshop can use inputs' if all(on_fuel(k) for k in rows)
                else 'no fuel-powered workshop can use inputs')
    elif stock['fuel']<RULES['fuel_per_service_turn']:reason='private fuel stock is empty'
    else:reason='paid service available'
    on=reason=='paid service available'
    if not on:mill_can,joinery_can=can_run(ok('mill',False),ok('joinery',False))
    _event_state(ev,s,hub,on,reason,now,'service')
    ran={'mill':mill_can,'joinery':joinery_can}
    for key,row in rows.items():
        a,src,can=row['asset'],row['source'],ran[key]
        if src=='fuel':
            reachable=row['path'] is not None
            why=(reason if not on else 'owned road corridor is unavailable' if not reachable
                 else 'required input or buffer unavailable' if not can else 'service and inputs available')
            if not reachable and home and hub['enabled'] and not hub['faulted']:
                why='owned road corridor is unavailable'
            online=on and can
        else:
            why=('workshop site no longer inhabited and owned' if not row['live'] else
                 'river is frozen in winter' if src=='river' and river['frozen'] else
                 'drought: the mill pond is still filling' if src=='river' and not row['linked'] else
                 'wind is calm' if not row['linked'] else
                 'required input or buffer unavailable' if not can else f'{src} power and inputs available')
            online=can
        row['why']=why
        _event_state(ev,s,a,online,why,now,'workshop')
    if on:
        fueled={'fuel':-RULES['fuel_per_service_turn']}
        _modify(out,s,fueled)
        _record(ev,s,'service_paid','One game fuel token funded this whole service turn.',hub,deltas=fueled)
    mill,joinery=own['mill'],own['joinery']
    if joinery_can and boards>=cap:
        change={'boards':-RULES['joinery_boards'],'tools':RULES['joinery_tools']}
        _modify(out,s,change)
        _record(ev,s,'joinery_produced','Existing boards yielded one market tool.',joinery,deltas=change)
        joinery_can=False
    if mill_can:
        change={'timber':-RULES['mill_timber'],'boards':RULES['mill_boards']}
        _modify(out,s,change)
        _record(ev,s,'mill_produced',TEXT['mill'][rows['mill']['source']=='fuel'],mill,deltas=change)
    if joinery_can:
        change={'boards':-RULES['joinery_boards'],'tools':RULES['joinery_tools']}
        _modify(out,s,change)
        _record(ev,s,'joinery_produced',TEXT['joinery'][rows['joinery']['source']=='fuel'],joinery,deltas=change)
    for key,row in rows.items():
        a,src,pond=row['asset'],row['source'],row['pond']
        if src=='river' and ran[key]:
            a['pond']-=ENERGY_RULES['pond_per_run'];pond['used']=ENERGY_RULES['pond_per_run'];pond['after']=a['pond']
        detail={'pond':pond,'river':{k:river[k] for k in ('season','frozen','drought')}} if pond else {}
        if src=='wind':detail['wind']=deepcopy(wind)
        if src=='fuel':detail['service']='on' if on else 'off'
        _record(ev,s,'works_power',
                f"The {key} {'ran on ' + src if ran[key] else 'stood idle'} this round: {row['why']}.",
                a,source=src,ran=ran[key],reason=row['why'],**detail,deltas={})
    if not 0<=own['boards']<=cap:raise ValueError('board buffer left its limits')


def _energy_order(c,out,s,a,obs,now,ev,fail):
    """Install a water wheel or wind sails on a works, or switch the source a works runs on."""
    order,target=a['order'],a['target'];own=out['infrastructure'][s]
    if order=='set_works_power':
        aid,_,src=target.rpartition('@');asset=next((x for x in (own['mill'],own['joinery']) if x and x['id']==aid),None)
        if not asset or src not in ('fuel',asset.get('free_source')) or src==asset['power']:
            fail('the works or its source is no longer available');return
        before=asset['power'];asset['power']=src
        _record(ev,s,'works_power_set',f'The governor switched the works from {before} to {src}.',asset,
                source=src,previous=before,deltas={})
        return
    src=ENERGY_SOURCE[order];cost=ENERGY_COST[order]
    asset=next((x for x in (own['mill'],own['joinery']) if x and x['id']==target),None)
    if (not asset or asset.get('free_source') or _live_site(out,asset['settlement'],s) is None
            or src not in legal_sources(c,asset['tile'])):
        fail('requires an inhabited works without a free source on a legal tile');return
    if a['effort']<cost['effort'] or out['seats'][s]['timber']<cost['timber']:
        fail('requires more allotted work or private timber');return
    paid={'timber':-cost['timber']}
    _modify(out,s,paid)
    asset.update(free_source=src,power=src,**({'pond':0} if src=='river' else {}))
    _record(ev,s,'energy_installed',f"Fitted {'a water wheel' if src=='river' else 'wind sails'} to the works.",
            asset,source=src,order=order,deltas=paid)


def advance(c,w,out,active,obs,i,ev):
    """Run after market updates, current road state, and land claims."""
    now=i+1;shock=now in c['infrastructure']['shock_turns'];energy=c.get('energy_sources')
    if energy:
        # Under energy sources every seat's works and their records are private to that seat.
        public=ev
        def ev(kind,s,desc,**kw):
            if s is not None:kw.setdefault('private_to',[s])
            return public(kind,s,desc,**kw)
        out['energy']['last_wind']=wind=wind_draw(c['seed'],now)
        _record(ev,None,'wind_draw',f"The public wind is {wind['wind']} this round (seeded draw {wind['draw']}).",
                round=now,draw=wind['draw'],wind=wind['wind'],deltas={})
    if shock:
        for s,local in sorted(out['infrastructure'].items()):
            hub=local['hub']
            if hub:
                hub['faulted']=True
                _record(ev,s,'service_fault','A neutral scenario shock put the installed service hub out of order.',
                        hub,deltas={})
    if c['infrastructure'].get('yard_repair'):
        for s,local in sorted(out['infrastructure'].items()):
            job=local.get('yard_repair_pending')
            if not job or job['complete_no_earlier_than']>now:continue
            hub=local['hub']
            if not hub or hub['id']!=job['hub'] or not _live_site(out,hub['settlement'],s,True):
                del local['yard_repair_pending']
                _record(ev,s,'service_yard_repair_aborted','The paid job lost its authorized hub site.',hub,
                        repair=job['id'],private_to=[s],deltas={})
            elif shock:
                _record(ev,s,'service_yard_repair_held','A new fictional shock delayed the paid repair without extra spend.',
                        hub,repair=job['id'],private_to=[s],deltas={})
            else:
                del local['yard_repair_pending'];hub['faulted']=False
                _record(ev,s,'service_yard_repair_completed','The prepaid yard repair reopened the fictional hub.',
                        hub,repair=job['id'],private_to=[s],deltas={})
    for s,a in sorted(active.items()):
        order,target=a['order'],a['target']
        if (order not in ORDERS and not (order==YARD_REPAIR and c['infrastructure'].get('yard_repair'))
            and not (order in ENERGY_ORDERS and energy)):continue
        own=out['infrastructure'][s];hub=own['hub']
        def fail(reason):
            _record(ev,s,'infrastructure_deferred',f'{order}: {reason}.',order=order,reason=reason,deltas={})
        if target not in obs[s]['targets'][order]:
            fail('target is not available in the recorded observation');continue
        if order in ENERGY_ORDERS:
            _energy_order(c,out,s,a,obs,now,ev,fail);continue
        if order in ('pause_hub','resume_hub'):
            hub['enabled']=order=='resume_hub'
            _record(ev,s,'service_setting',f"The governor {'enabled' if hub['enabled'] else 'paused'} service.",
                    hub,enabled=hub['enabled'],deltas={})
            continue
        if order==YARD_REPAIR:
            if (not hub or not hub['faulted'] or shock or own.get('yard_repair_pending')
                or not _live_site(out,hub['settlement'],s,True)):
                fail('hub is not eligible for the alternate yard repair');continue
            cst=YARD_COST;stock=_stock(out,s)
            if a['effort']<cst['effort'] or stock['yard_timber']<cst['yard_timber'] or stock['fuel']<cst['fuel']:
                _record(ev,s,'service_yard_repair_denied','The alternate repair needs the listed allotted workers and delivered yard materials.',
                        hub,repair_order=YARD_REPAIR,reason='insufficient_real_inputs',private_to=[s],deltas={})
                continue
            used={g:-cst[g] for g in ('yard_timber','fuel')}
            _modify(out,s,used)
            job=own['yard_repair_pending']={'id':f'yard-repair-{now:03d}-{s}','hub':hub['id'],
                   'started_turn':now,'complete_no_earlier_than':now+cst['lead_time_rounds']}
            _record(ev,s,'service_yard_repair_started','Booked a delayed repair with delivered timber and fuel once.',
                    hub,repair=job['id'],complete_no_earlier_than=job['complete_no_earlier_than'],
                    private_to=[s],deltas=used)
            continue
        price=RULES[order];stock=_stock(out,s)
        if a['effort']<price['effort'] or any(stock[k]<price[k] for k in ('timber','tools')):
            fail('requires more allotted work, private timber or existing market tools');continue
        delta={k:-price[k] for k in ('timber','tools') if price[k]}
        if order=='repair_hub':
            if not hub or not hub['faulted'] or shock or not _live_site(out,hub['settlement'],s,True):
                fail('hub is not presently repairable after the shock and site checks');continue
            _modify(out,s,delta)
            hub['faulted']=False
            _record(ev,s,'service_repaired','One actual market tool repaired the fictional service hub.',
                    hub,deltas=delta)
            continue
        key=order.removeprefix('install_')
        place=_live_site(out,target,s,key=='hub')
        if (not place or own[key] or key!='hub' and
            (not hub or _connected(out,s,hub['tile'],place['tile']) is None)):
            fail('requires an inhabited owned site and an open road connection to service');continue
        _modify(out,s,delta)
        asset={'id':f'{key}-{s}','seat':s,'tile':place['tile'],'settlement':place['id'],
               'online':False,'reason':'new installation','built_turn':now,'last_turn':now}
        if key=='hub':asset.update(enabled=True,faulted=shock)
        else:
            asset['road_edges']=[]
            if energy:asset.update(power='fuel',free_source=None)
        own[key]=asset
        _record(ev,s,'service_installed' if key=='hub' else 'workshop_installed',
                f"Installed a paid {'service hub' if key=='hub' else key} at the named settlement.",
                asset,deltas=delta)
    for s in sorted(out['infrastructure']):
        if energy:_update_energy(c,out,s,now,ev)
        else:_update_service(w,out,s,now,ev)


def audit_transition(before,after,events):
    """Independently reconcile this module's isolated mutation against event deltas.

    The 'before' state must be captured after earlier modules have finished, and
    'after' before later modules spend the same ledgers; do not claim this audits
    their other edits. Failure rejects a misleading event replay.
    """
    expected={s:_stock(before,s) for s in before['infrastructure']}
    valid={
        'service_installed':{'timber':-RULES['install_hub']['timber'],'tools':-RULES['install_hub']['tools']},
        'service_yard_repair_started':{k:-YARD_COST[k] for k in ('yard_timber','fuel')},
        'service_repaired':{'tools':-RULES['repair_hub']['tools']},
        'workshop_installed':{'timber':-RULES['install_mill']['timber'],'tools':-RULES['install_mill']['tools']},
        'service_paid':{'fuel':-RULES['fuel_per_service_turn']},
        'mill_produced':{'timber':-RULES['mill_timber'],'boards':RULES['mill_boards']},
        'joinery_produced':{'boards':-RULES['joinery_boards'],'tools':RULES['joinery_tools']},
    }
    for ev in events:
        if ev.get('module')!='infrastructure':continue
        seat=ev['seat'];deltas=ev['deltas']
        if seat is None and ev['kind']=='wind_draw' and deltas=={}:continue
        want=({'timber':-ENERGY_COST[ev.get('order')]['timber']} if ev['kind']=='energy_installed'
              and ev.get('order') in ENERGY_COST else valid.get(ev['kind'],{}))
        if seat not in expected or deltas!=want:
            raise ValueError('invalid infrastructure ledger event')
        for k,n in deltas.items():expected[seat][k]+=n
        if any(n<0 for n in expected[seat].values()) or expected[seat]['boards']>RULES['board_capacity']:
            raise ValueError('infrastructure event violates stock limits')
    if expected!={s:_stock(after,s) for s in after['infrastructure']}:
        raise ValueError('infrastructure ledger reconciliation failed')
    return True
