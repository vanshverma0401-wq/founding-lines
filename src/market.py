"""Optional game-only workshop goods and a local, one-lot escrow exchange."""
from __future__ import annotations

from copy import deepcopy

ORDERS = ('make_fuel', 'make_tools', 'market_bid', 'market_ask', 'market_cancel')
GOODS = ('fuel', 'tools')
PRICE_TICKS = tuple(range(1, 9))
RULES = {
    'starting_tokens': 12,
    'lot_size': 1,
    'price_ticks': list(PRICE_TICKS),
    'book_lifetime': 3,
    'max_orders_per_seat': 4,
    'recipes': {
        'make_fuel': {'effort': 2, 'input': {'timber': 2}, 'output': {'fuel': 2}},
        'make_tools': {'effort': 3, 'input': {'timber': 1, 'fuel': 1}, 'output': {'tools': 1}},
    },
    'settlement': 'Older order sets trade price; simultaneous orders use the integer midpoint.',
    'fee': 'Seller pays one public token per four payment tokens, up to two.',
    'timing': 'Private stock is deducted into escrow when posted. Cancel or expiry returns escrow once.',
    'visibility': 'Order book, last clearing price, and exchange treasury are public; other inventories are not.',
    'transport': 'Local stock exchange only. Inter-settlement cargo remains a separate mechanic.',
}


def initialize(w):
    if 'market' in w:
        raise ValueError('Market already initialized')
    w['market'] = {'workshops': {s: {'tokens': RULES['starting_tokens'], 'fuel': 0, 'tools': 0}
                                  for s in sorted(w['seats'])},
                   'public_levy': 0, 'book': {}, 'last_prices': {}, 'fills': []}
    return w


def listing(good, price):
    return f'{good}@{price}'


def observation(w, s, ob, price_floor=None):
    """Use only owned balances and a public exchange book."""
    m = w['market']
    stocks = m['workshops'][s]
    turn=ob.get('turn',1)
    own_orders = [x for x in m['book'].values() if x['seat'] == s and x['expires'] >= turn]
    occupied={(x['side'],x['good'],x['price']) for x in own_orders}
    targets = {
        name: [ob['home']] if all((w['seats'][s]['timber']+stocks.get('yard_timber',0) if g == 'timber' else stocks[g]) >= qty
                                 for g, qty in x['input'].items()) else []
        for name, x in RULES['recipes'].items()
    }
    limit = len(own_orders) < RULES['max_orders_per_seat']
    targets['market_cancel'] = sorted(x['id'] for x in own_orders)
    targets['market_bid'] = [listing(g, p) for g in GOODS for p in PRICE_TICKS
                             if limit and stocks['tokens'] >= p >= (price_floor or 1) and ('bid',g,p) not in occupied]
    targets['market_ask'] = [listing(g, p) for g in GOODS for p in PRICE_TICKS
                             if limit and p >= (price_floor or 1) and stocks[g] >= RULES['lot_size'] and ('ask',g,p) not in occupied]
    book = [{k: x[k] for k in ('id','seat','side','good','price','placed','expires')}
            for _, x in sorted(m['book'].items())]
    v={'own':deepcopy(stocks), 'book':book, 'public_levy':m['public_levy'],
       'last_prices':deepcopy(m['last_prices']), 'rules':deepcopy(RULES)}
    if price_floor is not None:
        v['minimum_nominal_price']=price_floor
        v['maximum_affordable_minimum_lots']=stocks['tokens']//price_floor
        v['rules']['shock']='Nominal bids and asks below this price pause, retaining escrow; existing promises are never rewritten.'
    return v,targets


def _refund(m, oid):
    x = m['book'].pop(oid)
    assets = m['workshops'][x['seat']]
    assets['tokens'] += x['escrow_tokens']
    assets[x['good']] += x['escrow_goods']
    return x


