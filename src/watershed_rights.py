"""Optional finite shared spring supply and negotiated access in the fictional simulator."""
from copy import deepcopy
from collections import defaultdict

ORDERS=('offer_water_access','accept_water_access','revoke_water_access','restore_watershed')
RULES={'initial':2,'capacity':2,'normal_recharge':1,'dry_recharge':0,'term':4,'offer_life':2,
       'restoration_timber':3,'restoration_effort':2,'restoration_turns':3}
PROMPT=("Springs carry a finite supply and recharge in non-dry seasons. Their recorded steward can invite "
        "a known governor to share a spring, after that governor knows the same source. Accept by ID. "
        "A dated permit enables future draws. Shared shortages rotate across eligible participants; "
        "eligible draws are never inferred from a hidden source. A costed stewardship restoration boosts "
        "recharge on later dry turns. A dry allocation remains a legal harvest but loses the water benefit.")


def initialize(w):
    w['watershed']={'springs':{
        src['id']:{'id':src['id'],'tile':tile,'steward':src['id'].removeprefix('spring-'),
                   'storage':RULES['initial'],'protected_until':0,'last_grantee':None,'last_allocation':{}}
        for tile,src in sorted(w['water_sources'].items())},'permits':{}}
    for src in w['water_sources'].values():src.update(mode='stored',capacity_per_turn=RULES['capacity'])
    return w


def observation(w,s,obs):
    state=w['watershed'];known=obs['water_sources'];contacts=obs['contacts'];now=obs['turn']
    # Nearby source records enter world observations only through existing discovery.
    affected={k:deepcopy(q) for k,q in state['permits'].items() if s in (q['steward'],q['guest'])}
    sources={}
    for k,src in sorted(state['springs'].items()):
        if k not in known and src['steward']!=s:continue
        d={key:deepcopy(v) for key,v in src.items() if key not in ('last_grantee','last_allocation')}
        if k in known and known[k].get('sight')!='known' and src['steward']!=s:
            d={key:d[key] for key in ('id','tile','steward')}
        if src['steward']==s:d['last_allocation']=deepcopy(src['last_allocation'])
        else:
            d['last_allocation']={p:deepcopy(result) for p,result in src['last_allocation'].items() if p==s}
        sources[k]=d
    obs['watershed']={'sources':sources,'permits':affected,'rules':deepcopy(RULES)}
    owned=[q for q in sources.values() if q['steward']==s]
    obs['targets'].update(
        offer_water_access=[f"{peer}@{q['id']}" for peer in sorted(contacts) for q in owned
           if not any(p['source']==q['id'] and p['guest']==peer and p['status'] in ('offered','active') for p in affected.values())],
        accept_water_access=sorted(k for k,p in affected.items() if p['guest']==s and p['status']=='offered'
                                    and p['expires']>=now and p['source'] in known),
        revoke_water_access=sorted(k for k,p in affected.items() if s==p['steward'] and p['status'] in ('offered','active')),
        restore_watershed=sorted(q['id'] for q in owned if q['protected_until']<now and
                                 obs['own']['timber']>=RULES['restoration_timber']))
    return obs


def _private(ev,kind,s,q,text,**fields):
    ev(kind,s,text,private_to=sorted({q['steward'],q['guest']}),permit=q['id'],**fields)


