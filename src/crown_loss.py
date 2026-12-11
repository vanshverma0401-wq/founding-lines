"""Optional abstract crown-control markers for a fictional board simulation."""
from __future__ import annotations
from copy import deepcopy
import politics

ORDERS=('challenge_crown','restore_crown_services')
RULES={'challenge_effort':3,'challenge_timber':2,'fixed_resistance':5,
       'restore_effort':2,'restore_food':3,'restore_timber':1,'restore_turns':2,
       'support_food':2,'support_cycle':2}
PROMPT=("Optional fictional crown marks are not people or physical infrastructure. A known, unprotected "
        "rival crown can be challenged by a listed ready board piece. Recorded board score is allocated "
        "effort plus piece counters against five plus any guarding counters. The highest unopposed winning "
        "claim retires the losing policy seat and shifts the abstract control marker; local population, "
        "food, land ownership and household records stay separate. Civic service pauses. The controller "
        "may commit the listed civic restoration package; support is debited periodically only when "
        "services run. A missed installment pauses them again. A peace agreement bars crown challenges.")


def initialize(w):
    if 'politics' not in w:raise ValueError('Crown loss requires fictional politics')
    homes={q['seat']:q['tile'] for q in w['settlements'] if q['id']==f"home-{q['seat']}"}
    w['crowns']={'sites':{s:{'id':f'crown-{s}','tile':k,'legal_charter':s,'controller':s,
                            'status':'ordinary','transferred_turn':None}
                          for s,k in sorted(homes.items())}}
    return w


def _distance(a,b):
    _,x,y=a.split('-')
    _,u,v=b.split('-')
    return abs(int(x)-int(u))+abs(int(y)-int(v))


def _ready(piece):
    return piece['status'] in ('ready','guarding') and piece['provisions']>0


def _peace(w,turn):
    terms=politics.blocking(w,turn)
    terms.update(tuple(x['parties']) for x in w['treaties'])
    terms.update(tuple(x['parties']) for x in w['ceasefires'] if x['until']>=turn)
    return terms


def observation(w,s,obs):
    sites=w['crowns']['sites']; known=set(obs['contacts'])
    visible={k for k,v in obs['tiles'].items() if v['status']=='known'}
    record={}
    for charter,z in sorted(sites.items()):
        if s in (z['legal_charter'],z['controller']):
            record[charter]=deepcopy(z)
        elif z['tile'] in visible and charter in known:
            record[charter]={k:z[k] for k in ('id','tile','legal_charter','controller','status')}
    candidates=[]
    conflicts=_peace(w,obs['turn'])
    for k,z in sorted(record.items()):
        if k not in known or z['tile'] not in visible or z['status']!='ordinary':continue
        if not politics.rival(w,s,k) or politics.pair(s,k) in conflicts:continue
        for p in sorted(obs.get('units',{}).values(),key=lambda u:u['id']):
            if p['seat']==s and _ready(p) and _distance(z['tile'],p['tile'])<=1:
                candidates.append(f"{p['id']}@{z['id']}")
    obs['crowns']={'sites':record,'rules':deepcopy(RULES)}
    obs['targets'].update(challenge_crown=candidates,
                          restore_crown_services=sorted(z['id'] for z in record.values()
                            if z['controller']==s and z['status']=='suspended'))
    return obs


def _local_event(ev,kind,seat,site,words,**fields):
    ev(kind,seat,words,where=site['tile'],peer=site['legal_charter'] if seat!=site['legal_charter'] else site['controller'],
       private_to=sorted({site['legal_charter'],site['controller'],seat}),crown=site['id'],**fields)