def _match(m, turn, seats, ev, price_floor=1):
    rank = {s: (j-turn+1)%len(seats) for j,s in enumerate(seats)}
    for good in GOODS:
        while True:
            orders = [x for x in m['book'].values() if x['good'] == good and x['price']>=price_floor]
            bid = sorted((x for x in orders if x['side']=='bid'),
                         key=lambda x:(-x['price'],x['placed'],rank[x['seat']],x['id']))
            ask = sorted((x for x in orders if x['side']=='ask'),
                         key=lambda x:(x['price'],x['placed'],rank[x['seat']],x['id']))
            pair = next(((b,a) for b in bid for a in ask if b['seat']!=a['seat'] and b['price']>=a['price']),None)
            if pair is None:break
            b,a=pair
            price = (b['price']+a['price'])//2 if b['placed']==a['placed'] else (
                b['price'] if b['placed']<a['placed'] else a['price'])
            levy=min(2,price//4)
            buyer,seller=b['seat'],a['seat']
            del m['book'][b['id']]
            del m['book'][a['id']]
            m['workshops'][buyer]['tokens'] += b['escrow_tokens']-price
            m['workshops'][buyer][good] += a['escrow_goods']
            m['workshops'][seller]['tokens'] += price-levy
            m['public_levy'] += levy
            m['last_prices'][good] = {'turn':turn,'price':price}
            fill = {'id':f"fill-{turn:03d}-{len(m['fills'])+1:04d}",'good':good,
                    'bid':b['id'],'ask':a['id'],'buyer':buyer,'seller':seller,'turn':turn,
                    'lot':a['escrow_goods'],'price':price,'levy':levy}
            m['fills'].append(fill)
            ev('market_filled',seller,f"Local {good} sold at {price} tokens; public levy {levy}.",
               peer=buyer,transaction=deepcopy(fill))


def advance(w, out, active, observations, i, ev, fail, price_floor=None, toolworks=None):
    """Resolve workshops and public exchange after production, before consumption."""
    turn=i+1
    m=out['market']
    for oid,x in sorted(list(m['book'].items())):
        if x['expires'] < turn:
            x=_refund(m,oid)
            ev('market_expired',x['seat'],'Local order expired and unused escrow was returned.',
               market_order=oid,tokens_returned=x['escrow_tokens'],goods_returned=x['escrow_goods'],good=x['good'])
    for s,a in sorted(active.items()):
        kind,target=a['order'],a['target']
        if kind not in ORDERS:continue
        if target not in observations[s]['targets'].get(kind,[]):
            fail(s,'target unavailable at decision time')
            continue
        assets=m['workshops'][s]
        if kind in RULES['recipes']:
            recipe=RULES['recipes'][kind]
            station=(toolworks or {}).get(s) if kind=='make_tools' and assets['fuel']>=2 else None
            if station:
                recipe={**recipe,'input':{'timber':1,'fuel':2},'output':{'tools':2}}
            wood=out['seats'][s]
            ledgers={'timber':wood,'fuel':assets,'tools':assets}
            if a['effort']<recipe['effort'] or any(
                ledgers[g][g]+(assets.get('yard_timber',0) if g=='timber' else 0)<qty
                for g,qty in recipe['input'].items()):
                fail(s,'workshop lacks assigned labor or private ingredients')
                continue
            yard=min(assets.get('yard_timber',0),recipe['input'].get('timber',0))
            if yard:
                assets['yard_timber']-=yard
                ev('workshop_yard_consumed',s,'The selected recipe used delivered workshop-yard timber.',
                   where=target,recipe=kind,qty=yard,private_to=[s],deltas={'yard_timber':-yard})
            for g,qty in recipe['input'].items():ledgers[g][g]-=qty-(yard if g=='timber' else 0)
            for g,qty in recipe['output'].items():assets[g]+=qty
            ev('goods_crafted',s,'Workshop turned accounted inputs into physical game goods.',
               inputs=deepcopy(recipe['input']),outputs=deepcopy(recipe['output']),effort=a['effort'],
               **({'specialized_at':station} if station else {}))
            continue
        if kind=='market_cancel':
            x=m['book'].get(target)
            if x is None or x['seat']!=s:
                fail(s,'order no longer available to cancel')
                continue
            x=_refund(m,target)
            ev('market_canceled',s,'Canceled local order; unused escrow returned.',
               market_order=target,tokens_returned=x['escrow_tokens'],goods_returned=x['escrow_goods'],good=x['good'])
            continue
        good,price=target.split('@')
        price=int(price)
        side=kind.removeprefix('market_')
        escrow_tokens=price if side=='bid' else 0
        escrow_goods=RULES['lot_size'] if side=='ask' else 0
        own=[x for x in m['book'].values() if x['seat']==s]
        if (len(own)>=RULES['max_orders_per_seat'] or assets['tokens']<escrow_tokens 
            or assets[good]<escrow_goods or any(x['side']==side and x['good']==good and x['price']==price for x in own)):
            fail(s,'local order duplicated, exceeds book limit, or lacks unused escrow')
            continue
        oid=f'mkt-{turn:03d}-{s}'
        assets['tokens']-=escrow_tokens
        assets[good]-=escrow_goods
        m['book'][oid]={'id':oid,'seat':s,'good':good,'price':price,'placed':turn,
                        'expires':turn+RULES['book_lifetime'],'side':side,
                        'escrow_tokens':escrow_tokens,'escrow_goods':escrow_goods}
        ev('market_posted',s,'Posted a one-lot order backed by private escrow.',
           market_order=oid,side=side,good=good,price=price,tokens_reserved=escrow_tokens,
           goods_reserved=escrow_goods,expires=turn+RULES['book_lifetime'])
    _match(m,turn,sorted(out['seats']),ev,price_floor or 1)
