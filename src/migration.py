"""Dated voluntary inter-polity relocation, not a physical transport simulation."""
from __future__ import annotations

from copy import deepcopy

import generations

ORDERS=('propose_migration','accept_migration','cancel_migration')
RULES={'proposal_effort':1,'escrow_timber':1,'host_food':2,'proposal_lifetime':3,
       'arrival_delay':1,'stable_turns':2,'minimum_civilian_workers':3}
PROMPT=(
    'A stable home adult can request a scheduled relocation to a known peer. The source governor proposes '
    'a recorded resident@peer with one reserved effort and one timber escrow. The host separately accepts '
    'request@host-cohort. After a later turn’s meals, the same resident moves only if still willing and '
    'eligible and the host has real home shelter and two food. Either polity may cancel; noncompletion '
    'returns the origin escrow once. The simulation records a dated relocation, not a mapped journey.'
)


def initialize(w):
    if 'migration' in w:raise ValueError('Migration already initialized')
    if 'generations' not in w:raise ValueError('Migration requires the resident ledger')
    w['migration']={'requests':{},'summaries':{s:{'moved_in':0,'moved_out':0} for s in sorted(w['seats'])}}
    return w


def _regions(w,s):
    return {k:q for k,q in w.get('settlement_development',{}).get('colonies',{}).items() if q['seat']==s}


def _cohorts(w,s):
    return w['society'][s]['cohorts']


def _source_ok(w,s,person,turn):
    if not person or person['place']!=f'home-{s}' or generations.age_group(person,turn)!='adult':return False
    g=_cohorts(w,s)[person['cohort']];st=w['seats'][s]
    school=w['generations'][s]['school']
    labor=sum(q['worker_base'] for q in _cohorts(w,s).values())-st['assigned_groups']
    return (g['population']>2 and g['worker_base']>=2 and labor>RULES['minimum_civilian_workers']
            and g['stability']>=RULES['stable_turns'] and g['missing']==0 and g['strain']==0
            and not (school and school['resident']==person['id']))


def _destination_failures(w,s,cohort):
    st=w['seats'][s];r=_regions(w,s);home=f'home-{s}'
    g=_cohorts(w,s).get(cohort)
    if g is None:return ['cohort_unavailable']
    home_people=[p for p in w['generations'][s]['residents'].values() if p['place']==home]
    home_shelter=st['shelter']-sum(q['shelter'] for q in r.values())
    household_home=g['shelter']-sum(q['shelter'] for q in r.values() if q['cohort']==cohort)
    return [name for name,failed in (
        ('home_shelter_full',len(home_people)+st['lodging_used']>=home_shelter),
        ('cohort_shelter_full',sum(p['cohort']==cohort for p in home_people)>=household_home),
        ('household_meals_unmet',g['missing']>0),('household_strain',g['strain']>1),
    ) if failed]


def _destination_ok(w,s,cohort):
    return not _destination_failures(w,s,cohort)


def observation(w,s,o):
    state=w['migration']; turn=o['turn']
    own={k:deepcopy(v) for k,v in sorted(state['requests'].items()) if s in (v['source'],v['host'])}
    open_status=('proposed','scheduled')
    busy={q['resident'] for q in own.values() if q['source']==s and q['status'] in open_status}
    candidates=[p['id'] for p in sorted(w['generations'][s]['residents'].values(),key=lambda p:p['id'])
                if p['id'] not in busy and _source_ok(w,s,p,w['turn'])]
    host_cohorts=[g for g in sorted(_cohorts(w,s)) if _destination_ok(w,s,g)]
    o['migration']={'requests':own,'summary':deepcopy(state['summaries'][s]),'rules':deepcopy(RULES)}
    o['targets'].update(
        propose_migration=[p+'@'+dest for p in candidates for dest in sorted(o['contacts']) if dest!=s],
        accept_migration=sorted(k+'@'+cohort for k,q in own.items() if q['host']==s and q['status']=='proposed'
                                and q['expires_turn']>=turn for cohort in host_cohorts),
        cancel_migration=sorted(k for k,q in own.items() if q['status'] in open_status),
    )
    return o


