"""Visible enumerated barter counteroffers, with exact goods on the accepted contract."""
from copy import deepcopy

DEFAULT_TERMS=((2,1),(4,2),(6,3),(8,4))


def prepare(raw):
    if type(raw) is not list or not raw or len(raw)>12:raise ValueError('contract_terms needs 1–12 goods pairs')
    pairs=[]
    for v in raw:
        if type(v) is not dict or set(v)!={'food','timber'} or any(type(v[k]) is not int or not 1<=v[k]<=40 for k in v):
            raise ValueError('Each known contract term needs integer food and timber in 1–40')
        pairs.append((v['food'],v['timber']))
    if len(set(pairs))!=len(pairs):raise ValueError('Duplicate contract terms')
    return [dict(food=f,timber=t) for f,t in sorted(pairs)]


def code(peer,term):
    return f"{peer}@{term['food']}:{term['timber']}"


def observe(c,obs):
    terms=c['contract_terms']
    for kind in ('offer_food','offer_timber'):
        active={(o['to'],o['terms']['food'],o['terms']['timber']) for o in obs['offers']
                if o['from']==obs['seat'] and o['kind']==kind}
        obs['targets'][kind]=[code(peer,t) for peer in sorted(obs['contacts']) for t in terms
                              if (peer,t['food'],t['timber']) not in active]
    obs['contract_terms']=deepcopy(terms)


def decode(a,obs):
    kind=a['order']; raw=a['target']
    if raw not in obs['targets'][kind]:return None,None
    peer,_=raw.split('@',1)
    selected=next(v for v in obs['contract_terms'] if code(peer,v)==raw)
    return peer,deepcopy(selected)


def values(r,offer):
    t=offer.get('terms')
    return (t['food'],t['timber']) if t else (r['barter_food'],r['barter_timber'])
