"""Optional private 2–4 party fictional institution: duties, standing, and relief."""
from copy import deepcopy
from itertools import combinations
import politics
import federation_terms

ORDERS=('invite_federation','ratify_federation','refuse_federation','pay_federation',
        'settle_federation','leave_federation','petition_federation','approve_federation')
RULES={'invite_window':3,'dues_food':2,'interval':2,'minimum_standing':2,
       'relief_food':3,'relief_window':3}
PROMPT=("A federation is a separate private, dated 2–4 party commitment. Invite only listed known peers "
        "and every invitee must individually ratify. Two food are due every other turn. Missed dues suspend "
        "relief access; repay the recorded arrears to regain standing. You may explicitly refuse or leave. "
        "Petitions need other members' recorded approvals, own eligibility, and funded pooled food. "
        "Existing local decisions and declines remain yours.")


def initialize(w,continuity=None,finite=None):
    w['federation']={'charters':{},'petitions':{}}
    if continuity:w['federation']['continuity']=continuity
    if finite:w['federation']['finite']=finite
    return w


def _party(p):
    return sorted(s for s,g in p['membership'].items() if g['status'] not in ('left','authority_retired'))


def _standing(p):
    return sorted(s for s,g in p['membership'].items() if g['status']=='standing')


def observation(w,s,ob):
    reg=w['federation'];t=ob['turn']
    charters={k:deepcopy(p) for k,p in sorted(reg['charters'].items()) if s in _party(p)}
    reviews={k:deepcopy(q) for k,q in sorted(reg['petitions'].items()) if q['charter'] in charters}
    hold=[p for p in charters.values() if p['status'] in ('pending','active') and t<=p.get('term_ends',t)]
    contacts=sorted(peer for peer in ob['contacts'] if politics.is_active(w,peer))
    offers=['@'.join(group) for count in range(1,min(3,len(contacts))+1) for group in combinations(contacts,count)
            if not any(set([s,*group])==set(p['members']) for p in hold)]
    invites=[k for k,p in charters.items() if p['status']=='pending' and s not in p['ratified'] and t<=p['expires']]
    active={k:p for k,p in charters.items() if p['status']=='active' and t<=p.get('term_ends',t)}
    current={k:p for k,p in active.items() if s in _standing(p)}
    suspended={k:p for k,p in active.items() if p['membership'][s]['status']=='suspended'}
    petitions=[k for k,p in current.items() if len(_standing(p))>=2 and t<p.get('term_ends',t+1) and not any(
        x['charter']==k and x['requester']==s and x['status']=='pending' for x in reviews.values())]
    approve=[k for k,r in reviews.items() if r['status']=='pending' and r['requester']!=s
             and r['charter'] in current and r['requester'] in _standing(current[r['charter']])
             and s not in r['approvals'] and r['until']>=t]
    ob['federation']={'charters':charters,'petitions':reviews,'rules':deepcopy(RULES)}
    if reg.get('continuity'):
        ob['federation']['continuing_authority']=(
            'Only a currently governing charter can consent, pay or vote. '
            'Its successor never inherits federation membership or votes. A charter '
            'below two members closes and returns pooled food according to recorded contributions.')

    if reg.get('finite'):ob['federation']['finite_custody']=federation_terms.PROMPT
    ob['targets'].update(
        invite_federation=offers,ratify_federation=invites,refuse_federation=invites,
        pay_federation=[k for k,p in current.items() if t==p['next_due']],
        settle_federation=sorted(suspended),
        leave_federation=sorted(active),petition_federation=petitions,approve_federation=approve)
    return ob