def _end(out,q,turn,status,why,ev,failure_codes=()):
    q.update(status=status,finished_turn=turn,reason=why)
    if failure_codes:q['failure_codes']=list(failure_codes)
    refund=q['timber_escrow']
    q['timber_escrow']=0
    out['seats'][q['source']]['timber']+=refund
    ev('migration_'+status,q['source'],why+' Origin escrow was refunded.',
       peer=q['host'],request=q['id'],resident=q['resident'],private_to=sorted((q['source'],q['host'])),
       **({'failure_codes':list(failure_codes)} if failure_codes else {}),
       deltas={'timber':refund})


def advance(w,out,active,obs,i,ev):
    now=i+1; requests=out['migration']['requests']
    for k,q in sorted(requests.items()):
        if q['status']=='proposed' and q['expires_turn']<now:
            _end(out,q,now,'expired','The host did not consent in time.',ev)
    # Explicit cancellation wins against simultaneous consent; neither role can force a move.
    for s,a in sorted(active.items()):
        if a['order']!='cancel_migration':continue
        target=a['target']
        q=requests.get(target)
        if target in obs[s]['targets']['cancel_migration'] and q and q['status'] in ('proposed','scheduled'):
            _end(out,q,now,'cancelled','One governor withdrew consent.',ev)
        else:
            ev('migration_deferred',s,'No cancellable proposal was available.',order='cancel_migration',private_to=[s],deltas={})
    for s,a in sorted(active.items()):
        k,target=a['order'],a['target']
        if k not in ('propose_migration','accept_migration'):continue
        def fail(msg):
            ev('migration_deferred',s,msg,order=k,private_to=[s],deltas={})
        if target not in obs[s]['targets'][k]:
            fail('The requested relocation target was not in this decision observation.');continue
        if k=='propose_migration':
            pid,peer=target.split('@')
            fee=RULES['escrow_timber'];effort=RULES['proposal_effort'];st=out['seats'][s]
            person=out['generations'][s]['residents'].get(pid)
            if not _source_ok(out,s,person,now):
                fail('The resident or household no longer qualifies for a voluntary move.');continue
            if a['effort']<effort or st['timber']<fee:
                fail('Proposal needs one effort and one timber escrow.');continue
            st['timber']-=fee
            key=f'move-{s}-{peer}-{now:03d}'
            requests[key]={'id':key,'source':s,'host':peer,'resident':pid,'source_cohort':person['cohort'],
                           'source_home':person['place'],'status':'proposed','proposed_turn':now,
                           'expires_turn':now+RULES['proposal_lifetime'],'timber_escrow':fee,
                           'consent_basis':'stable household, unassigned civilian capacity and own proposal'}
            ev('migration_proposed',s,'Reserved timber for an explicitly consented civic proposal.',
               peer=peer,resident=pid,request=key,private_to=sorted((s,peer)),deltas={'timber':-fee})
        else:
            key,cohort=target.split('@')
            q=requests.get(key)
            if not q or q['status']!='proposed' or not _destination_ok(out,s,cohort):
                fail('Consent cannot be scheduled because the request changed or a home vacancy disappeared.');continue
            q.update(status='scheduled',host_cohort=cohort,accepted_turn=now,due_turn=now+RULES['arrival_delay'])
            ev('migration_scheduled',s,f"Host consent recorded for Turn {q['due_turn']}; shelter will be rechecked.",
               peer=q['source'],resident=q['resident'],request=key,cohort=cohort,
               private_to=sorted((s,q['source'])),deltas={})


def _book_headcount(out,s,cohort,delta):
    st=out['seats'][s];g=_cohorts(out,s)[cohort]
    before=st['workers']
    g['population']+=delta;g['worker_base']+=delta
    st['population']+=delta
    maxwork=max(0,sum(y['worker_base'] for y in _cohorts(out,s).values())-st['assigned_groups'])
    st['workers']=min(maxwork,max(0,before+delta))
    st['open_lodging']=max(0,st['shelter']-st['population']-st['lodging_used'])
    for t in out.get('settlements',[]):
        if t['id']==f'home-{s}' and 'population' in t:
            t['population']+=delta;break
    if len(out['generations'][s]['residents'])!=st['population']:
        raise ValueError('Relocation disagrees with the canonical resident ledger')
    return st['workers']-before


