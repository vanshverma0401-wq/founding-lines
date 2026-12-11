"""Optional escrow that sustains actual Networked reading rooms."""
from copy import deepcopy
import civic_network
from town_pantry import _path

ORDERS=('endow_reading_room',)
COSTS={'endow_reading_room':(1,3)}
RULES={'deposit':3,'cap':6,'renewal':1,'added_turns':3}
PROMPT=("After a Networked town has actually taught a local archive, you can fund its Reading Room "
        "with 3 private timber and 1 effort. Future terms can use one escrow timber through an open "
        "owned civic road, adding three turns. A closed road leaves escrow untouched. If the room "
        "lapses, use ordinary paid reactivation; escrow does not revive a closed room on its own.")


def initialize(w):
    w['network_endowment']={}


def _targets(w,s,now):
    active=civic_network.sites(w,s); lessons=w['civic_network']['lessons']
    taught={q['site'] for q in lessons.values() if q['seat']==s}
    return sorted(k for k,q in w['civic_network']['charters'].items()
                  if k in active and k in taught and q['seat']==s and q['kind']=='reading_room'
                  and civic_network.operational(q,now)
                  and w['network_endowment'].get(k,{}).get('escrow',0)+RULES['deposit']<=RULES['cap'])


def observation(w,s,o):
    o['targets']['endow_reading_room']=_targets(w,s,o['turn'])
    o['network_endowment']={'books':{k:deepcopy(q) for k,q in sorted(w['network_endowment'].items()) if q['seat']==s},
                             'rules':deepcopy(RULES)}
    return o


def advance(c,w,out,active,obs,i,ev):
    now=i+1;books=out['network_endowment'];charters=out['civic_network']['charters']
    disrupted={q['edge'] for q in c['route_disruptions'] if q['turn']==now}
    for site,book in sorted(books.items()):
        s=book['seat'];p=charters[site]
        if (not p['active'] or p['until']>=now or not book['escrow'] or
            site not in civic_network.sites(out,s) or active[s]['order']=='maintain_network_site'
            and active[s]['target']==site and active[s]['effort']>=1 and out['seats'][s]['timber']>=1):
            continue
        route=_path(out,p['tile'],obs[s]['home'],s,disrupted)
        if not route:
            ev('network_endowment_paused',s,'The closed civic road left institutional funds in escrow.',
               where=p['tile'],institution=site,reason='no_open_road',private_to=[s],deltas={})
            continue
        qty=RULES['renewal'];book['escrow']-=qty;book['spent']+=qty
        p['until']=now+RULES['added_turns']-1
        ev('network_endowment_renewed',s,'A delivered maintenance credit extended actual local service.',
           where=p['tile'],institution=site,route=route,until=p['until'],private_to=[s],
           deltas={'endowment_timber':-qty,'endowment_spent':qty})
    for s,a in sorted(active.items()):
        if a['order'] not in ORDERS:continue
        site=a['target'];stock=out['seats'][s];price=RULES['deposit']
        if (site not in obs[s]['targets']['endow_reading_room'] or site not in _targets(out,s,now) or
            a['effort']<COSTS['endow_reading_room'][0] or stock['timber']<price):
            ev('network_endowment_deferred',s,'No taught, open Reading Room or no paid allocation.',
               private_to=[s],deltas={});continue
        q=books.setdefault(site,{'seat':s,'escrow':0,'contributed':0,'spent':0})
        stock['timber']-=price;q['escrow']+=price;q['contributed']+=price
        ev('network_endowment_funded',s,'Moved real timber into the local service trust.',
           institution=site,where=charters[site]['tile'],private_to=[s],
           deltas={'timber':-price,'endowment_timber':price})
    assert all(0<=q['escrow']<=RULES['cap'] and q['escrow']+q['spent']==q['contributed'] for q in books.values())
