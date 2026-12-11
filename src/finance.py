"""Optional, fictional credit pool on top of the local exchange's game tokens."""
from __future__ import annotations

from copy import deepcopy

ORDERS = ('credit_fund','credit_borrow','credit_repay')
QUOTES = {'line-4': {'principal':4,'fee':1,'duration':3},
          'line-6': {'principal':6,'fee':2,'duration':4}}
RULES = {
    'contribution':4, 'voluntary_pool_limit':32, 'default_cooldown_turns':3,
    'quotes':QUOTES, 'program':'Voluntary common pool; contributions are nonredeemable.',
    'due':'Full repayment is required through the recorded due turn. No collateral or forced collection.',
    'freeze':'A public credit shock prevents new issue only. Existing contractual amounts and dates do not change.',
}


def initialize(w):
    if 'finance' in w:
        raise ValueError('Credit pool already initialized')
    if 'market' not in w:
        raise ValueError('Credit pool requires the fictional exchange token ledger')
    w['finance']={'pool_tokens':0,'funded_tokens':0,'fees_received':0,
                  'defaulted_principal':0,'loans':{},
                  'cooldown_until':{s:0 for s in sorted(w['seats'])}}
    return w


def _active(finance, s):
    return next((x for x in finance['loans'].values() if x['borrower']==s and x['status']=='active'),None)


def observation(w,s,obs, frozen=False):
    f=w['finance']; t=obs['turn']; tokens=w['market']['workshops'][s]['tokens']
    loan=_active(f,s)
    public={'pool_tokens':f['pool_tokens'], 'funded_tokens':f['funded_tokens'],
            'fees_received':f['fees_received'],'defaulted_principal':f['defaulted_principal'],
            'credit_frozen':bool(frozen)}
    own={k:deepcopy(v) for k,v in f['loans'].items() if v['borrower']==s}
    options={
        'credit_fund':['common-credit-pool'] if tokens>=RULES['contribution']
                      and f['pool_tokens']+RULES['contribution']<=RULES['voluntary_pool_limit'] else [],
        'credit_borrow':[k for k,v in sorted(QUOTES.items()) if f['pool_tokens']>=v['principal']]
                        if not frozen and not loan and t>f['cooldown_until'][s] else [],
        'credit_repay':[loan['id']] if loan and t<=loan['due_turn'] and tokens>=loan['owed'] else [],
    }
    return {**public,'own_loans':own,'cooldown_until':f['cooldown_until'][s], 'rules':deepcopy(RULES)}, options


def advance(w,out,active,obs,i,ev,fail, frozen=False):
    """Process funding, repayments, simultaneous issues, and deadline defaults."""
    turn=i+1
    f=out['finance']; wallets=out['market']['workshops']
    contributions=[]; borrowers=[]
    if frozen:
        ev('credit_freeze',None,'The public pool froze all new credit this turn; active payment terms are unchanged.')
    for s,a in sorted(active.items()):
        order,target=a['order'],a['target']
        if order not in ORDERS:continue
        if target not in obs[s]['targets'].get(order,[]):
            fail(s,'credit target or funds unavailable at decision time')
            continue
        wallet=wallets[s]
        if order=='credit_fund':
            if wallet['tokens']<RULES['contribution']:
                fail(s,'private tokens no longer cover the contribution')
            else:contributions.append(s)
        elif order=='credit_repay':
            x=f['loans'].get(target)
            if not x or x['borrower']!=s or x['status']!='active' or turn>x['due_turn'] or wallet['tokens']<x['owed']:
                fail(s,'debt is closed or full payment is unavailable');continue
            wallet['tokens']-=x['owed']; f['pool_tokens']+=x['owed']; f['fees_received']+=x['fee']
            x.update(status='repaid',closed_turn=turn,paid=x['owed'])
            ev('credit_repaid',s,'Paid principal and quoted fee in full.',
               loan=x['id'],principal=x['principal'],fee=x['fee'],private_to=[s],deltas={'tokens':-x['owed'],'credit_pool':x['owed']})
        else:
            if frozen or _active(f,s) or turn<=f['cooldown_until'][s] or target not in QUOTES:
                fail(s,'credit is frozen or the borrower is ineligible');continue
            borrowers.append((s,target))
    # Return commitments from existing debt before considering voluntary contributions.
    donation=RULES['contribution']
    if contributions and f['pool_tokens']+len(contributions)*donation>RULES['voluntary_pool_limit']:
        for s in contributions:
            fail(s,'simultaneous contributions exceed the voluntary funding limit')
    else:
        for s in contributions:
            wallets[s]['tokens']-=donation
            f['pool_tokens']+=donation;f['funded_tokens']+=donation
            ev('credit_funded',s,'Contributed tokens to the public lending pool.',
               deltas={'tokens':-donation,'credit_pool':donation})
    # All were listed as affordable from the same public snapshot; if their
    # simultaneous requests exceed available backing, privilege no seat.
    if sum(QUOTES[key]['principal'] for _,key in borrowers)> min(f['pool_tokens'],w['finance']['pool_tokens']):
        for s,_ in borrowers:fail(s,'simultaneous applications exceed existing pool backing')
    else:
        for s,key in borrowers:
            x=QUOTES[key]; n=x['principal']; fee=x['fee']; due=turn+x['duration']
            oid=f'loan-{turn:03d}-{s}'
            f['pool_tokens']-=n; wallets[s]['tokens']+=n
            f['loans'][oid]={'id':oid,'borrower':s,'quote':key,'principal':n,
                             'fee':fee,'owed':n+fee,'issued_turn':turn,
                             'due_turn':due,'status':'active','paid':0}
            ev('credit_issued',s,'Borrowed from the pool against a dated game obligation.',
               loan=oid,principal=n,fee=fee,due_turn=due,private_to=[s],deltas={'tokens':n,'credit_pool':-n})
    for oid,x in sorted(f['loans'].items()):
        if x['status']!='active' or turn<x['due_turn']:continue
        s=x['borrower']
        x.update(status='defaulted',closed_turn=turn)
        f['defaulted_principal']+=x['principal']
        f['cooldown_until'][s]=turn+RULES['default_cooldown_turns']
        ev('credit_defaulted',s,'Payment deadline passed. The pool bore the loss without collection.',
           loan=oid,principal_lost=x['principal'],quoted_fee_not_received=x['fee'],
           cooldown_until=f['cooldown_until'][s],private_to=[s],deltas={})
