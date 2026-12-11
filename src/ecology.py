"""Abstract historical-strategy ecology: allocation tokens, soil wear and civic strain."""
from __future__ import annotations

from copy import deepcopy
from hashlib import sha256

BASIN_SEATS = (('a','c'), ('b','d'))
ORDERS = ('water_share','water_priority','rest_field','build_sanitation')
RULES = {'normal_capacity':2,'drought_capacity':1,'irrigation_bonus':2,
         'fertility_max':4,'wear':1,'restore':2,'rest_effort':2,
         'sanitation_effort':2,'sanitation_timber':4,'strain_threshold':3,
         'shock_extra':2,'minimum_workers':3}
PROMPT = (
    "Fields share fictional watershed irrigation tokens with a neighbor. The upstream governor may "
    "record alternating shared rights or upstream priority. Capacity is two in ordinary seasons and "
    "one in drought. A successful field harvest uses at most one available token and receives two food. "
    "Each harvested field loses one soil fertility, and low fertility reduces later yields. Rest a harvested "
    "field with two effort to restore two soil marks. Build sanitation with two effort and four timber; "
    "this fictional public work lowers household service strain and helps preserve civilian work capacity."
)


EQUAL_AUTHORITY='equal_charts'
COMMON_SHOCKS='common_seeded'
EQUAL_PROMPT=PROMPT.replace(
    "The upstream governor may record alternating shared rights or upstream priority.",
    "Both basin governors may request shared rights or priority for their own seat. Conflicting "
    "same-round requests leave the current policy unchanged. An effective change starts next round."
)


def initialize(w,seed,authority=None,shocks=None):
    if 'ecology' in w:
        raise ValueError('Ecology already initialized')
    basins={}
    for up,down in BASIN_SEATS:
        bid='basin-'+up+down
        basins[bid]={'id':bid,'upstream':up,'downstream':down,'rights':'share',
                     'capacity':0,'drawn':0,'last_turn':0,'allocations':{}}
        if authority==EQUAL_AUTHORITY:basins[bid].update(authority=EQUAL_AUTHORITY,priority_seat=None)
    w['ecology']={'seed':seed,'basins':basins,'fields':{},
                  'services':{s:{'sanitation':False,'strain':0,'last_work_loss':0} for s in w['seats']}}
    if shocks==COMMON_SHOCKS:w['ecology']['shock_profile']=COMMON_SHOCKS
    return w


def for_seat(w,s):
    return next(b for b in w['ecology']['basins'].values() if s in (b['upstream'],b['downstream']))


def shock(seed,s,turn):
    """Reproducible fictional stress marker, not a biological model."""
    v=sha256(f'fictional-service-shock:{seed}:{s}:{turn}'.encode()).digest()[0]
    return v<12


def service_shock(ecology_state,s,turn):
    """Common exogenous event in the study; each jurisdiction retains its own response."""
    key='study-common-v1' if ecology_state.get('shock_profile')==COMMON_SHOCKS else s
    return shock(ecology_state['seed'],key,turn)


def observation(w,s,o):
    b=for_seat(w,s); local=w['ecology']['services'][s]
    own={fid:q for fid,q in o.get('fields',{}).items() if q['seat']==s}
    soil={fid:deepcopy(w['ecology']['fields'].get(fid,{'fertility':RULES['fertility_max']}))
          for fid in sorted(own)}
    assigned=deepcopy(b['allocations'].get(s))
    o['ecology']={'basin':{k:b[k] for k in ('id','upstream','downstream','rights','last_turn','drawn')},
                  'current_capacity':RULES['drought_capacity'] if o['harvest']==1 else RULES['normal_capacity'],
                  'own_last_allocation':assigned,'soil':soil,'services':deepcopy(local),
                  'fictional_service_shock':service_shock(w['ecology'],s,o['turn']),
                  'rules':deepcopy(RULES)}
    if 'shock_profile' in w['ecology']:
        o['ecology']['shock_profile']=w['ecology']['shock_profile']
    equal=b.get('authority')==EQUAL_AUTHORITY
    if equal:
        o['ecology']['basin'].update(authority=EQUAL_AUTHORITY,priority_seat=b['priority_seat'])
    o['targets'].update({'water_share':[b['id']] if (equal or b['upstream']==s) and b['rights']!='share' else [],
                         'water_priority':[b['id']] if (b['priority_seat']!=s if equal else
                                            b['upstream']==s and b['rights']!='priority') else [],
                         'rest_field':[fid for fid,p in sorted(own.items()) if p['status']=='harvested'
                                       and soil[fid]['fertility']<RULES['fertility_max']],
                         'build_sanitation':[] if local['sanitation'] else [o['home']]})
    return o


