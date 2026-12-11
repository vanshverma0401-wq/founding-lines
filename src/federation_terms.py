"""Finite, opt-in fictional federation custody and protected meal assistance."""
import civic

DURATION=6
PROMPT=("Finite federation charters end six rounds after ratification. Independently approved food relief "
        "funds a member’s public meal reserve, never unrestricted stock. It still needs their local reserve meal policy "
        "to feed households. Full reserves or an unfunded batch cannot receive a grant. On expiry or too few remaining "
        "members, pay back only the unspent pool in proportion to actual recorded paid dues, including eligible contributors "
        "who already left. Arrears end at closure without collecting or creating food.")


def closed(out,p,now,status,ev):
    pool=p['pool']
    by=snapshot_paid(p)
    base=sum(by.values())
    if pool and not base:raise ValueError('Finite federation pool requires actual contributions')
    returned={s:pool*n//base for s,n in by.items()} if base else {}
    remainder=pool-sum(returned.values())
    order=sorted(by,key=lambda s:(-(pool*by[s]%base),s)) if base else []
    for s in order[:remainder]:returned[s]+=1
    for s,n in returned.items():out['seats'][s]['food']+=n
    due={}
    for s,g in p['membership'].items():
        if g['arrears']:
            due[s]=g['arrears'];g['arrears']=0
            g['incidents'].append({'turn':now,'status':'term_ended_arrears_closed','food':0})
    p.update(status=status,closed=now,pool=0,next_due=None,final_refunds=returned,closed_arrears=due)
    audience=sorted(s for s,g in p['membership'].items() if g['status'] not in ('left','authority_retired'))
    if audience:
        ev('federation_term_closed',audience[0],'Returned only held food by actual contribution shares.',
           federation=p['id'],closure=status,private_to=audience,distribution=returned,
           closed_arrears=due,deltas={'federation_pool':-pool,'private_food':pool})
    for s in p['members']:
        ev('federation_term_account_closed',s,'This addressed notice records only your closed share.',
           federation=p['id'],closure=status,private_to=[s],returned=returned.get(s,0),
           closed_arrears=due.get(s,0),deltas={} if audience else
                 {'federation_pool':-returned.get(s,0),'private_food':returned.get(s,0)})


def snapshot_paid(p):
    return {s:g['paid'] for s,g in sorted(p['membership'].items()) if g['paid']>0}


def room(out,s):
    return civic.RULES['reserve_capacity']-out['civic']['reserves'][s]['food']


def grant(out,s,qty):
    if qty<1 or room(out,s)<qty:raise ValueError('The recipient reserve cannot hold this payment')
    out['civic']['reserves'][s]['food']+=qty
    return {'public_food':qty,'federation_pool':-qty}
