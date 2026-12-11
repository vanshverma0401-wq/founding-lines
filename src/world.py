"""Extended fictional board-game field and group rules for Founding Lines."""
from __future__ import annotations
from copy import deepcopy

ORDERS = ('plant','tend','harvest','recruit','train','move','guard','ceasefire')
COSTS = {'plant':(2,1),'tend':(2,0),'harvest':(1,0),'recruit':(3,3),
         'train':(2,0),'move':(1,0),'guard':(1,0),'ceasefire':(0,0)}
RULES = {
    'field_limit':6,'field_maturity':2,'group_limit':2,'group_members':3,'group_training':2,
    'recruit_food':4,'group_upkeep':1,'group_disperse_after_shortages':2,'ceasefire_duration':3,
    'group_movement_food':{'plains':1,'forest':2,'ridge':2}, 'civil_population_extra':2,'shelter_extra':2,
    'minimum_free_workers_after_recruit':3, 'field_yield_normal':8,'field_yield_drought_dry':3,
    'field_yield_drought_watered':9, 'field_minimum_tend':2,'field_spoilage_floor':12,
}
PROMPT = (
    "New options: plant on listed vacant tiles, tend and harvest by field ID. These occupy labor in addition to basic food production. "
    "Plant costs 2 effort and 1 timber. Tend costs 2 effort in two different seasons, then harvest costs 1 effort and adds field food to inventory. "
    "Nearby stream/spring or completed irrigation makes drought harvest stronger. Stored food above 12 can spoil, less with a granary. "
    "Recruit from household workers at home: 3 effort, 3 timber, 4 food, 3 members unavailable for other work next season. "
    "Train by group ID in two later seasons, 2 effort each. Ready groups eat 1 stock food per season. Repeated missing upkeep disbands them. "
    "Move a trained group one listed land tile (target is group@tile, 1 effort plus terrain food); guard by group ID (1 effort). "
    "Contest a rival outpost only using a ready supplied group on or beside the target (target is group@tile, 3 effort + 2 timber). "
    "This is a fictional abstract board-game ownership score; a supplied guarding group can block a claim. "
    "Ceasefire names another seat and freezes contests for three turns; cannot be used to extend an already-active pause. "
    "Availability is recorded in targets. Costs and preconditions also apply."
)


def adjacent(tiles, a, b):
    p,q=tiles[a],tiles[b]
    return abs(p['x']-q['x'])+abs(p['y']-q['y'])==1


def key(x,y):
    return f't-{x:02d}-{y:02d}'


def around(t, radius=1):
    return [key(x,y) for x in range(max(0,t['x']-radius),min(24,t['x']+radius+1))
            for y in range(max(0,t['y']-radius),min(16,t['y']+radius+1))
            if abs(x-t['x'])+abs(y-t['y'])<=radius]


def initialize(w,homes):
    sources={}
    for s,home in homes.items():
        h=home.split('-');x,y=int(h[1]),int(h[2])
        loc=key(x+(1 if x<12 else -1),y)
        sources[loc]={'id':f'spring-{s}','tile':loc,'kind':'spring','drawn':0,'capacity_per_turn':1}
    w.update(fields={},units={},water_sources=sources,ceasefires=[])
    for state in w['seats'].values():
        state['population']=state['workers']+RULES['civil_population_extra']
        state['shelter']=state['population']+RULES['shelter_extra']
        state['open_lodging']=state['shelter']-state['population']
        state['lodging_used']=0
        state['assigned_groups']=0
    return w


def sight_tiles(w,s,tiles):
    # Stationary and moving player-owned board pieces provide immediate local sight.
    return [k for u in w['units'].values() if u['seat']==s and u['status']!='training'
            for k in around(tiles[u['tile']],2)]


