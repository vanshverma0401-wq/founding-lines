"""Optional stores at an actual colony with shortage-triggered civilian supply."""
from collections import deque
from copy import deepcopy
from civic import RULES as CIVIC_RULES

ORDERS=('establish_town_pantry','stock_town_pantry','open_town_supply','hold_town_supply')
COSTS={'establish_town_pantry':(2,3),'stock_town_pantry':(1,0),
       'open_town_supply':(1,0),'hold_town_supply':(0,0)}
RULES={'capacity':8,'batch':4,'dispatch_cap':2,'harvest_max_age':4,'radius':1}
PROMPT=("Owned inhabited colonies can pay 3 timber and 2 effort to open a pantry. "
        "Move four food from private stock with one effort against a listed freshly harvested nearby "
        "plot cycle, once per cycle across all towns. A funded pantry protects that actual separate stock. "
        "Open a standing supply policy at one effort or hold it at no effort. With an open maintained "
        "own-road chain, a later private meal shortage and the public supplement policy, move at most two "
        "of its food each turn to the existing public meal reserve. A disruption keeps food at the town, "
        "not in an invented shipment. This public contribution does not earmark a particular household.")


def initialize(w):
    w['town_pantry']={'pantries':{},'harvest_claims':{}}


def _towns(w,s):
    return {k:t for k,t in w['settlement_development']['colonies'].items()
            if t['seat']==s and t['population']>0 and w['ownership'].get(t['tile'])==s}


def _home(w,s):
    return next(q['tile'] for q in w['settlements'] if q['id']==f'home-{s}')


def _path(w,start,end,s,closed):
    roads={}
    for k,q in w['civic']['roads'].items():
        a,b=q['endpoints']
        if k in closed or q['seat']!=s or q['condition']!='open' or any(w['ownership'].get(x)!=s for x in (a,b)):continue
        roads.setdefault(a,[]).append((b,k));roads.setdefault(b,[]).append((a,k))
    queue=deque([(start,[])]);seen={start}
    while queue:
        at,trail=queue.popleft()
        if at==end:return trail
        for toward,k in sorted(roads.get(at,[])):
            if toward in seen:continue
            seen.add(toward);queue.append((toward,trail+[k]))
    return None


def _distance(a,b):
    x,y=map(int,a.split('-')[1:]);xx,yy=map(int,b.split('-')[1:])
    return abs(x-xx)+abs(y-yy)


def _batch(w,s,town,field,now):
    if (not field or field['seat']!=s or field['status']!='harvested' or
        w['ownership'].get(field['tile'])!=s or field['reserve']<RULES['batch'] or
        now-field['last_turn']>RULES['harvest_max_age'] or _distance(town['tile'],field['tile'])>RULES['radius']):
        return None
    ident=f"{field['id']}:{field['cycles']}"
    return ident if ident not in w['town_pantry']['harvest_claims'] else None


def observation(w,s,o):
    book=w['town_pantry'];site=_towns(w,s);options={k:[] for k in ORDERS};own={}
    for k,t in sorted(site.items()):
        p=book['pantries'].get(k)
        if not p:
            options['establish_town_pantry'].append(k);continue
        own[k]={**deepcopy(p),'usable_road':_path(w,t['tile'],o['home'],s,set(o.get('public_disruptions',())))}
        options['hold_town_supply' if p['policy']=='supplement' else 'open_town_supply'].append(k)
        if p['stock']+RULES['batch']<=RULES['capacity']:
            options['stock_town_pantry'] += [k+'@'+f['id'] for f in sorted(w['fields'].values(),key=lambda x:x['id'])
                                            if _batch(w,s,t,f,o['turn'])]
    o['targets'].update(options)
    o['town_pantry']={'pantries':own,'rules':deepcopy(RULES)}
    return o


def advance(c,w,out,actions,obs,i,ev):
    now=i+1;book=out['town_pantry'];ds=set(e['edge'] for e in c['route_disruptions'] if e['turn']==now)
    for s,a in sorted(actions.items()):
        order,key=a['order'],a['target']
        if order not in ORDERS:continue
        def fail(reason):
            ev('town_pantry_deferred',s,'The local pantry action could not resolve.',
               order=order,reason=reason,private_to=[s],deltas={})
        site=key.split('@')[0];p=book['pantries'].get(site);t=_towns(out,s).get(site)
        if key not in obs[s]['targets'][order] or not t:
            fail('town_order_unavailable');continue
        effort,wood=COSTS[order];stock=out['seats'][s]
        if a['effort']<effort or stock['timber']<wood:
            fail('unfunded_local_work');continue
        if order=='establish_town_pantry':
            stock['timber']-=wood
            book['pantries'][site]={'id':site,'seat':s,'tile':t['tile'],'established':now,
                                    'stock':0,'policy':'hold','received':0,'dispatched':0}
            ev('town_pantry_opened',s,'Founded a paid store at the inhabited town.',
               settlement=site,where=t['tile'],private_to=[s],deltas={'timber':-wood})
        elif order=='stock_town_pantry':
            fid=key.split('@')[1];field=out['fields'].get(fid);batch=RULES['batch'];ident=_batch(out,s,t,field,now)
            if not ident or p['stock']+batch>RULES['capacity'] or stock['food']<batch:
                fail('no_unclaimed_harvest_or_private_food');continue
            book['harvest_claims'][ident]={'site':site,'seat':s,'turn':now}
            stock['food']-=batch;p['stock']+=batch;p['received']+=batch
            ev('town_pantry_stocked',s,'Moved existing private food under a fresh harvest receipt.',
               settlement=site,where=t['tile'],field=fid,cycle=field['cycles'],private_to=[s],
               deltas={'food':-batch,'pantry_food':batch})
        else:
            p['policy']='supplement' if order=='open_town_supply' else 'hold'
            p['policy_turn']=now
            ev('town_pantry_policy',s,'Changed the dated local supply policy.',
               settlement=site,where=t['tile'],policy=p['policy'],private_to=[s],deltas={})
    for site,p in sorted(book['pantries'].items()):
        s=p['seat'];reserve=out['civic']['reserves'][s]
        if not (p['policy']=='supplement' and p['policy_turn']<now and p['stock'] and
                site in _towns(out,s) and reserve['policy']=='supplement_meals'):continue
        n=min(RULES['dispatch_cap'],p['stock'],CIVIC_RULES['reserve_capacity']-reserve['food'],
              max(0,out['seats'][s]['population']-out['seats'][s]['food']-reserve['food']))
        if n<=0:continue
        route=_path(out,p['tile'],_home(out,s),s,ds)
        if not route:
            ev('town_pantry_supply_blocked',s,'Local food stayed at the town; no open owned road was available.',
               settlement=site,where=p['tile'],reason='no_current_road',private_to=[s],deltas={})
            continue
        p['stock']-=n;p['dispatched']+=n;reserve['food']+=n
        ev('town_pantry_dispatched',s,'Credited existing local pantry food to the active public meal reserve.',
           settlement=site,where=p['tile'],route=route,food=n,private_to=[s],
           deltas={'pantry_food':-n,'public_food':n})
    assert all(p['received']-p['dispatched']-p.get('care_consumed',0)==p['stock'] and 0<=p['stock']<=RULES['capacity']
               for p in book['pantries'].values())
