"""Fictional plural local traditions, paid archives and delayed knowledge exchange."""
from __future__ import annotations

from copy import deepcopy

ORDERS=('archive_practice','festival','share_practice','study_import')
RULES={'archive_effort':2,'archive_timber':3,'festival_effort':2,'festival_food':3,
       'share_effort':1,'share_timber':1,'transit_turns':2,'study_effort':2,
       'study_timber':2,'festival_interval':3,'wellbeing_cap':8}
TRADITIONS = {
    'a':('Ridge Marking','Reed Weaving'),
    'b':('Stone Mapping','Rain Chimes'),
    'c':('Seed Counting','Lantern Work'),
    'd':('River Sketching','Wood Patterns'),
}
PROMPT=(
    'Households have their own invented traditions. Archive an observed practice with two effort and three timber. '
    'Its archive can host an opt-in festival, costing two effort and three food for recorded social participation. '
    'Share a local archive with a known peer using the named target; exchanges cost one effort and one timber, '
    'take two turns, and cannot be studied before delivery. Study an addressed import for two effort and two timber. '
    'Peer practices increase education; a studied field tradition adds one food when farming, and a craft tradition '
    'adds one timber when gathering wood. You do not replace a household’s identity or adopt a practice automatically.'
)


def initialize(w):
    if 'culture' in w:raise ValueError('Culture already initialized')
    cov={'local':{},'exchanges':{}}
    for s,x in sorted(w['society'].items()):
        groups={}
        for j,(key,g) in enumerate(sorted(x['cohorts'].items())):
            label=TRADITIONS[s][j%len(TRADITIONS[s])]
            pid=f'practice-{key}'
            groups[pid]={'id':pid,'cohort':key,'name':label,'origin_seat':s,
                         'initial_identity':f'identity-{key}',
                         'practice_kind':('field','craft')[j%2],
                         'wellbeing':0,'attendance_total':0,'last_festival':None}
        cov['local'][s]={'traditions':groups,'archives':{},'studied':{},
                         'education_points':0}
    w['culture']=cov
    return w


def observation(w,s,o):
    cv=w['culture']; local=cv['local'][s];turn=o['turn']; known=o.get('contacts',{})
    exchanges={k:deepcopy(v) for k,v in sorted(cv['exchanges'].items())
               if s==v['from'] or s==v['to'] and v['status']!='in_transit'}
    sent={(q['archive'],q['to']) for q in cv['exchanges'].values() if q['from']==s}
    o['culture']={**deepcopy(local),'exchanges':exchanges,'rules':deepcopy(RULES)}
    o['targets'].update(
        archive_practice=sorted(k for k in local['traditions'] if k not in local['archives']),
        festival=sorted(k for k in local['archives'] if local['traditions'][k]['last_festival'] is None
                        or turn-local['traditions'][k]['last_festival']>=RULES['festival_interval']),
        share_practice=sorted(f'{k}@{p}' for k in local['archives'] for p in known if p!=s and (k,p) not in sent),
        study_import=sorted(k for k,x in exchanges.items() if x['to']==s and x['status']=='delivered'
                            and x['archive'] not in local['studied']),
    )
    return o


def advance(w,out,active,obs,i,ev):
    now=i+1;cv=out['culture']
    for k,q in sorted(cv['exchanges'].items()):
        if q['status']=='in_transit' and q['expected_turn']<=now:
            q.update(status='delivered',delivered_turn=now)
            ev('practice_delivered',q['from'],'An addressed archive copy reached its recipient.',
               peer=q['to'],exchange=k,archive=q['archive'],private_to=sorted((q['from'],q['to'])),deltas={})
    for s,order in sorted(active.items()):
        k=order['order']; target=order['target']
        if k not in ORDERS:continue
        st=out['seats'][s];local=cv['local'][s]
        def fail(msg):
            ev('culture_deferred',s,f"Culture: {msg}.",order=k,reason=msg,private_to=[s],deltas={})
        if target not in obs[s]['targets'][k]:
            fail('target is not available in the recorded observation');continue
        if k=='archive_practice':
            cost=RULES['archive_timber']; effort=RULES['archive_effort']
            if order['effort']<effort or st['timber']<cost:
                fail(f'requires {effort} effort and {cost} timber');continue
            st['timber']-=cost
            p=local['traditions'][target]
            archive={'id':target,'name':p['name'],'kind':p['practice_kind'],
                     'origin_seat':s,'origin_identity':p['initial_identity'],'origin_cohort':p['cohort'],
                     'version':1,'created_turn':now}
            local['archives'][target]=archive
            ev('practice_archived',s,f"Documented {p['name']} in the local archive.",
               archive=target,version=archive['version'],private_to=[s],deltas={'timber':-cost})
        elif k=='festival':
            cost=RULES['festival_food'];effort=RULES['festival_effort']
            if order['effort']<effort or st['food']<cost:
                fail(f'requires {effort} effort and {cost} food');continue
            p=local['traditions'][target]
            household=out['society'][s]['cohorts'][p['cohort']]
            # Document actual participation. Residents unable to attend need not adopt the practice.
            capacity=max(0,household['population']-household.get('missing',0))
            if not capacity:
                fail('no members of this household can participate this turn');continue
            attendance=min(4,capacity)
            st['food']-=cost
            p['attendance_total']+=attendance;p['last_festival']=now
            prior=p['wellbeing'];p['wellbeing']=min(RULES['wellbeing_cap'],prior+attendance)
            ev('festival_held',s,f"{attendance} residents participated in {p['name']}.",archive=target,
               attendance=attendance,wellbeing_before=prior,wellbeing_after=p['wellbeing'],
               private_to=[s],deltas={'food':-cost})
        elif k=='share_practice':
            cost=RULES['share_timber'];effort=RULES['share_effort']
            if order['effort']<effort or st['timber']<cost:
                fail(f'requires {effort} effort and {cost} timber');continue
            archive,peer=target.split('@',1)
            st['timber']-=cost
            id=f'practice-x-{s}-{peer}-{now:03d}'
            q={'id':id,'archive':archive,'copy':deepcopy(local['archives'][archive]),'from':s,'to':peer,
               'status':'in_transit','posted_turn':now,'expected_turn':now+RULES['transit_turns']}
            cv['exchanges'][id]=q
            ev('practice_dispatched',s,f"Sent an archive copy expected at Turn {q['expected_turn']}.",
               peer=peer,archive=archive,exchange=id,private_to=[s],deltas={'timber':-cost})
        else:
            cost=RULES['study_timber'];effort=RULES['study_effort']
            if order['effort']<effort or st['timber']<cost:
                fail(f'requires {effort} effort and {cost} timber');continue
            q=cv['exchanges'][target];source=q['archive']
            st['timber']-=cost
            local['studied'][source]={'copy':deepcopy(q['copy']),'exchange':target,'studied_turn':now}
            local['education_points']+=2
            q.update(status='studied',studied_turn=now)
            ev('practice_studied',s,f"Studied a peer’s {q['copy']['name']} without altering local identities.",
               peer=q['from'],exchange=target,archive=source,education_delta=2,
               private_to=sorted((s,q['from'])),deltas={'timber':-cost})


def production_bonus(w,s,a):
    learned={r['copy']['kind'] for r in w['culture']['local'][s]['studied'].values()}
    return int(a['farm']>0 and 'field' in learned),int(a['wood']>0 and 'craft' in learned)