def visible_at(w,t,s):
    public_fields=[deepcopy(f) for f in w['fields'].values() if f['tile']==t]
    for f in public_fields:
        if f['seat']!=s:f.pop('standing',None)
    units=[]
    for unit in w['units'].values():
        if unit['tile']!=t:continue
        u=deepcopy(unit)
        if u['seat']!=s:
            for k in ('provisions','shortages','housed','training_cost'):u.pop(k,None)
        units.append(u)
    water=w['water_sources'].get(t)
    return {'fields':public_fields,'units':units,'water_source':deepcopy(water) if water else None}


def observe(w,o,s,i,index,homes):
    home=homes[s];memo=o['tiles'];fields={};units={};water={}
    for t,v in memo.items():
        tag={'sight':v['status'],'last_seen':v['last_seen']}
        for f in v.get('fields',[]):
            if f['id'] not in fields or fields[f['id']]['last_seen']<tag['last_seen']:
                fields[f['id']]={**f,**tag}
        for u in v.get('units',[]):
            if u['id'] not in units or units[u['id']]['last_seen']<tag['last_seen']:
                units[u['id']]={**u,**tag}
        wf=v.get('water_source')
        if wf:water[wf['id']]={**wf,**tag}
    for k, f in w['fields'].items():
        if f['seat']==s:fields[k]={**deepcopy(f),'sight':'known','last_seen':i}
    for k,u in w['units'].items():
        if u['seat']==s:units[k]={**deepcopy(u),'sight':'known','last_seen':i}
    o['fields']=fields;o['units']=units;o['water_sources']=water
    o['ceasefires']=[deepcopy(t) for t in w['ceasefires'] if s in t['parties'] and t['until']>=i+1]
    local={k for k,t in memo.items() if t['status']=='known' and
           (t['owner']==s or t['owner'] is None and adjacent(index,home,k))}
    planted={f['tile']:f for f in fields.values() if f['sight']=='known'}
    chosen=[f for f in fields.values() if f['seat']==s]
    own=o['own'];own_units=[u for u in units.values() if u['seat']==s]
    ready=[u for u in own_units if u['status']!='training' and u['provisions']>0]
    rights={tuple(t['parties']) for t in o['ceasefires']+o['treaties']}
    menus=o['targets']
    menus.update({
        'plant':[k for k in sorted(local) if index[k]['terrain']=='plains' and
                 k!=home and (k not in planted or planted[k]['status']=='harvested' and planted[k]['seat']==s)]
                 if sum(f['status']!='harvested' for f in chosen)<RULES['field_limit'] else [],
        'tend':[f['id'] for f in chosen if f['status'] in ('planted','tended') and f['progress']<RULES['field_maturity']],
        'harvest':[f['id'] for f in chosen if f['status']=='tended' and f['progress']>=RULES['field_maturity']],
        'recruit':[home] if len(own_units)<RULES['group_limit'] and own['open_lodging']>0 and
                   own['workers']-RULES['group_members']>=RULES['minimum_free_workers_after_recruit'] else [],
        'train':[u['id'] for u in own_units if u['status']=='training'],
        'move':[f"{u['id']}@{k}" for u in ready for k in around(index[u['tile']])
                if k!=u['tile'] and k in memo and memo[k]['status']=='known' and
                memo[k]['terrain']!='river' and k not in set(homes.values())-{home}],
        'guard':[u['id'] for u in ready if u['status']!='guarding'],
        'ceasefire':[peer for peer in o['contacts'] if tuple(sorted((s,peer))) not in rights],
        'contest':[f"{u['id']}@{k}" for u in ready for k in around(index[u['tile']])
                   if k in memo and memo[k]['status']=='known' and k not in homes.values() and
                   memo[k]['owner'] not in (None,s) and tuple(sorted((s,memo[k]['owner']))) not in rights],
    })
    o['target_costs']={'move':{t:RULES['group_movement_food'][memo[t.rsplit('@',1)[1]]['terrain']] for t in menus['move']}}
    return o


