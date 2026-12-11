"""Voluntary next-term fictional board restraint, independent private consent."""
from copy import deepcopy

ORDERS=('offer_peace_renewal','accept_peace_renewal','refuse_peace_renewal','withdraw_peace_renewal')
DURATIONS=(3,6)
WINDOW=2
PROMPT=("An existing private dated peace may be renewed in its last two pre-expiry turns. "
        "Offer 3 or 6 more rounds with the listed agreement@duration target. The other charter "
        "must choose accept_peace_renewal by the old peace's last round. Either may keep the old "
        "terms without adding new ones: the recipient may refuse and the sender may withdraw "
        "before acceptance. A committed renewal starts immediately after the previous end, "
        "blocks fictional claims and declarations during its dates, and expires normally. "
        "It cannot transfer when a charter retires. It creates no material payments.")


def initialize(p):
    p['peace_renewals']={}


def alive(p,parties):
    return all(p['charters'][k]['status']=='active' for k in parties)


def covered(p,now):
    return {tuple(q['parties']) for q in p.get('peace_renewals',{}).values()
            if q['status'] in ('scheduled','active') and q['starts']<=now<=q['until'] and alive(p,q['parties'])}


def _parents(p):
    return {**{k:q for k,q in p['terms'].items() if q['kind']=='peace'},**p['peace_renewals']}


def _parties(q):
    return q.get('parties',sorted((q['from'],q['to'])))


def _renewable(q,now):
    starts_today=q['status']=='scheduled' and q['starts']==now
    return (starts_today or q['status']=='active') and q['until']-WINDOW<=now<q['until']


def _occupied(p,key):
    return any(x['parent']==key and x['status'] in ('offered','scheduled','active') for x in p['peace_renewals'].values())


def observation(p,s,obs):
    rows={k:deepcopy(q) for k,q in sorted(p['peace_renewals'].items()) if s in q['parties']}
    obs['peace_renewal']={'register':rows,'lengths':list(DURATIONS),'proposal_window':WINDOW}
    local=obs['targets'];now=obs['turn']
    local.update({k:[] for k in ORDERS})
    if not alive(p,[s]):return
    for k,q in sorted(_parents(p).items()):
        members=_parties(q)
        if s in members and alive(p,members) and _renewable(q,now) and not _occupied(p,k):
            local['offer_peace_renewal']+=[f'{k}@{duration}' for duration in DURATIONS]
    for k,q in rows.items():
        if q['status']!='offered' or q['expires']<now or not alive(p,q['parties']):continue
        if q['to']==s:
            local['accept_peace_renewal'].append(k);local['refuse_peace_renewal'].append(k)
        elif q['from']==s:local['withdraw_peace_renewal'].append(k)


def _emit(ev,kind,s,q,text):
    ev(kind,s,text,private_to=q['parties'],renewal=q['id'],parent=q['parent'],
       starts=q['starts'],until=q['until'],deltas={})


def close_retired(p,now,ev):
    for q in p['peace_renewals'].values():
        if q['status'] in ('offered','scheduled','active') and not alive(p,q['parties']):
            q.update(status='retired',ended_turn=now)
            _emit(ev,'peace_renewal_retired',q['from'],q,'The addressed renewal cannot transfer to a new charter.')


def advance(p,active,obs,now,ev):
    rows=p['peace_renewals']
    close_retired(p,now,ev)
    for q in rows.values():
        if q['status']=='active' and now>q['until']:
            q.update(status='completed',ended_turn=now)
            _emit(ev,'peace_renewal_completed',q['from'],q,'The dated restraint ended without initiating a rivalry.')
        elif q['status']=='scheduled' and q['starts']==now:
            q.update(status='active',activated_turn=now)
            _emit(ev,'peace_renewal_active',q['from'],q,'The mutually accepted next dated term took effect.')

    accepted=[]
    for s,a in sorted(active.items()):
        order,target=a['order'],a['target']
        if order not in ORDERS:continue
        def defer(msg):
            ev('peace_renewal_deferred',s,msg,private_to=[s],reason=msg,deltas={})
        if target not in obs[s]['targets'].get(order,()) or not alive(p,[s]):
            defer('No authorized renewal target was available.');continue
        if order=='offer_peace_renewal':
            key,n=target.rsplit('@',1)
            old=_parents(p).get(key)
            if (not old or not _renewable(old,now) or _occupied(p,key)
                    or not alive(p,_parties(old)) or s not in _parties(old)):
                defer('Current restraint is unavailable for a second open renewal.');continue
            until=old['until'];candidates=_parties(old);recipient=next(k for k in candidates if k!=s)
            rid=f'renew-{now:03d}-{s}'
            q={'id':rid,'parent':key,'from':s,'to':recipient,'parties':candidates,'status':'offered',
               'offered_turn':now,'expires':until,'starts':until+1,'until':until+int(n)}
            rows[rid]=q
            _emit(ev,'peace_renewal_offered',s,q,'Proposed a separate future term; current dates do not change.')
            continue
        q=rows[target]
        if q['status']!='offered' or not alive(p,q['parties']) or q['expires']<now:
            defer('The earlier consent docket is no longer open.');continue
        if order=='accept_peace_renewal':
            accepted.append((s,q));continue
        q.update(status='refused' if order=='refuse_peace_renewal' else 'withdrawn',ended_turn=now)
        _emit(ev,'peace_renewal_'+q['status'],s,q,'Closed the proposed term without extending the old dates.')
    for s,q in accepted:
        if q['status']!='offered':
            ev('peace_renewal_deferred',s,'Withdrawal closed this request before consent.',
               private_to=[s],reason='Withdrawal closed this request before consent.',deltas={});continue
        q.update(status='scheduled',accepted_turn=now)
        _emit(ev,'peace_renewal_accepted',s,q,'Independent consent scheduled the next term; no duplicate obligation was created.')
    for q in rows.values():
        if q['status']=='offered' and now>=q['expires']:
            q.update(status='expired',ended_turn=now)
            _emit(ev,'peace_renewal_expired',q['from'],q,'The consent window ended; the extension will not take effect.')
