"""Optional prepaid finite tending contracts for existing fictional fields."""
from copy import deepcopy

import economics
import world
from politics import is_active

START='commission_field_crew'
CANCEL='cancel_field_crew'
ORDERS=(START,CANCEL)
COSTS={START:[2,0],CANCEL:[0,0]}
RULES={'commission_effort':2,'food_per_work_round':1,'farm_workers_per_work_round':1}
PROMPT=("Commission_field_crew adopts an already-sown, immature manual crop: 2 effort plus one food "
        "ration for each remaining tend round. It does not advance the plot that round. On a later round "
        "with at least one farm worker and no special field order, one allocated farm worker tends instead "
        "of producing ordinary food, consuming one booked ration. With zero farm workers or a field order "
        "the crew pauses. On maturity the contract closes: harvest remains a separate optional order. "
        "Cancel_field_crew refunds remaining rations, keeps work already done, and uses no effort. "
        "An active crew and an on-sowing standing cycle are exclusive. No other choices are prescribed.")


def eligible(w,s,fid):
    plot=w['fields'].get(fid,{})
    return (plot.get('seat')==s and w['ownership'].get(plot.get('tile')) in (None,s) and
            plot.get('status') in ('planted','tended') and not plot.get('standing') and
            plot['progress']<world.RULES['field_maturity'])


def standing(w,s):
    return any(f['seat']==s and f.get('standing') and f['status'] in ('planted','tended')
               for f in w['fields'].values())


def observation(w,s,o):
    crew=deepcopy(w['farm_work_orders'].get(s));own=o['own']
    offers={}
    if not o.get('governor_inactive'):
        if not crew and not standing(w,s):
            for fid in sorted(o['fields']):
                if not eligible(w,s,fid):continue
                n=world.RULES['field_maturity']-o['fields'][fid]['progress']
                offers[fid]={'work_rounds':n,'food_to_book':n,'opening_food_covers':own['food']>=n,
                             'effort':RULES['commission_effort']}
        if crew and 'plant_cycle' in o['targets']:
            o['targets']['plant_cycle']=[]
        o['targets'].update({START:list(offers),CANCEL:[crew['field']] if crew else []})
    o['farm_work_orders']={'active':crew,'commission_terms':offers,'rules':deepcopy(RULES)}
    return o


def assignments(w,active,obs,cycle):
    """Products and crop cannot spend the same worker."""
    can={}
    for s,a in active.items():
        q=w['farm_work_orders'].get(s)
        if (q and not obs[s].get('governor_inactive') and a['farm']>0 and
            a['order'] not in economics.FIELD_ORDERS+ORDERS and not cycle.get(s) and
            eligible(w,s,q['field']) and w['fields'][q['field']]['cycles']==q['field_cycle'] and q['rations']>=1):
            can[s]=q['field']
    return can


def close(out,s,now,ev,reason):
    q=out['farm_work_orders'].pop(s)
    unused=q['rations']
    out['seats'][s]['food']+=unused
    ev('field_crew_closed',s,'Closed the tending contract; the crop was not harvested automatically.',
       field=q['field'],crew=q['id'],reason=reason,food_returned=unused,
       private_to=[s],deltas={'food':unused,'crew_food':-unused})


def advance(w,out,active,obs,now,index,homes,ev,work):
    for s,a in sorted(active.items()):
        old=w['farm_work_orders'].get(s)
        q=out['farm_work_orders'].get(s)
        o=a['order']; fid=a['target']
        if old:
            p=out['fields'][old['field']]
            if o==CANCEL and fid in obs[s]['targets'].get(CANCEL,[]):
                close(out,s,now,ev,'cancelled')
            elif s in work:
                p['progress']+=1;p['status']='tended';p['last_turn']=now
                p['water'],p['water_source']=world.local_water(w,s,p['tile'],index,homes)
                q['rations']-=1;q['work_turns']+=1
                ev('field_tended',s,'A booked farm worker advanced the field without harvesting.',
                   where=p['tile'],field=p['id'],crew=q['id'],progress=p['progress'],farm_workers=1,
                   crew_ration_used=1,private_to=[s],deltas={'crew_food':-1})
                if p['progress']>=world.RULES['field_maturity']:close(out,s,now,ev,'mature')
            elif p['progress']>=world.RULES['field_maturity']:close(out,s,now,ev,'mature_by_manual_work')
            else:
                ev('field_crew_paused',s,'No ration or crop progress was spent this round.',field=q['field'],crew=q['id'],
                   reason='not_assigned',private_to=[s],deltas={})
        elif o==START:
            terms=obs[s]['farm_work_orders']['commission_terms'].get(fid)
            seat=out['seats'][s]
            reason=('target_unavailable' if not terms or not eligible(out,s,fid) else
                    'insufficient_effort' if a['effort']<RULES['commission_effort'] else
                    'insufficient_food' if seat['food']<terms['food_to_book'] else None)
            if reason:
                ev('field_crew_deferred',s,'The stated tending contract could not be booked.',
                   field=fid,order=o,reason=reason,private_to=[s],deltas={})
                continue
            p=out['fields'][fid];f=terms['food_to_book'];seat['food']-=f
            crew=out['farm_work_orders'][s]={'id':f'crew-{s}-{now:03d}','field':fid,'field_cycle':p['cycles'],
                'rations':f,'booked_turn':now,'work_turns':0}
            ev('field_crew_commissioned',s,'Booked existing crop tending with finite food rations.',
               where=p['tile'],field=fid,crew=crew['id'],food_booked=f,
               private_to=[s],deltas={'food':-f,'crew_food':f})


def reconcile(out,now,ev):
    for s,q in sorted(out['farm_work_orders'].items()):
        f=out['fields'].get(q['field'],{})
        if f.get('seat')!=s or out['ownership'].get(f.get('tile')) not in (None,s) or f.get('cycles')!=q['field_cycle']:
            close(out,s,now,ev,'site_unavailable')
        elif not is_active(out,s):
            close(out,s,now,ev,'charter_inactive')