def advance(w,out,active,obs,i,ev,fail,same_turn_peace=()):
    """Resolve toy markers and civilian service after all peace rules, before meals."""
    sites=out['crowns']['sites'];now=i+1
    peace=_peace(out,now)|set(same_turn_peace);claims={}
    def deny(s,why):
        ev('crown_deferred',s,why,order=active[s]['order'],reason=why,private_to=[s],deltas={})
    for k,z in sorted(sites.items()):
        if z['status']=='ordinary':continue
        old=z['controller'];new=out['politics']['charters'][k]['controller']
        if new!=old:
            z['controller']=new
            _local_event(ev,'crown_controller_succeeded',new,z,'Successor charter inherited the board marker, not the civilian assets.',
                         controller_before=old,controller_after=new,deltas={})
        if z['status']=='restoring' and z['service_ready']==now:
            z.update(status='serving',support_due=now+RULES['support_cycle'],administration=new)
            _local_event(ev,'crown_services_restored',new,z,'Previously funded civilian services reopened.',
                         administration=new,next_support=z['support_due'],deltas={})
        if z['status']=='serving' and z['support_due']<=now:
            stock=out['seats'][new];qty=RULES['support_food']
            if stock['food']>=qty and politics.is_active(out,new):
                stock['food']-=qty;z['support_due']=now+RULES['support_cycle']
                _local_event(ev,'crown_service_supported',new,z,'Paid the recorded administering charter support once.',
                             next_support=z['support_due'],deltas={'food':-qty})
            else:
                z.update(status='suspended',suspended_turn=now,administration=None)
                _local_event(ev,'crown_service_unfunded',new,z,'Support was not available; civilian services paused.',
                             deltas={})
    for s,a in sorted(active.items()):
        order,k=a['order'],a['target']
        if order not in ORDERS:continue
        if not politics.is_active(out,s) or k not in obs[s]['targets'].get(order,[]):
            deny(s,'The recorded crown choice or active charter is unavailable.');continue
        stock=out['seats'][s]
        if order=='restore_crown_services':
            site=sites[k.removeprefix('crown-')]
            f,t,e=RULES['restore_food'],RULES['restore_timber'],RULES['restore_effort']
            if site['controller']!=s or site['status']!='suspended' or a['effort']<e or stock['food']<f or stock['timber']<t:
                deny(s,'Restoration needs the recorded controller, public supplies and civic work.');continue
            stock['food']-=f;stock['timber']-=t
            site.update(status='restoring',service_ready=now+RULES['restore_turns'])
            _local_event(ev,'crown_recovery_funded',s,site,'Provided supplies for civilian service restoration.',
                         ready_turn=site['service_ready'],deltas={'food':-f,'timber':-t})
            continue
        piece,crown=k.rsplit('@',1);key=crown.removeprefix('crown-');site=sites[key]
        if (site['status']!='ordinary' or not politics.rival(out,s,key) or politics.pair(s,key) in peace):
            deny(s,'A recorded restraint or changed board charter prevents this claim.');continue
        unit=out['units'].get(piece)
        if (not unit or unit['seat']!=s or not _ready(unit) or _distance(unit['tile'],site['tile'])>1
            or a['effort']<RULES['challenge_effort'] or stock['timber']<RULES['challenge_timber']):
            deny(s,'The board token or its abstract allocation is no longer eligible.');continue
        defense=RULES['fixed_resistance']+sum(g['members'] for g in out['units'].values()
                    if g['seat']==key and g['tile']==site['tile'] and g['status']=='guarding' and _ready(g))
        score=a['effort']+unit['members']
        if score<=defense:
            _local_event(ev,'crown_claim_refused',s,site,'The claim did not exceed the recorded board threshold.',
                         board_score=score,threshold=defense,deltas={})
            continue
        claims.setdefault(key,[]).append((score,s,defense))
    winners={}
    for key,choices in sorted(claims.items()):
        best=max(x[0] for x in choices)
        through=[x for x in choices if x[0]==best]
        if len(through)==1:winners[key]=through[0]
        for _,seat,_ in choices:
            if len(through)!=1 or seat!=through[0][1]:
                deny(seat,'The simultaneous board claim did not uniquely lead.')
    # No controller may take a crown while itself losing a crown in this phase.
    for key,(score,s,threshold) in sorted(winners.items()):
        if s in winners:
            deny(s,'Simultaneous transfers lacked a continuing receiving charter.');continue
        site=sites[key]
        charter=out['politics']['charters'][key]
        out['seats'][s]['timber']-=RULES['challenge_timber']
        site.update(status='suspended',controller=s,transferred_turn=now,administration=None)
        charter.update(status='retired',controller=s,retired_turn=now,cause=site['id'],reason='board-control')
        for k,old_charter in out['politics']['charters'].items():
            if k!=key and old_charter['status']=='retired' and old_charter['controller']==key:
                old_charter['controller']=s
        relation=politics.relation(out,s,key)
        relation.update(status='ended',ended_turn=now)
        _local_event(ev,'crown_control_transferred',s,site,
                     'The crown marker changed control and retired one governor; civilian assets and the legal home remain separate.',
                     prior_controller=key,controller=s,board_score=score,threshold=threshold,
                     deltas={'timber':-RULES['challenge_timber']})
