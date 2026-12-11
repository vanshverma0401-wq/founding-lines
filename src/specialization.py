"""Paid settlement-level storage and craft specializations with service upkeep."""
from __future__ import annotations

from copy import deepcopy

ORDERS=('begin_development','work_development','cancel_development','maintain_development')
COSTS={'begin_development':(2,0),'work_development':(2,0),
       'cancel_development':(0,0),'maintain_development':(1,1)}
RULES={'storeyard':{'timber':3,'work_turns':2,'food_capacity':8},
       'toolworks':{'timber':4,'fuel':1,'work_turns':2},
       'maintenance_interval':5,'work_effort':2,'maintenance_effort':1,'maintenance_timber':1}
PROMPT=(
    "Once a settlement has a proved local harvest and your granary, you may build a storeyard; "
    "it adds eight real storage capacity while kept in service. Toolworks need new Fuel and Tools "
    "in stock and consume one fuel up front. A maintained toolworks can convert one timber and two fuel "
    "into two tools on a make_tools order. Begin either by named settlement@role, work it on two later turns, "
    "cancel for half the timber, or maintain a completed role with one effort and one timber. "
    "A chart record is not a building; settlement biographies record actual effects."
)


def initialize(w):
    w['development']={'projects':{},'completed':{}}
    return w


def _sites(w,s):
    return {t['id']:t for t in w['settlements'] if t['seat']==s and
            (t['id']==f'home-{s}' or t.get('development')=='inhabited')}


def _dist(a,b):
    ax,ay=map(int,a.split('-')[1:]);bx,by=map(int,b.split('-')[1:])
    return abs(ax-bx)+abs(ay-by)


def prerequisites(w,s,t):
    workshops=w.get('market',{}).get('workshops',{}).get(s,{})
    state=w['seats'][s]
    return {'storeyard':{'granary':'granary' in state['projects'],
                         'local_harvest':any(f['seat']==s and f['status']=='harvested' and f['reserve']>0 and
                                             _dist(t['tile'],f['tile'])<=2 for f in w['fields'].values())},
            'toolworks':{'market_rules':bool(workshops),'fuel_in_stock':workshops.get('fuel',0)>=1,
                         'tools_in_stock':workshops.get('tools',0)>=1}}


def observation(w,s,o):
    state=w['development'];sites=_sites(w,s)
    projects={k:deepcopy(q) for k,q in sorted(state['projects'].items()) if q['seat']==s}
    completed={k:deepcopy(q) for k,q in sorted(state['completed'].items()) if q['seat']==s}
    gates={k:prerequisites(w,s,t) for k,t in sites.items()}
    o['development']={'projects':projects,'completed':completed,'prerequisites':gates,
                      'rules':deepcopy(RULES),
                      'verified_tool_output':bool(toolworks(w,s,o['turn']))}
    o['targets'].update(
        begin_development=sorted(k+'@'+role for k,rows in gates.items() if k not in projects and k not in completed
                                 for role,checks in rows.items() if all(checks.values())),
        work_development=sorted(projects),
        cancel_development=sorted(projects),
        maintain_development=sorted(completed),
    )
    return o


def toolworks(w,s,turn):
    state=w.get('development',{});sites=_sites(w,s)
    return next((r['id'] for k,r in sorted(state.get('completed',{}).items()) if
                 k in sites and r['seat']==s and r['role']=='toolworks' and r['active'] and
                 r['maintained_until']>=turn),None)