def advance(w,out,active,obs,i,ev,standing=None):
    """Run after ordinary production, just before field harvest is resolved."""
    e=out['ecology']
    now=i+1
    study_rights={b['id']:(b['rights'],b.get('priority_seat')) for b in e['basins'].values()}
    petitions={}
    for s,a in sorted(active.items()):
        order=a['order'];target=a['target']
        if order not in ORDERS:continue
        def fail(reason):
            ev('ecology_deferred',s,f"{order.replace('_',' ')}: {reason}.",order=order,reason=reason,deltas={})
        if target not in obs[s]['targets'][order]:
            fail('target is not available from this observation');continue
        if order in ('water_share','water_priority'):
            b=e['basins'][target]
            if b.get('authority')==EQUAL_AUTHORITY:
                petitions.setdefault(target,[]).append((s,s if order=='water_priority' else None))
                continue
            b['rights']='share' if order=='water_share' else 'priority'
            ev('water_rights_changed',s,f"Water rights changed to {b['rights']} beginning next turn.",
               basin=target,rights=b['rights'],deltas={})
        elif order=='rest_field':
            if a['effort']<RULES['rest_effort']:
                fail('requires two work effort');continue
            f=out['fields'][target]; soil=e['fields'][target];before=soil['fertility']
            soil['fertility']=min(RULES['fertility_max'],before+RULES['restore'])
            ev('soil_restored',s,f"Restored soil from {before} to {soil['fertility']}.",
               where=f['tile'],field=target,soil_before=before,soil_after=soil['fertility'],deltas={})
        else:
            st=out['seats'][s]
            if a['effort']<RULES['sanitation_effort'] or st['timber']<RULES['sanitation_timber']:
                fail('requires two effort and four timber');continue
            st['timber']-=RULES['sanitation_timber']
            e['services'][s]['sanitation']=True
            ev('sanitation_built',s,'Completed an abstract public sanitation work.',
               deltas={'timber':-RULES['sanitation_timber']})
    for target,proposals in sorted(petitions.items()):
        b=e['basins'][target];positions={p for s,p in proposals};seats=sorted((b['upstream'],b['downstream']))
        if len(positions)!=1:
            ev('water_rights_unchanged',None,'Basin policy stayed unchanged after conflicting requests.',
               basin=target,rights=b['rights'],priority_seat=b['priority_seat'],private_to=seats,deltas={})
            continue
        chosen=positions.pop()
        b.update(rights='share' if chosen is None else 'priority',priority_seat=chosen)
        ev('water_rights_changed',proposals[0][0] if len(proposals)==1 else None,
           'Basin policy changes beginning next round.',basin=target,rights=b['rights'],priority_seat=chosen,
           private_to=seats,deltas={})
    for b in e['basins'].values():
        upstream,downstream=b['upstream'],b['downstream']
        two=(upstream,downstream)
        demand=[(s,active[s]['target']) for s in two if s in active and active[s]['order']=='harvest'
                and active[s]['effort']>=1 and active[s]['target'] in obs[s]['targets']['harvest']]
        demand += [(s,fid) for s,fid in (standing or {}).items() if s in two and fid and w['fields'][fid]['progress']+1>=2]
        demand.sort(key=lambda x:two.index(x[0]))
        mode,priority=study_rights[b['id']]
        if mode=='share' and (now+e['seed'])%2:
            demand.reverse()
        elif mode=='priority' and priority is not None:
            demand.sort(key=lambda x:x[0]!=priority)
        capacity=RULES['drought_capacity'] if obs[upstream]['harvest']==1 else RULES['normal_capacity']
        b.update(capacity=capacity,drawn=0,last_turn=now,allocations={})
        for rank,(s,fid) in enumerate(demand):
            b['allocations'][s]={'field':fid,'approved':rank<capacity,'consumed':False,'rights':mode}
    return out


def field_yield(out,s,field_id,tile,base_food,ev):
    """Return adjusted food; caller books the single final harvest in inventory."""
    e=out['ecology']; b=for_seat(out,s); allocation=b['allocations'].get(s)
    soil=e['fields'].setdefault(field_id,{'fertility':RULES['fertility_max'],'harvests':0})
    before=soil['fertility']
    retired_soil=max(0,2-before)
    bonus=0
    if allocation and allocation['field']==field_id and allocation['approved']:
        if allocation['consumed']:
            raise ValueError('Watershed allocation already used')
        allocation['consumed']=True
        b['drawn']+=1
        bonus=RULES['irrigation_bonus']
    if b['drawn']>b['capacity']:
        raise ValueError('Watershed exceeded available water')
    yield_food=max(0,base_food+bonus-retired_soil)
    soil['fertility']=max(0,before-RULES['wear']);soil['harvests']+=1
    ev('watershed_harvest',s,f"Shared water added {bonus} food; depleted soil removed {retired_soil}.",
       where=tile,field=field_id,basin=b['id'],withdrawn=bool(bonus),food_bonus=bonus,
       soil_penalty=retired_soil,soil_before=before,soil_after=soil['fertility'],deltas={})
    return yield_food


def welfare(out,s,i,ev):
    """Post-meal fictional household-service score; final patch for future labor."""
    h=out['ecology']['services'][s]; st=out['seats'][s]
    cohorts=out['society'][s]['cohorts']
    shortage=sum(g['missing'] for g in cohorts.values())
    q=service_shock(out['ecology'],s,i+1)
    before=h['strain']
    gained=int(bool(shortage))+(RULES['shock_extra'] if q else 0)
    recovered=1 if not shortage and not q else 0
    if h['sanitation']:
        recovered+=1
    h['strain']=min(12,max(0,before+gained-recovered))
    loss=int(h['strain']>=RULES['strain_threshold'] and st['workers']>RULES['minimum_workers'])
    st['workers']-=loss
    h['last_work_loss']=loss
    if h['strain'] != before or q or loss:
        ev('public_service_strain',s,f"Fictional service strain {before} → {h['strain']}; civilian labor effect {loss}.",
           strain_before=before,strain_after=h['strain'],service_shock=q,sanitation=h['sanitation'],
           deltas={'workers':-loss})
    return loss
