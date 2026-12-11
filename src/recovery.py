"""Fictional civilian service continuity after abstract ownership changes."""
from copy import deepcopy
ORDERS=('assign_delegation','fund_recovery','confirm_recovery_pact')
RULES={'delegates':2,'assign_effort':1,'recovery_food':3,'recovery_timber':2,'recovery_effort':2,
       'restoration_turns':2}
PROMPT=("Record an existing civilian delegation at a listed owned outpost. This does not create people. "
        "In the game, if ownership of a delegated outpost changes, the former delegation moves to its home, "
        "legal ownership and local civic administration are tracked separately, and public services pause. "
        "Fund recovery with two effort, three food and two timber; after two seasons local services reopen. "
        "Both parties must independently confirm a named recovery pact, which bars future abstract claims.")


def initialize(w):
    w['recovery']={'sites':{},'pacts':{}}


def observation(w,s,o,i):
    reg=w['recovery'];tiles=o['tiles'];keymap={k for k,v in tiles.items() if v['status']=='known'}
    relevant={k:deepcopy(v) for k,v in reg['sites'].items() if s in (v['owner'],v['previous'],v['delegates_seat']) or k in keymap}
    for k,v in relevant.items():
        if s not in (v['owner'],v['previous'],v['delegates_seat']):
            v.pop('delegation_home',None)
    pacts={k:deepcopy(v) for k,v in reg['pacts'].items() if s in v['parties']}
    o['recovery']={'sites':relevant,'pacts':pacts,'rules':deepcopy(RULES)}
    o['targets'].update(
        assign_delegation=[k for k in o['own_tiles'] if k!=o['home'] and k not in relevant and k in keymap and
                            (tiles[k].get('settlement') or {}).get('development')!='inhabited'
                            and not any(v['delegates_seat']==s and v['status']=='served' for v in relevant.values())],
        fund_recovery=sorted(k for k,v in relevant.items() if v['owner']==s and v['status']=='suspended'),
        confirm_recovery_pact=sorted({p for v in relevant.values() if v['previous'] and s in (v['owner'],v['previous'])
                        for p in (v['owner'] if s==v['previous'] else v['previous'],) if
                        s not in pacts.get('pact-'+''.join(sorted((s,p))),{}).get('confirmed',[])}))
    return o


def on_transfer(out,tile,new_owner,ev,now):
    z=out['recovery']['sites'].get(tile)
    if z is None:return
    previous=z['owner']
    if previous==new_owner:return
    was=z['status']
    z.update(owner=new_owner,previous=previous,status='suspended',administration=None,
             since=now,completion=None)
    ev('civic_administration_suspended',new_owner,'Abstract ownership changed, but local civic administration did not transfer automatically.',
       where=tile,peer=previous,former_status=was,deltas={})
    if z['delegates_location']==tile:
        z['delegates_location']=z['delegation_home']
        ev('civilian_delegation_relocated',z['delegates_seat'],'The existing civilian delegation returned to its original home.',
           where=tile,target_tile=z['delegation_home'],people=z['delegates'],location_reason='abstract transfer',deltas={})


def advance(w,out,actions,obs,now,ev,fail):
    reg=out['recovery']
    for tile,old in sorted(w['recovery']['sites'].items()):
        z=reg['sites'][tile]
        if z['status']=='restoring' and z['completion']<=now:
            z.update(status='reopened',administration=z['owner'])
            ev('civic_services_reopened',z['owner'],'Funded civilian services reopened after the recovery work period.',
               where=tile,deltas={})
    pres={}
    for s,a in sorted(actions.items()):
        order,target=a['order'],a['target']
        if order not in ORDERS:continue
        if target not in obs[s]['targets'][order]:
            fail(s,'target is not recorded for this recovery order');continue
        seat=out['seats'][s]
        if order=='assign_delegation':
            if a['effort']<RULES['assign_effort'] or out['ownership'].get(target)!=s or target in reg['sites']:
                fail(s,'delegation needs available effort on an owned outpost');continue
            count=RULES['delegates']
            reg['sites'][target]={'tile':target,'owner':s,'previous':None,'administration':s,
                                  'status':'served','since':now,'completion':None,
                                  'delegates_seat':s,'delegates':count,
                                  'delegates_location':target,'delegation_home':obs[s]['home']}
            ev('civilian_delegation_assigned',s,'Assigned a local civilian delegation from the existing people account.',
               where=obs[s]['home'],target_tile=target,people=count,deltas={})
        elif order=='fund_recovery':
            z=reg['sites'].get(target)
            f,t,e=RULES['recovery_food'],RULES['recovery_timber'],RULES['recovery_effort']
            if (z is None or z['owner']!=s or z['status']!='suspended' or
                a['effort']<e or seat['food']<f or seat['timber']<t):
                fail(s,'recovery requires two effort and the listed civic supplies');continue
            seat['food']-=f;seat['timber']-=t
            z.update(status='restoring',completion=now+RULES['restoration_turns'])
            ev('civic_recovery_funded',s,'Committed civic supplies once and began restoration.',
               where=target,completion=z['completion'],deltas={'food':-f,'timber':-t})
        else:
            party=tuple(sorted((s,target)))
            pres.setdefault(party,[]).append(s)
    for pair,yes in sorted(pres.items()):
        pid='pact-'+''.join(pair)
        p=reg['pacts'].setdefault(pid,{'id':pid,'parties':list(pair),'confirmed':[],'created_turn':now})
        p['confirmed']=sorted(set(p['confirmed'])|set(yes))
        for s in yes:
            ev('recovery_pact_confirmed',s,'Recorded an independent civic peace confirmation.',
               peer=next(x for x in pair if x!=s),pact=pid,deltas={})
        if len(p['confirmed'])==2 and 'ratified_turn' not in p:
            p['ratified_turn']=now
            if not any(x['parties']==list(pair) for x in out['treaties']):
                out['treaties'].append({'id':pid,'parties':list(pair),'start_turn':now})
            ev('recovery_pact_ratified',pair[0],'Both parties committed; subsequent claims between them are prohibited.',
               peer=pair[1],pact=pid,deltas={})
