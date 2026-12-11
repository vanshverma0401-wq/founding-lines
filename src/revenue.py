"""Opt-in civic revenue over fictional game tokens and completed physical freight."""
from __future__ import annotations

from copy import deepcopy

ORDERS=('set_public_dues','set_customs')
DUES=(0,1,2)
CUSTOMS=(0,25,50)
RULES={
    'dues_choices':list(DUES),'customs_choices':list(CUSTOMS),
    'due_every_turns':3,'private_token_floor':2,
    'policy_effect':'New rates apply from the next committed turn. A closed authority cannot administer revenue.',
    'dues':'Due periodically from available local exchange tokens above a protected floor; no arrears or collection.',
    'customs':'Whole goods, rounded down, from an actually delivered new physical payload. Assess each incoming payload once.',
    'customs_scope':'Goods delivered to the recipient only; no fees on posted offers, instant trades or stranded cargo.',
}


def initialize(w):
    if 'revenue' in w:raise ValueError('Revenue already initialized')
    if 'market' not in w:raise ValueError('Public dues require a local exchange token ledger')
    homes={q['seat']:q['tile'] for q in w['settlements'] if q['id']==f"home-{q['seat']}"}
    if set(homes)!=set(w['seats']):raise ValueError('Each seat needs its original budget authority')
    w['revenue']={
        'local':{s:{'authority':homes[s],'rates':{'dues':0,'customs':0},'pending':{},
                    'revision_turn':{'dues':0,'customs':0},
                    'treasury':{'tokens':0,'food':0,'timber':0},'last_dues_turn':0}
                 for s in sorted(homes)},
        'assessments':{},
    }
    return w


def _authority(w,s):
    return w['ownership'].get(w['revenue']['local'][s]['authority'])==s


def _rates_for(local,now):
    return {k:local['pending'][k]['rate'] if (
                k in local['pending'] and local['pending'][k]['effective_turn']<=now) else v
            for k,v in local['rates'].items()}


def _target(name,rate):
    return f'{name}-{rate}'


def observation(w,s,obs):
    local=w['revenue']['local'][s]
    today=obs['turn']
    current=_rates_for(local,today)
    authority=_authority(w,s)
    freight=any(x in w for x in ('civic','transport'))
    own={
        **deepcopy(local),'active_today':current,'authority_controls':authority,
        'history':{k:deepcopy(x) for k,x in sorted(w['revenue']['assessments'].items())
                   if x['recipient']==s},'rules':deepcopy(RULES),
    }
    return own, {
        'set_public_dues':[_target('dues',r) for r in DUES if authority and r!=current['dues']],
        'set_customs':[_target('customs',r) for r in CUSTOMS if authority and freight and r!=current['customs']],
    }


def _incoming(before,after,now):
    previous=before.get('civic',{}).get('cargo',{})
    for k,x in sorted(after.get('civic',{}).get('cargo',{}).items()):
        old=previous.get(k)
        if (not old or old['status']!='traveling' or x['status']!='delivered' or x.get('settled_turn')!=now
            or not all(x.get(a)==old.get(a) for a in ('buyer','seller','food','timber'))):
            continue
        seller,buyer=x['seller'],x['buyer']
        yield 'civic',k,buyer,seller,'food',x['food'],x['food_tile']
        yield 'civic',k,seller,buyer,'timber',x['timber'],x['timber_tile']
    previous=before.get('transport',{}).get('freight',{})
    for k,x in sorted(after.get('transport',{}).get('freight',{}).items()):
        old=previous.get(k)
        if (not old or old['status'] not in ('traveling','held') or x['status']!='delivered' or x.get('delivered_turn')!=now
            or old['recipient']!=x['recipient'] or old['sender']!=x['sender']):
            continue
        good='timber' if 'timber_reserved' in old else 'food'
        if x.get(good+'_reserved')!=0:continue
        yield 'transport',k,x['recipient'],x['sender'],good,old[good+'_reserved'],x['tile']


def advance(w,out,active,obs,i,ev,fail):
    """After physical deliveries, once per turn; before food consumption."""
    now=i+1
    revenue=out['revenue']; assessments=revenue['assessments']
    for s,local in sorted(revenue['local'].items()):
        if not _authority(out,s):continue
        for k,x in sorted(list(local['pending'].items())):
            if x['effective_turn']<=now:
                prior=local['rates'][k]
                local['rates'][k]=x['rate'];local['revision_turn'][k]=now
                del local['pending'][k]
                ev('revenue_policy_active',s,'The dated rate change became active at the local authority.',
                   where=local['authority'],policy=k,rate_before=prior,rate_after=x['rate'],
                   effective_turn=now,deltas={})
        due=local['rates']['dues']
        if not due or now%RULES['due_every_turns']!=0 or local['last_dues_turn']>=now:continue
        wallet=out['market']['workshops'][s]
        paid=min(due,max(0,wallet['tokens']-RULES['private_token_floor']))
        wallet['tokens']-=paid;local['treasury']['tokens']+=paid;local['last_dues_turn']=now
        oid=f'dues:{now}:{s}'
        assessments[oid]={'id':oid,'recipient':s,'turn':now,'kind':'dues',
                          'assessed':due,'collected':paid,'asset':'tokens'}
        ev('public_dues',s,'Transferred available tokens above the protected balance into the local treasury.',
           where=local['authority'],assessment=oid,assessed=due,collected=paid,deltas={'tokens':-paid,'public_tokens':paid})
    for system,oid,s,peer,asset,gross,tile in _incoming(w,out,now):
        key=f'{system}:{oid}:{s}:{asset}'
        if key in assessments or not _authority(out,s) or gross<=0:continue
        local=revenue['local'][s];rate=local['rates']['customs'];stock=out['seats'][s]
        due=gross*rate//100; paid=min(due,max(0,stock[asset]))
        stock[asset]-=paid;local['treasury'][asset]+=paid
        assessments[key]={'id':key,'recipient':s,'turn':now,'kind':'customs','cargo':oid,
                          'system':system,'asset':asset,'rate':rate,'delivered':gross,
                          'assessed':due,'collected':paid}
        if rate:
            ev('customs_assessed',s,'Booked the local customs assessment against this committed delivery once.',
               where=tile,peer=peer,assessment=key,cargo=oid,cargo_system=system,asset=asset,delivered=gross,
               participants=sorted((s,peer)),privacy='participants',private_to=sorted((s,peer)),
               assessed=due,collected=paid,rate=rate,deltas={asset:-paid,'public_'+asset:paid})
    for s,a in sorted(active.items()):
        order,target=a['order'],a['target']
        if order not in ORDERS:continue
        if target not in obs[s]['targets'].get(order,[]) or not _authority(out,s):
            fail(s,'policy not available to the current local authority');continue
        key,rate=target.rsplit('-',1); rate=int(rate)
        if key!=('dues' if order=='set_public_dues' else 'customs') or rate not in (DUES if key=='dues' else CUSTOMS):
            fail(s,'policy rate is invalid');continue
        local=revenue['local'][s]
        local['pending'][key]={'rate':rate,'effective_turn':now+1}
        ev('revenue_policy_set',s,'The local authority scheduled a rate change for next turn.',
           where=local['authority'],policy=key,rate=rate,effective_turn=now+1,deltas={})
