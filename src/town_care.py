"""Fictional town-local food-access service; no real health model."""
from copy import deepcopy
import politics
import settlement
import town_pantry

ORDERS=('open_town_care','pause_town_care')
COSTS={'open_town_care':(1,1),'pause_town_care':(0,0)}
RULES={'portions_per_round':2}
PROMPT=("With a paid pantry at an inhabited town, you may activate local care for one effort and one timber. "
        "It becomes usable next round. Each round at most two actual pantry meals supplement only the "
        "unmet locally apportioned meals of the town's own hosted cohort. No spending without local "
        "need or stock. A local meal counts once in the household's normal meals and strain. "
        "Pause at no cost; local care does not take home or another town's food.")


def initialize(w):
    w['town_care']={'services':{},'meal_windows':{}}


def observation(w,s,o):
    sites=town_pantry._towns(w,s) if politics.is_active(w,s) else {}
    entries={k:deepcopy(q) for k,q in sorted(w['town_care']['services'].items()) if k in sites}
    last=w['town_care']['meal_windows'].get(s,{})
    visible={k:deepcopy(v) for k,v in last.get('sites',{}).items() if k in sites or k==f'home-{s}'}
    o['town_care']={'services':entries,'last_local_meals':{'turn':last.get('turn'),'sites':visible},
                    'rules':deepcopy(RULES)}
    o['targets'].update(open_town_care=[k for k in sorted(sites)
        if k in w['town_pantry']['pantries'] and not entries.get(k,{}).get('enabled')],
        pause_town_care=[k for k,p in entries.items() if p['enabled']])
    return o


def advance(w,out,active,obs,i,ev):
    now=i+1;service=out['town_care']['services']
    for s,a in sorted(active.items()):
        order,key=a['order'],a['target']
        if order not in ORDERS:continue
        t=town_pantry._towns(out,s).get(key);p=out['town_pantry']['pantries'].get(key)
        work,wood=COSTS[order];stock=out['seats'][s]
        if (key not in obs[s]['targets'].get(order,[]) or not t or not p or p['seat']!=s
                or not politics.is_active(out,s) or a['effort']<work or stock['timber']<wood):
            ev('town_care_deferred',s,'This site cannot fund or authorize that service.',private_to=[s],deltas={})
            continue
        stock['timber']-=wood
        row=service.setdefault(key,{'seat':s,'served':0})
        if row['seat']!=s:raise ValueError('Town care authority cannot transfer across seats')
        row.update(enabled=order=='open_town_care',changed=now)
        ev('town_care_policy',s,'Changed scope-limited pantry meal service for this town.',
           settlement=key,enabled=row['enabled'],private_to=[s],deltas={'timber':-wood} if wood else {})


def allocate(out,s,turn,private,public,ev):
    """Add only unserved town meals; preserve the already apportioned ordinary meal ledger."""
    state=out['town_care']; services=state['services']; prior=state['meal_windows'].get(s,{})
    if prior.get('turn',0)>=turn:raise ValueError('Town care already apportioned during this round')
    local=out['society'][s]['cohorts']; towns=town_pantry._towns(out,s)
    ledger={};totals={key:0 for key in local}
    for key,g in sorted(local.items()):
        # Existing population allocation stays authoritative even if a governed
        # settlement became ineligible for private service during this turn.
        places={k:q['population'] for k,q in sorted(out['settlement_development']['colonies'].items())
                if q['seat']==s and q['cohort']==key}
        short=max(0,sum(places.values())-g['population'])
        # Like settlement.after_feed, allocate a pre-existing contraction
        # against the last colony first, without editing any population here.
        for code in reversed(sorted(places)):
            if not short:break
            n=min(short,places[code]);places[code]-=n;short-=n
        places[f'home-{s}']=g['population']-sum(places.values())
        base=settlement._share(private[key]+public[key],places,turn)
        public_by_site=settlement._share(public[key],base,turn)
        for k,population in places.items():
            row={'cohort':key,'population_at_meals':population,'ordinary':base[k], 'public':public_by_site[k],
                 'care_portions':0,'missing':population-base[k]}
            # Key by cohort because the founding settlement contains multiple cohorts.
            ledger.setdefault(k,{})[key]=row
            p=out['town_pantry']['pantries'].get(k); q=services.get(k)
            if not (q and p and k in towns and q['seat']==s==p['seat'] and q['enabled']
                    and q['changed']<turn and politics.is_active(out,s)):
                continue
            n=min(row['missing'],p['stock'],RULES['portions_per_round'])
            if not n:continue
            p['stock']-=n;p['care_consumed']=p.get('care_consumed',0)+n
            if p['received']-p['dispatched']-p['care_consumed']!=p['stock']:
                raise ValueError('Pantry intake and local care debits differ')
            totals[key]+=n;q['served']+=n;row['care_portions']=n;row['missing']-=n
            ev('town_care_portions',s,'Fed locally unmet places with actual stock from the named pantry.',
               settlement=k,cohort=key,served=n,locally_unmet=row['missing'],private_to=[s],
               deltas={'pantry_food':-n,'local_meals':n})
    state['meal_windows'][s]={'turn':turn,'sites':ledger}
    return totals
