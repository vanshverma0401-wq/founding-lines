"""Optional fictional habitat continuity tied to actual removals and funded care."""
from copy import deepcopy
from world import around

ORDERS=('protect_habitat','restore_habitat')
RULES={'quality_max':6,'quality_min':0,'stress_cut_at':4,'restoration_duration':3,
       'protect_effort':1,'restore_effort':2,'restore_timber':2}
PROMPT=("Visible groves have a fictional habitat continuity index. Heavy real wood extraction "
        "reduces it; conservation protects and lets adjacent habitat reinforce recovery. A paid "
        "restoration has a duration and closes that grove to harvesting while active.")


def initialize(w):
    w['habitat']={k:{'tile':k,'quality':5,'protected_by':None,'restore_until':0}
                  for k in w['resources']['groves']}


def observe(w,s,o):
    vis=o['resources']['groves']
    own=o['own_tiles']
    visible={k:deepcopy(v) for k,v in w['habitat'].items() if k in vis}
    o['habitat']={'visible':visible,'rules':deepcopy(RULES)}
    o['targets'].update(
        protect_habitat=[k for k in own if k in visible and visible[k]['protected_by']!=s],
        restore_habitat=[k for k in own if k in visible and visible[k]['quality']<5
                         and visible[k]['restore_until']<o['turn']])


def apply(c,w,out,active,obs,i,events,ev,fail):
    now=i+1;geo={z['id']:z for z in c['tiles']};reg=out['habitat']
    loss={}
    for e in events:
        if e['kind']=='forest_stock_drawn':
            k=e['grove'];loss[k]=loss.get(k,0)-e['stock_delta']
    for s,a in sorted(active.items()):
        order,k=a['order'],a['target']
        if order not in ORDERS:continue
        if k not in obs[s]['targets'][order] or out['ownership'].get(k)!=s:
            fail(s,'habitat site is not an observed owned parcel');continue
        need=RULES['protect_effort'] if order=='protect_habitat' else RULES['restore_effort']
        pay=0 if order=='protect_habitat' else RULES['restore_timber']
        seat=out['seats'][s]
        if a['effort']<need or seat['timber']<pay:
            fail(s,'habitat work requires listed effort/materials');continue
        seat['timber']-=pay
        row=reg[k]
        if order=='protect_habitat':
            row['protected_by']=s
        else:
            row['restore_until']=now+RULES['restoration_duration']
            out['resources']['groves'][k]['rest_until']=row['restore_until']
        ev('habitat_order_committed',s,'Registered real land restoration or conservation work.',
           where=k,habitat=k,order=order,deltas={'timber':-pay})
    before=w['habitat']
    for k,v in sorted(reg.items()):
        owner=out['ownership'].get(k)
        if v['protected_by'] is not None and v['protected_by']!=owner:v['protected_by']=None
        active_rest=v['restore_until']>=now
        old=v['quality'];adj=[before[q]['quality'] for q in around(geo[k]) if q!=k and q in before]
        stress=int(loss.get(k,0)>=RULES['stress_cut_at'])
        recovery=(2 if active_rest else int(bool(v['protected_by'] and now%2==0 and (not adj or max(adj)>=4))))
        v['quality']=min(RULES['quality_max'],max(RULES['quality_min'],old-stress+recovery))
        if v['quality']!=old:
            ev('habitat_changed',owner,'Recorded fictional habitat continuity from counted extraction and restoration.',
               where=k,habitat=k,quality_before=old,quality_after=v['quality'],
               counted_cut=loss.get(k,0),scheduled_rest=active_rest,deltas={})
