"""Optional finite wildwood reserve; allocations stay visible and conserve stock."""
from collections import defaultdict
from copy import deepcopy
from world import around

ORDERS=('conserve_grove','restore_grove')
MIRRORED='mirrored_study_v1'
MIRRORED_PROMPT=(" In the mirrored research extraction profile, groves are visited in the recorded "
                 "observer-relative usable order. One worker per seat requests a stock unit per pass. "
                 "When a grove cannot cover all equal requests in a pass, no claimant gets that "
                 "indivisible remainder and each worker may use another recorded grove.")


def prepare_extraction(raw,c):
    if raw!=MIRRORED or c.get('study_target_order')!=MIRRORED or not c.get('resources'):
        raise ValueError('resource_extraction_order requires mirrored_study_v1, study_target_order, and resources')
    width,height=c['map_width'],c['map_height']
    tiles={(t['x'],t['y']):t['terrain'] for t in c['tiles']}
    for (x,y),terrain in sorted(tiles.items()):
        if any(tiles[q]!=terrain for q in ((width-1-x,y),(x,height-1-y))):
            raise ValueError(f'Mirrored study extraction requires reflected terrain; mismatch at {x},{y}')
    return MIRRORED


def relative_groves(usable,s,idx,geometry):
    width,height=geometry
    def key(k):
        x,y=idx[k]['x'],idx[k]['y']
        return (width-1-x if s in ('b','d') else x,
                height-1-y if s in ('c','d') else y)
    return sorted(usable,key=key)
RULES={'forest_capacity':18, 'natural_renewal':1,'resting_renewal':3,'restoring_paid':2,
       'rest_turns':2,'conserve_effort':1,'restore_effort':2}
PROMPT=("Wood workers draw from real nearby visible forest parcels. A depleted grove yields no timber. "
        "Normal parcels recover one stock per turn. Conserve a listed grove for faster renewal, or "
        "restore it with two effort and two timber. Shared extraction balances simultaneously and "
        "allocates rationed supply evenly rather than choosing by turn order.")


def initialize(w,c):
    w['resources']={'groves':{t['id']:{'tile':t['id'],'stock':RULES['forest_capacity'],'rest_until':0,
                        'last_cut':None} for t in c['tiles'] if t['terrain']=='forest'}}


def observe(w,s,o,idx,i,geometry=None):
    loc=w['resources']['groves'];home=idx[o['home']];visibility=o['tiles']
    fringe=set(around(home,2))
    for k in o['own_tiles']:
        fringe.update(around(idx[k],1))
    fresh={k:deepcopy(v) for k,v in loc.items() if k in visibility and visibility[k]['status']=='known'}
    usable=sorted(k for k,v in fresh.items() if k in fringe and visibility[k]['owner'] in (None,s))
    if geometry is not None:usable=relative_groves(usable,s,idx,geometry)
    own_or_local=[k for k in usable if visibility[k]['owner']==s or k in around(home,2)]
    o['resources']={'groves':fresh,'usable':usable,'rules':deepcopy(RULES)}
    if geometry is not None:o['resources']['extraction_order']=MIRRORED
    o['targets'].update(conserve_grove=[k for k in own_or_local if fresh[k]['rest_until']<i+1],
                        restore_grove=[k for k in own_or_local if fresh[k]['stock']<=RULES['forest_capacity']-3])


def mirrored_allocate(stock,rows,remaining,now):
    # Decide all intents before touching shared stock. A symmetric tie over
    # indivisible stock has no privileged absolute seat to receive the remainder.
    got={s:0 for s in rows}; drew={}; tied=set()
    while any(remaining.values()):
        asks=defaultdict(list)
        for s,n in remaining.items():
            if not n:continue
            k=next((key for key in rows[s] if key not in tied and stock[key]['stock']),None)
            if k is None:remaining[s]=0
            else:asks[k].append(s)
        for k,seats in asks.items():
            if stock[k]['stock']<len(seats):
                tied.add(k)
                continue
            stock[k]['stock']-=len(seats);stock[k]['last_cut']=now
            for s in seats:
                drew[(s,k)]=drew.get((s,k),0)+1
                got[s]+=1;remaining[s]-=1
    return got,drew


def resolve_initial(w,out,actions,observations,i,ev):
    """Allocate existing stock from self-visible access. Caller books credits once."""
    stock=out['resources']['groves'];now=i+1;rows={s:[] for s in actions}
    remaining={s:a['wood'] for s,a in actions.items()}
    got={s:0 for s in actions}
    for s in remaining:
        local=observations[s]['resources']
        rows[s]=[k for k in local['usable'] if now>local['groves'][k]['rest_until']]
    if all(o['resources'].get('extraction_order')==MIRRORED for o in observations.values()):
        got,drew=mirrored_allocate(stock,rows,remaining,now)
    else:
        seats=sorted(remaining);rank=seats[(now-1)%len(seats):]+seats[:(now-1)%len(seats)]
        drew={}
        while any(n for n in remaining.values()):
            for s in rank:
                if not remaining[s]:continue
                k=next((t for t in rows[s] if stock[t]['stock']),None)
                if k is None:
                    remaining[s]=0
                    continue
                stock[k]['stock']-=1;stock[k]['last_cut']=now
                drew[(s,k)]=drew.get((s,k),0)+1
                got[s]+=1;remaining[s]-=1
    for (s,k),n in sorted(drew.items()):
        ev('forest_stock_drawn',s,f'Allocated {n} parcel timber to civilian wood workers.',
           where=k,grove=k,stock_delta=-n,deltas={})
    return got


def finish(out,actions,obs,i,ev,fail):
    stock=out['resources']['groves'];now=i+1;requests={}
    for s,a in sorted(actions.items()):
        o,k=a['order'],a['target']
        if o not in ORDERS:continue
        if k not in obs[s]['targets'][o]:
            fail(s,'grove unavailable from recorded visibility');continue
        needed=RULES['restore_effort'] if o=='restore_grove' else RULES['conserve_effort']
        if a['effort']<needed:
            fail(s,'assign the recorded restoration effort');continue
        if o=='restore_grove' and out['seats'][s]['timber']<RULES['restoring_paid']:
            fail(s,'not enough timber for restoration supplies');continue
        requests.setdefault(k,[]).append((s,o))
    for k,actors in sorted(requests.items()):
        if len(actors)>1:
            for s,_ in actors:fail(s,'simultaneous site orders competed; no supplies charged')
            continue
        s,o=actors[0];row=stock[k]
        fee=RULES['restoring_paid'] if o=='restore_grove' else 0
        out['seats'][s]['timber']-=fee;row['rest_until']=now+RULES['rest_turns']
        ev('grove_restoration_started',s,'Allocated resources once and marked the grove for regrowth.',
           where=k,grove=k,until=row['rest_until'],deltas={'timber':-fee})
    for tile,v in sorted(stock.items()):
        before=v['stock'];r=RULES['resting_renewal'] if v['rest_until']>=now else RULES['natural_renewal']
        v['stock']=min(RULES['forest_capacity'],before+r)
        if v['stock']>before and v['rest_until']>=now:
            ev('grove_stock_regrew',None,'A rested forest parcel regrew timber stock.',
               where=tile,grove=tile,stock_delta=v['stock']-before,deltas={})
