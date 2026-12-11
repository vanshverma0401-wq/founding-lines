"""Opt-in seller collateral for bilateral barter; reserve one exact promised good."""
from copy import deepcopy

import contracts

POST={'pledge_food':'offer_food','pledge_timber':'offer_timber'}
ORDERS=(*POST,'withdraw_pledge')
PROMPT=(
    "Optional funded barter: pledge_food or pledge_timber uses the same listed terms as an ordinary offer "
    "and locks the exact promised sender good at posting. The recipient still chooses accept, decline, "
    "or wait; routes and the recipient's contribution must still clear. The sender may withdraw a listed "
    "pledge; a successful acceptance already in the same round takes precedence. Decline, withdrawal, "
    "or expiry returns the unused reserve once. Ordinary unpledged offers remain available."
)


def prepare(raw):
    if type(raw) is not int or raw!=1:
        raise ValueError('Use barter_collateral version 1')
    return raw


def audience(offer):
    return sorted((offer['from'],offer['to']))


def observation(obs):
    now=obs['turn'];s=obs['seat'];menu=obs['targets'];book={}
    for o in obs['offers']:
        locked=o.get('collateral')
        if not locked or o['expires']<now:continue
        book[o['id']]={'posted_by':o['from'],'recipient':o['to'],'reserved':deepcopy(locked),
                       'expires_round_inclusive':o['expires']}
        card=obs.get('affordances',{}).get('barter_offers',{}).get(o['id'])
        if card is not None:
            card['sender_contribution_status']='reserved_at_posting'
            card['reserved_contribution']=deepcopy(locked)
    obs['barter_collateral']={'version':1,'open_reserves':book}
    if not obs.get('governor_inactive'):
        for order,ordinary in POST.items():menu[order]=list(menu.get(ordinary,[]))
        menu['withdraw_pledge']=sorted(k for k,o in book.items() if o['posted_by']==s)
    return obs


def lock(r,world,offer):
    """Move exact inventory into the pending offer record; nobody receives it yet."""
    food,timber=contracts.values(r,offer)
    good,amount=('food',food) if offer['kind']=='offer_food' else ('timber',timber)
    stock=world['seats'][offer['from']]
    if stock[good]<amount:return None
    stock[good]-=amount
    hold={'good':good,'amount':amount}
    offer['collateral']=hold
    return deepcopy(hold)


def debits(r,offer):
    """Only unreserved goods debit working stocks at successful acceptance."""
    f,t=contracts.values(r,offer)
    pl=offer.get('collateral')
    if pl is None:return f,t
    expected={'good':'food','amount':f} if offer['kind']=='offer_food' else {'good':'timber','amount':t}
    if pl!=expected:raise ValueError('Offer collateral must equal its promised sender good')
    return (0,t) if pl['good']=='food' else (f,0)


def release(world,offer,reason,ev):
    pl=offer.get('collateral')
    if pl is None:return
    s=offer['from']; g=pl['good']; amount=pl['amount']
    world['seats'][s][g]+=amount
    ev('barter_collateral_released',s,'Returned unused barter collateral to the original contributor.',
       peer=offer['to'],offer=offer['id'],private_to=audience(offer),reason=reason,
       good=g,units=amount,deltas={g:amount})