def advance(w,out,active,obs,i,ev):
    """Advance dated permits and the real spring storage before crop water booking."""
    local=out['watershed'];now=i+1
    for k,q in sorted(local['springs'].items()):
        original=w['watershed']['springs'][k]
        dry=next(iter(obs.values()))['harvest']==1
        amount=(RULES['dry_recharge'] if dry else RULES['normal_recharge'])
        if dry and original['protected_until']>=now:amount+=1
        before=q['storage'];q['storage']=min(RULES['capacity'],before+amount)
        q['last_allocation']={}
        if q['storage']!=before:
            ev('spring_recharged',q['steward'],'The local spring recharged its finite storage.',
               where=q['tile'],source=k,storage_before=before,storage_after=q['storage'],private_to=[q['steward']],deltas={})
    for _,q in sorted(local['permits'].items()):
        if (q['status']=='offered' and q['expires']<now) or (q['status']=='active' and q['until']<now):
            q.update(status='expired',ended_turn=now)
            _private(ev,'water_access_expired',q['steward'],q,'The dated spring-use permission expired.',deltas={})
    # Revocation precedes acceptance, but all changes start next turn for harvest.
    requested=sorted(active.items(),key=lambda x:(x[1]['order']!='revoke_water_access',x[0]))
    for s,a in requested:
        order,t=a['order'],a['target']
        if order not in ORDERS:continue
        def fail(reason):
            ev('watershed_deferred',s,reason,order=order,reason=reason,private_to=[s],deltas={})
        if t not in obs[s]['targets'].get(order,[]):
            fail('No eligible spring or dated consent was recorded.');continue
        if order=='offer_water_access':
            peer,source=t.split('@')
            oid=f'water-{now:03d}-{s}'
            q={'id':oid,'steward':s,'guest':peer,'source':source,'status':'offered','expires':now+RULES['offer_life']}
            local['permits'][oid]=q
            _private(ev,'water_access_offered',s,q,'Offered a recorded local spring-use permit.',deltas={})
        elif order=='accept_water_access':
            q=local['permits'][t]
            if q['status']!='offered':
                fail('The permit was no longer open for consent.');continue
            q.update(status='active',start=now+1,until=now+RULES['term'])
            _private(ev,'water_access_ratified',s,q,'Accepted a dated shared spring-use permit.',starts=now+1,ends=q['until'],deltas={})
        elif order=='revoke_water_access':
            q=local['permits'][t]
            q.update(status='revoked',ended_turn=now)
            _private(ev,'water_access_revoked',s,q,'Closed this local access grant for later turns.',deltas={})
        else:
            q=local['springs'][t];stock=out['seats'][s];timber=RULES['restoration_timber']
            if q['steward']!=s or stock['timber']<timber or a['effort']<RULES['restoration_effort']:
                fail('Restoration needs the recorded steward, timber, and work.');continue
            stock['timber']-=timber
            q['protected_until']=now+RULES['restoration_turns']
            ev('watershed_restored',s,'Committed work and supplies to increase later dry recharge.',
               where=q['tile'],source=t,ready_turn=now+1,protected_until=q['protected_until'],deltas={'timber':-timber})


def allocate(w,out,harvests,now,ev):
    """Return spring request results for actual field harvests in the same turn."""
    local=out['watershed'];rows=defaultdict(list)
    for s,(mode,k) in harvests.items():
        if k in local['springs']:rows[k].append(s)
    decisions={}
    for k,requests in sorted(rows.items()):
        spring=local['springs'][k]
        authorized={spring['steward']}|{p['guest'] for p in w['watershed']['permits'].values()
              if p['source']==k and p['status']=='active' and p['start']<=now<=p['until']}
        roster=sorted(authorized)
        cursor=(roster.index(spring['last_grantee'])+1)%len(roster) if spring['last_grantee'] in roster else 0
        ranked=roster[cursor:]+roster[:cursor]
        for s in ranked:
            if s not in requests:continue
            if spring['storage']>0:
                spring['storage']-=1
                decisions[s]='granted'
                spring['last_grantee']=s
            else:decisions[s]='depleted'
        for s in sorted(requests):
            if s not in authorized:decisions[s]='no-right'
            spring['last_allocation'][s]=decisions[s]
            ev('spring_draw' if decisions[s]=='granted' else 'spring_draw_unavailable',s,
               'Booked one spring water unit.' if decisions[s]=='granted' else 'The field could not book this source.',
               where=spring['tile'],source=k,result=decisions[s],private_to=sorted({s,spring['steward']}),deltas={})
    return decisions