def retire_authorities(reg,out,now,ev):
    """Reconcile private memberships after both governance transitions, before dues or votes."""
    for key,p in sorted(reg['charters'].items()):
        if p['status'] not in ('pending','active'):continue
        before=_party(p)
        fallen=[s for s in before if not politics.is_active(out,s)]
        if not fallen:continue
        # The old addressed recipients may see the last notice; a new authority
        # is never added to this audience or assigned a power over the pool.
        for s in fallen:
            g=p['membership'][s]
            g.update(status='authority_retired',retired_turn=now)
            g['incidents'].append({'turn':now,'status':'authority_retired','food':0})
            ev('federation_authority_ended',s,'A retiring governing authority did not transfer its private seat.',
               federation=key,private_to=before,deltas={})
        for pid,q in sorted(reg['petitions'].items()):
            if q['charter']!=key or q['status']!='pending':continue
            invalid=[s for s in q['approvals'] if s in fallen]
            if invalid:
                q['approvals']=[s for s in q['approvals'] if s not in invalid]
                ev('federation_approval_lapsed',q['requester'],'An old approval no longer represents an active authority.',
                   federation=key,petition=pid,private_to=before,lapsed=invalid,deltas={})
        if p['status']=='pending':
            p.update(status='authority_expired',closed=now)
            ev('federation_authority_expired',p['members'][0],'The old consent roster can no longer ratify.',
               federation=key,private_to=before,deltas={})
        elif len(_party(p))<RULES['minimum_standing']:
            if reg.get('finite'):
                federation_terms.closed(out,p,now,'authority_closed',ev)
                continue
            pool=p['pool']
            paid={s:g['paid'] for s,g in sorted(p['membership'].items()) if g['paid']>0}
            positive=sum(paid.values())
            if pool and not positive:
                raise ValueError('Federation pool lacks a contribution ledger')
            refunded={s:pool*q//positive for s,q in paid.items()} if positive else {}
            remainder=pool-sum(refunded.values())
            # Largest remainder, stable seat ID breaks ties; all residual tokens
            # return to contributors' separate settlement ledgers.
            for s in sorted(paid,key=lambda k:(-(pool*paid[k]%positive),k))[:remainder]:refunded[s]+=1
            for s,q in refunded.items():out['seats'][s]['food']+=q
            p.update(status='authority_closed',closed=now,next_due=None,pool=0,authority_refunds=refunded)
            ev('federation_authority_closed',p['members'][0],'Closed the charter and returned the pool by paid contributions.',
               federation=key,private_to=before,distribution=refunded,deltas={'federation_pool':-pool})


def advance(w,out,active,obs,i,ev):
    now=i+1; reg=out['federation'];requests={}
    def emit(kind,s,text,p,**fields):
        ev(kind,s,text,private_to=sorted(set(_party(p))|{s}),federation=p['id'],**fields)
    def fail(s,why):
        ev('federation_deferred',s,why,private_to=[s],reason=why,deltas={})
    continuity=bool(reg.get('continuity'));finite=bool(reg.get('finite'))
    if continuity:retire_authorities(reg,out,now,ev)
    if finite:
        for p in reg['charters'].values():
            if p['status']=='active' and now>p['term_ends']:
                federation_terms.closed(out,p,now,'term_completed',ev)

    for s,a in sorted(active.items()):
        order,target=a['order'],a['target']
        if order not in ORDERS:continue
        if continuity and not politics.is_active(out,s):
            fail(s,'Governing authority ended before the charter acted.');continue
        if target not in obs[s]['targets'].get(order,()):
            fail(s,'The private institution target was not available under this charter.');continue
        if order=='invite_federation':
            group=sorted((s,*target.split('@')))
            if continuity and any(not politics.is_active(out,seat) for seat in group):
                fail(s,'An invited authority retired before the charter acted.');continue
            pending=next((q for q in reg['charters'].values() if q['status']=='pending' and q['members']==group),None)
            if pending and pending['opened']==now:
                pending['ratified']=sorted(set(pending['ratified'])|{s})
            elif not pending:
                key=f"fed-{now:03d}-"+''.join(group)
                p={'id':key,'members':group,'opened':now,'expires':now+RULES['invite_window'],'ratified':[s],
                   'status':'pending','pool':0,'dues':RULES['dues_food'],'next_due':None,
                   'membership':{k:{'status':'invited','paid':0,'arrears':0,'incidents':[]} for k in group}}
                reg['charters'][key]=p
                emit('federation_invited',s,'Proposed a private dated joint institution.',p,terms=deepcopy(RULES))
            else: fail(s,'An existing invitation already occupies the parties.')
        else:
            if continuity:
                charter=reg['charters'].get(target)
                if order=='approve_federation':
                    petition=reg['petitions'].get(target)
                    charter=petition and reg['charters'][petition['charter']]
                if not charter or charter['status'] not in ('active','pending') or s not in _party(charter):
                    fail(s,'This authority no longer participates in the recorded charter.');continue
            requests.setdefault((target,order),[]).append(s)
    for k,p in sorted(reg['charters'].items()):
        def takers(op):return requests.get((k,op),[])
        old=w['federation']['charters'].get(k)
        if p['status']=='pending':
            if takers('refuse_federation'):
                p.update(status='refused',closed=now)
                for s in takers('refuse_federation'):
                    emit('federation_refused',s,'Declined the joint obligations without spending.',p,deltas={})
                continue
            for s in takers('ratify_federation'):
                p['ratified']=sorted(set(p['ratified'])|{s})
                emit('federation_ratified',s,'Recorded independent consent.',p,deltas={})
            if p['ratified']==p['members']:
                p.update(status='active',opened_charter=now,next_due=now+1)
                if finite:p['term_ends']=now+federation_terms.DURATION
                for x in p['membership'].values():x['status']='standing'
                emit('federation_started',p['members'][0],'All invited parties ratified; the first dues are dated.',
                     p,next_due=p['next_due'],deltas={})
            elif now>=p['expires']:
                p.update(status='expired',closed=now)
                emit('federation_expired',p['ratified'][0],'An incomplete invitation expired.',p,deltas={})
            continue
        if p['status']!='active':continue
        for s in takers('leave_federation'):
            p['membership'][s].update(status='left',left=now)
            emit('federation_departed',s,'Withdrew under the published rules. The institution retained paid food.',p,deltas={})
        if len(_party(p))<RULES['minimum_standing']:
            if finite:
                federation_terms.closed(out,p,now,'membership_closed',ev)
                continue
            p.update(status='wound_down',closed=now)
            # Transfer unallocated held food to the one remaining eligible founding ledger, if available.
            people=_party(p);quantity=p['pool']
            if quantity and people:
                out['seats'][people[0]]['food']+=quantity;p['pool']=0
                emit('federation_closed',people[0],'Closed the too-small institution and returned the remaining pool.',
                     p,deltas={'food':quantity,'federation_pool':-quantity})
            elif quantity:
                # All parties left together. Divide the residual with bounded arithmetic;
                # rounding tokens stay in a recorded closed civic reserve, never disappear.
                share=quantity//len(p['members'])
                for s in p['members']:
                    out['seats'][s]['food']+=share;p['pool']-=share
                p['closed_reserve']=p['pool']
                emit('federation_closed',p['members'][0],'Closed by simultaneous departures; the return and residual were recorded.',
                     p,distribution={s:share for s in p['members']},closed_reserve=p['closed_reserve'],
                     deltas={'federation_pool':-share*len(p['members'])})
            else:emit('federation_closed',p['members'][0],'The institution lacks the minimum participating members.',
                      p,deltas={})
            continue
        if old and old['next_due']==now:
            for s in _standing(p):
                g=p['membership'][s];stock=out['seats'][s]
                if s in takers('pay_federation') and stock['food']>=p['dues']:
                    stock['food']-=p['dues'];p['pool']+=p['dues'];g['paid']+=p['dues']
                    g['incidents'].append({'turn':now,'status':'paid','food':p['dues']})
                    emit('federation_dues_paid',s,'Booked the required installment once.',
                         p,deltas={'food':-p['dues'],'federation_pool':p['dues']})
                else:
                    g.update(status='suspended',arrears=p['dues'])
                    g['incidents'].append({'turn':now,'status':'breached','food':0})
                    emit('federation_dues_breached',s,'A missed or unaffordable installment suspended relief eligibility.',p,deltas={})
            p['next_due']=now+RULES['interval']
            if finite and p['next_due']>p['term_ends']:p['next_due']=None
        for s in takers('settle_federation'):
            g=p['membership'][s];qty=g['arrears'];stock=out['seats'][s]
            if g['status']!='suspended' or not qty or stock['food']<qty:
                fail(s,'The historical arrears cannot be settled from available food.');continue
            stock['food']-=qty;p['pool']+=qty;g.update(status='standing',arrears=0,paid=g['paid']+qty)
            g['incidents'].append({'turn':now,'status':'restored','food':qty})
            emit('federation_standing_restored',s,'Arrears were paid; member access resumes next turn.',
                 p,deltas={'food':-qty,'federation_pool':qty})
        for s in takers('petition_federation'):
            if s not in _standing(p) or len(_standing(p))<2:
                fail(s,'Standing or an independent reviewer is no longer available.');continue
            key=f'fed-aid-{now:03d}-{s}'
            deadline=now+RULES['relief_window']
            if finite:deadline=min(deadline,p['term_ends'])
            reg['petitions'][key]={'id':key,'requester':s,'charter':k,'until':deadline,
                                   'approval_goal':min(2,len(_standing(p))-1),'status':'pending','approvals':[]}
            emit('federation_relief_requested',s,'Requested a private vote over pooled relief.',p,petition=key,deltas={})
    grants={}
    for k,q in sorted(reg['petitions'].items()):
        if q['status']!='pending' or k not in w['federation']['petitions']:continue
        p=reg['charters'][q['charter']];s=q['requester']
        if p['status']!='active' or s not in _standing(p):
            q.update(status='dismissed',closed=now)
            emit('federation_relief_ineligible',s,'The request no longer has an eligible member claimant.',p,petition=k,deltas={});continue
        for v in requests.get((k,'approve_federation'),[]):
            if v==s or v not in _standing(p):
                fail(v,'Only independent members with current standing may approve.');continue
            q['approvals']=sorted(set(q['approvals'])|{v})
            emit('federation_relief_approved',v,'Registered an independent member approval.',p,petition=k,deltas={})
        q['approvals']=[v for v in q['approvals'] if v in _standing(p)]
        if len(q['approvals'])>=q['approval_goal']:grants.setdefault(q['charter'],[]).append(k)
        elif now>=q['until']:
            q.update(status='expired',closed=now)
            emit('federation_relief_expired',s,'The consent window closed before threshold approval.',p,petition=k,deltas={})
    for k,ids in sorted(grants.items()):
        p=reg['charters'][k];qty=RULES['relief_food']
        ready=[]
        for pid in ids:
            q=reg['petitions'][pid];s=q['requester']
            if finite and federation_terms.room(out,s)<qty:
                q.update(status='reserve_full',closed=now)
                emit('federation_relief_reserve_full',s,'Recipient public reserve could not accept the grant.',
                     p,petition=pid,deltas={})
            else:ready.append(pid)
        accepted=p['pool']>=qty*len(ready)
        for pid in ready:
            q=reg['petitions'][pid];s=q['requester']
            if accepted:
                delta=federation_terms.grant(out,s,qty) if finite else {'food':qty,'federation_pool':-qty}
                if not finite:out['seats'][s]['food']+=qty
                p['pool']-=qty;q.update(status='granted',closed=now)
                emit('federation_relief_paid',s,'The funded and approved relief transferred once.',
                    p,petition=pid,deltas=delta)
            else:
                q.update(status='unfunded',closed=now)
                emit('federation_relief_unfunded',s,'The combined approved requests exceeded committed funds; none were paid.',
                    p,petition=pid,deltas={})