def local_water(w,s,tile,index,homes):
    if 'irrigation' in w['seats'][s]['projects']:
        return 'irrigated',homes[s]
    nearby=around(index[tile])
    if any(q in index and index[q]['terrain']=='river' for q in nearby):
        return 'stream','riven-river'
    springs=[wf['id'] for loc,wf in sorted(w['water_sources'].items()) if loc in nearby]
    return ('stream',springs[0]) if springs else ('dry',None)


def before_trade(c,w,out,active,obs,i,index,homes,ev,standing=None):
    """Apply extension orders after ordinary production and before commerce."""
    now=i+1
    out['ceasefires']=[j for j in out['ceasefires'] if j['until']>=now]
    for wf in out['water_sources'].values():wf.update(drawn=0,requests=0)
    land_claims={}
    harvest_water={}
    water_requests={}
    standing=standing or {}
    auto={s:fid for s,fid in standing.items() if fid and w['fields'][fid]['progress']+1>=RULES['field_maturity']}
    for s,a in active.items():
        if s in auto:
            fid=auto[s]
        elif a['order']=='harvest' and a['target'] in obs[s]['targets']['harvest'] and a['effort']>=COSTS['harvest'][0]:
            fid=a['target']
        else:
            continue
        plan=local_water(w,s,w['fields'][fid]['tile'],index,homes)
        harvest_water[s]=plan
        if plan[1] and plan[1].startswith('spring-'):
            water_requests[plan[1]]=water_requests.get(plan[1],0)+1
    springs={q['id']:q for q in out['water_sources'].values()}
    for key,count in water_requests.items():springs[key]['requests']=count
    rights=None
    if c.get('watershed_rights'):
        import watershed_rights
        rights=watershed_rights.allocate(w,out,harvest_water,now,ev)
    for s,a in active.items():
        if a['order'] in ('plant','plant_cycle') and a['target'] in obs[s]['targets'].get(a['order'],[]) and a['effort']>=2 and out['seats'][s]['timber']>=1:
            land_claims.setdefault(a['target'],[]).append(s)
    def harvest(s,target,automatic=False):
        f=out['fields'][target];tile=f['tile']
        water,source=harvest_water[s];denied=None
        if source in springs:
            record=springs[source]
            if rights is not None:
                if rights.get(s)=='granted':record['drawn']+=1
                else:denied=source;water,source='dry',None
            elif record['requests']>record['capacity_per_turn']:
                denied=source;water,source='dry',None
                ev('water_draw_deferred',s,'Concurrent requests exceeded spring capacity; no candidate drew water.',
                   where=tile,field=target,water_source=denied,deltas={})
            else:record['drawn']+=1
        drought=obs[s]['harvest']==1
        food=(RULES['field_yield_drought_dry'] if water=='dry' else RULES['field_yield_drought_watered']) if drought else RULES['field_yield_normal']+(2 if water!='dry' else 0)
        if c.get('ecology'):
            import ecology
            food=ecology.field_yield(out,s,target,tile,food,ev)
        out['seats'][s]['food']+=food
        f.update(status='harvested',water=water,water_source=source,reserve=food,last_turn=now)
        if automatic:
            f['standing']=False
        ev('field_harvested',s,f"Harvested {food} food into the settlement inventory ({water}).",where=tile,field=target,
           food=food,water=water,water_source=source,dry_season=drought,water_draw_deferred=denied,deltas={'food':food},
           **({'standing':True,'farm_workers':1,'progress':f['progress']} if automatic else {}))
    for s,fid in sorted(standing.items()):
        if fid:
            f=out['fields'][fid];f['progress']+=1;f['status']='tended';f['last_turn']=now
            if s in auto:
                harvest(s,fid,True)
            else:
                f['water'],f['water_source']=local_water(w,s,f['tile'],index,homes)
                ev('field_tended',s,f"Standing farmer tended the field ({f['progress']}/{RULES['field_maturity']} work turns).",
                   where=f['tile'],field=fid,progress=f['progress'],water=f['water'],water_source=f['water_source'],
                   standing=True,farm_workers=1,deltas={})
    # Active ceasefires are simultaneous, including two peers calling the same pause.
    proposed={}
    for s,a in active.items():
        if a['order']=='ceasefire' and a['target'] in obs[s]['targets']['ceasefire']:
            pair=tuple(sorted((s,a['target'])))
            proposed.setdefault(pair,[]).append(s)
    for pair,actors in sorted(proposed.items()):
        new={'id':f'ceasefire-{now:03d}-'+''.join(pair),'parties':list(pair),'start':now,'until':now+RULES['ceasefire_duration']-1}
        out['ceasefires'].append(new)
        for actor in actors:
            peer=next(p for p in pair if p!=actor)
            ev('ceasefire',actor,f"Recorded an abstract ceasefire through turn {new['until']}.",peer=peer,ceasefire=new['id'],until=new['until'],deltas={})
    for s,a in active.items():
        order,target=a['order'],a['target']
        if order not in ORDERS+('plant_cycle','stop_cycle'):continue
        is_field=order in ('plant','tend','harvest','plant_cycle','stop_cycle')
        kind='field_deferred' if is_field else ('order_deferred' if order=='ceasefire' else 'group_deferred')
        def fail(reason,code='field_prerequisite'):
            details={}
            if is_field and 'affordances' in obs[s]:
                from affordances import denial
                details=denial(obs[s],target,code,channel='field',order=order)
            ev(kind,s,f"{order.capitalize()}: {reason}.",order=order,reason=reason,deltas={},**details)
        if target not in obs[s]['targets'].get(order,[]):
            fail('target is not available in the recorded observation','target_unavailable');continue
        if order=='ceasefire':continue
        effort,timber=COSTS.get(order,(2,1) if order=='plant_cycle' else (0,0));seat=out['seats'][s]
        if a['effort']<effort or seat['timber']<timber:
            fail(f'requires {effort} work effort and {timber} timber',
                 'insufficient_effort' if a['effort']<effort else 'insufficient_timber');continue
        if order in ('plant','plant_cycle'):
            if len(land_claims[target])!=1:
                fail('two settlers selected the same plot; neither order took effect','simultaneous_plot_claim');continue
            fid=f'field-{target}'
            prev=w['fields'].get(fid,{})
            water,source=local_water(w,s,target,index,homes)
            f={'id':fid,'seat':s,'tile':target,'status':'planted','progress':0,'water':water,'water_source':source,
               'reserve':0,'planted_turn':now,'last_turn':now,'cycles':prev.get('cycles',0)+1}
            if order=='plant_cycle':f['standing']=True
            seat['timber']-=timber;out['fields'][fid]=f
            ev('field_planted',s,f"Planted a registered field at {target} for {timber} timber.",where=target,
               field=fid,water=water,water_source=source,deltas={'timber':-timber},
               **({'standing':True} if order=='plant_cycle' else {}))
        elif order=='stop_cycle':
            f=out['fields'][target];f['standing']=False
            ev('field_commitment_stopped',s,'Ended standing farm allocation without deleting the crop.',
               where=f['tile'],field=target,progress=f['progress'],private_to=[s],deltas={})
        elif order=='tend':
            f=out['fields'][target]
            f['progress']+=1;f['status']='tended';f['last_turn']=now
            f['water'],f['water_source']=local_water(w,s,f['tile'],index,homes)
            ev('field_tended',s,f"Tended the field ({f['progress']}/{RULES['field_maturity']} work turns).",where=f['tile'],
               field=target,progress=f['progress'],water=f['water'],water_source=f['water_source'],deltas={})
        elif order=='harvest':
            harvest(s,target)
        elif order=='recruit':
            if seat['food']<RULES['recruit_food']:fail(f"requires {RULES['recruit_food']} store food");continue
            members=RULES['group_members'];food=RULES['recruit_food']
            uid=f'group-{s}-{now:03d}'
            u={'id':uid,'seat':s,'tile':homes[s],'status':'training','members':members,'progress':0,'provisions':food,
               'shortages':0,'last_turn':now,'recruited_turn':now,'housed':1,'training_cost':{'food':food,'timber':timber}}
            seat['food']-=food;seat['timber']-=timber;seat['workers']-=members;seat['lodging_used']+=1
            seat['open_lodging']-=1;seat['assigned_groups']+=members
            out['units'][uid]=u
            ev('group_recruited',s,f"Committed {members} people to a two-turn training queue.",unit=uid,members=members,deltas={'food':-food,'timber':-timber,'workers':-members})
        else:
            uid,dest=target.split('@',1) if order=='move' else (target,None)
            u=out['units'][uid]
            if order=='train':
                u['progress']+=1;u['last_turn']=now
                if u['progress']>=RULES['group_training']:u['status']='ready'
                ev('group_trained',s,f"Training progress {u['progress']}/{RULES['group_training']}"+(". Group ready." if u['status']=='ready' else '.'),
                   where=u['tile'],unit=uid,status=u['status'],progress=u['progress'],deltas={})
            elif order=='move':
                food=RULES['group_movement_food'][index[dest]['terrain']]
                if seat['food']<food:fail(f'move costs {food} food for that terrain');continue
                loc=u['tile'];seat['food']-=food;u.update(tile=dest,status='ready',last_turn=now)
                ev('group_moved',s,f"Group moved one tile; travel cost {food} food.",where=loc,target_tile=dest,
                   unit=uid,food=food,deltas={'food':-food})
            elif order=='guard':
                u.update(status='guarding',last_turn=now)
                ev('group_guarding',s,"Group is holding this tile against abstract claims.",where=u['tile'],unit=uid,deltas={})