def resolve(out,turn,ev):
    """Apply scheduled paired relocations after every polity finished local demographics/food."""
    timeline=out['migration']; total_before=sum(q['population'] for q in out['seats'].values())
    eligible=[q for q in timeline['requests'].values() if q['status']=='scheduled' and q['due_turn']<=turn]
    eligible.sort(key=lambda q:(q['due_turn'],q['id']))
    # Exact same-day conflicts rotate a prior fixed seedless tie instead of minting housing.
    if turn%2:
        eligible.sort(key=lambda q:(q['due_turn'],tuple(-ord(x) for x in q['id'])))
    for q in eligible:
        old,new=q['source'],q['host'];source=out['generations'][old]['residents'];host=out['generations'][new]['residents']
        pid=q['resident'];person=source.get(pid);cohort=q['host_cohort'];fee=RULES['host_food']
        if not _source_ok(out,old,person,turn) or person['cohort']!=q['source_cohort']:
            _end(out,q,turn,'failed','The origin resident or consent conditions changed before the move.',ev);continue
        blocked=_destination_failures(out,new,cohort)
        if out['seats'][new]['food']<fee:blocked.append('private_arrival_stock')
        if blocked:
            desc={'cohort_unavailable':'the host cohort is not registered',
                  'home_shelter_full':'home shelter is full',
                  'cohort_shelter_full':'the selected household has no shelter slot',
                  'household_meals_unmet':'the selected household missed meals',
                  'household_strain':'the selected household exceeds its strain limit',
                  'private_arrival_stock':'private food cannot cover the arrival charge'}
            _end(out,q,turn,'failed','Arrival blocked: '+ '; '.join(desc[x] for x in blocked)+'.',
                 ev,failure_codes=blocked);continue
        if pid in host:raise ValueError('Resident identifier already at the destination')
        del source[pid];host[pid]=person
        prior=person['place']
        if out.get('portable_guild_jobs'):
            from guild_placements import close_departure
            close_departure(out,old,prior,pid,turn,ev)
        person.setdefault('origin_cohort',person['cohort']);person.setdefault('origin_site',person['place'])
        person.setdefault('origin_seat',old)
        heritage=out.get('heritage',{}).get(old,{}).get('groups',{}).get(person['cohort'])
        if heritage:
            person.setdefault('origin_heritage',{'identity':heritage['identity'],'language':heritage['language']})
        person['place']=f'home-{new}';person['cohort']=cohort
        person.setdefault('migration_lineage',[]).append({'request':q['id'],'turn':turn,'from':old,'to':new,
                                                         'origin':prior,'destination':person['place']})
        source_workers=_book_headcount(out,old,q['source_cohort'],-1)
        host_workers=_book_headcount(out,new,cohort,1)
        out['seats'][new]['food']-=fee
        paid=q['timber_escrow']
        q.update(status='completed',finished_turn=turn,timber_escrow=0,
                 timber_spent=paid,host_food_paid=fee,destination_home=person['place'])
        audience=sorted((old,new))
        timeline['summaries'][old]['moved_out']+=1;timeline['summaries'][new]['moved_in']+=1
        ev('migration_departed',old,'One identified resident departed after both parties consented.',
           peer=new,request=q['id'],resident=pid,origin=prior,destination=person['place'],
           private_to=audience,deltas={'population':-1,'workers':source_workers})
        ev('migration_arrived',new,'Registered that same resident at the consenting host.',
           peer=old,request=q['id'],resident=pid,origin=prior,destination=person['place'],
           private_to=audience,deltas={'population':1,'workers':host_workers,'food':-fee})
    if sum(q['population'] for q in out['seats'].values())!=total_before:
        raise ValueError('Inter-polity relocation changed global population')