def advance(w,out,active,obs,i,ev):
    turn=i+1;d=out['development'];towns={t['id']:t for t in out['settlements']}
    for k,q in sorted(d['completed'].items()):
        if q['active'] and q['maintained_until']<turn:
            q['active']=False
            delta=-RULES['storeyard']['food_capacity'] if q['role']=='storeyard' else 0
            if delta:out['seats'][q['seat']]['capacity']+=delta
            if k in towns:towns[k]['specialization_status']='inactive'
            ev('development_interrupted',q['seat'],'Specialized service lapsed at its proved maintenance deadline.',
               where=q['tile'],development=k,role=q['role'],deltas={'capacity':delta} if delta else {})
    for s,a in sorted(active.items()):
        order,target=a['order'],a['target']
        if order not in ORDERS:continue
        seat=out['seats'][s]
        def fail(reason):
            ev('development_deferred',s,'Settlement development: '+reason+'.',order=order,reason=reason,deltas={})
        if target not in obs[s]['targets'][order]:
            fail('not available in your recorded observation');continue
        if order=='begin_development':
            site,role=target.split('@',1); t=_sites(out,s).get(site)
            if not t or site in d['projects'] or site in d['completed'] or not all(prerequisites(out,s,t)[role].values()):
                fail('the prerequisites or settlement changed');continue
            rules=RULES[role]; timber=rules['timber'];fuel=rules.get('fuel',0)
            if a['effort']<RULES['work_effort'] or seat['timber']<timber:
                fail(f'requires two effort and {timber} timber');continue
            seat['timber']-=timber
            if fuel:out['market']['workshops'][s]['fuel']-=fuel
            d['projects'][site]={'id':site,'seat':s,'tile':t['tile'],'role':role,
                'started_turn':turn,'work':0,'timber_paid':timber,'fuel_paid':fuel}
            t.update(specialization=role,specialization_status='building')
            ev('development_queued',s,'Paid once for specialized local works.',
               where=t['tile'],development=site,role=role,fuel_paid=fuel,
               module='specialization',
               deltas={'timber':-timber,**({'fuel':-fuel} if fuel else {})})
        elif order=='cancel_development':
            q=d['projects'].pop(target);refund=q['timber_paid']//2;seat['timber']+=refund
            if target in towns:
                towns[target].pop('specialization',None);towns[target].pop('specialization_status',None)
            ev('development_cancelled',s,'Cancelled the unfinished works and returned half the timber.',
               where=q['tile'],development=target,role=q['role'],deltas={'timber':refund})
        elif order=='work_development':
            q=d['projects'][target];t=_sites(out,s).get(target)
            if not t:
                fail('this seat no longer controls the inhabited site');continue
            if a['effort']<RULES['work_effort'] or turn<=q['started_turn']:
                fail('requires two effort in a later turn');continue
            q['work']+=1
            needed=RULES[q['role']]['work_turns']
            if q['work']==needed:
                del d['projects'][target]
                q.update(active=True,completed_turn=turn,maintained_until=turn+RULES['maintenance_interval'])
                d['completed'][target]=q;t['specialization_status']='active';t['level']=max(2,t['level'])
                added=RULES[q['role']].get('food_capacity',0)
                seat['capacity']+=added
                ev('development_completed',s,'Activated a locally specialized service with real capacity or output.',
                   where=q['tile'],development=target,role=q['role'],maintained_until=q['maintained_until'],
                   deltas={'capacity':added} if added else {})
            else:
                ev('development_worked',s,'Committed a paid work stage.',where=q['tile'],
                   development=target,role=q['role'],progress=q['work'],required=needed,deltas={})
        else:
            q=d['completed'][target]
            if a['effort']<RULES['maintenance_effort'] or seat['timber']<RULES['maintenance_timber']:
                fail('requires one effort and one timber');continue
            reactivated=not q['active']
            seat['timber']-=RULES['maintenance_timber']
            q.update(active=True,maintained_until=turn+RULES['maintenance_interval'])
            cap=RULES[q['role']].get('food_capacity',0) if reactivated else 0
            seat['capacity']+=cap
            if target in towns:towns[target]['specialization_status']='active'
            ev('development_serviced',s,'Paid for continued specialized operation.',
               where=q['tile'],development=target,role=q['role'],reactivated=reactivated,
               maintained_until=q['maintained_until'],deltas={'timber':-RULES['maintenance_timber'],**({'capacity':cap} if cap else {})})