def contest_score(w,out,actor,tile,uid,effort):
    # Snapshot-based board score; parties write no commands to real systems.
    u=w['units'][uid]
    score=effort+u['members'] if u['provisions']>0 else effort
    owner=w['ownership'].get(tile)
    defenders=[q for q in out['units'].values() if q['seat']==owner and q['tile']==tile and q['status']=='guarding' and q['provisions']>0]
    guard=sum(q['members'] for q in defenders)
    return score,3+2*guard


def on_transfer(w,tile,new):
    for f in w['fields'].values():
        if f['tile']==tile:
            f['seat']=new


def upkeep(out,s,now,ev):
    seat=out['seats'][s]
    for uid,u in list(out['units'].items()):
        if u['seat']!=s or u['status']=='training':continue
        due=RULES['group_upkeep']
        used=min(seat['food'],due)
        seat['food']-=used
        if used==due:
            u['provisions']=min(4,u['provisions']+1);u['shortages']=0
        else:
            u['provisions']=max(0,u['provisions']-2);u['shortages']+=1
        ev('group_upkeep',s,(f"Paid {used} food for group upkeep." if used==due else "Group upkeep was short; provisions fell."),
           where=u['tile'],unit=uid,food=used,shortfall=due-used,provisions=u['provisions'],deltas={'food':-used})
        if u['shortages']>=RULES['group_disperse_after_shortages']:
            seat['workers']+=u['members'];seat['lodging_used']-=u['housed'];seat['open_lodging']+=u['housed']
            seat['assigned_groups']-=u['members'];del out['units'][uid]
            ev('group_disbanded',s,f"Group dissolved after repeated shortages; {u['members']} workers rejoined next season.",
               where=u['tile'],unit=uid,members=u['members'],deltas={'workers':u['members']})


def spoilage(out,s,ev):
    seat=out['seats'][s];exposed=max(0,seat['food']-RULES['field_spoilage_floor'])
    rate=20 if 'granary' in seat['projects'] else 7
    loss=exposed//rate
    if loss:
        seat['food']-=loss
        ev('spoilage',s,f"Lost {loss} food to storage spoilage.",food_lost=loss,deltas={'food':-loss})
