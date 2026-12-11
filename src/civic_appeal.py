"""Optional voluntary cross-jurisdiction title review, scoped to real local mandates."""
from copy import deepcopy
import jurisdiction
import politics

ORDERS=('request_civic_review','consent_civic_review','decline_civic_review','decide_civic_review')
RULES={'window':8,'remedies':['mixed','uphold']}
PROMPT=("A currently elected delegate may privately invite a known elected peer to review a denied local title appeal. "
        "The reviewer can see the invitation, not the title evidence, until both elected authorities sign. "
        "An election changes the mandate and pauses the case until both give fresh consent. "
        "Either party may decline. Only the named independent reviewer can uphold the title or restore mixed use; "
        "the exact title, municipality and ownership must still match. No funds or ownership change.")


def initialize(w):
    w['civic_appeal']={'cases':{}}


def _authority(w,s,now):
    row=w['land_governance'][s]
    if politics.is_active(w,s) and row['leader'] in jurisdiction._qualifying(w,s) and now<row['next_election']:
        return {'term':row['term'],'delegate':row['leader']}
    return None


def _title(w,s,q):
    k=q['tile']; title=w['land_governance'][s]['titles'].get(k)
    return title if (title and title['revision']==q['revision'] and title['use']!='mixed'
         and w['ownership'].get(k)==s and jurisdiction._city(w,s,k)==q['municipality']) else None


def _match(w,q,now):
    return {k:_authority(w,k,now) for k in q['parties']}


def _view(q,s):
    # The addressed reviewer receives the routing fields, but nothing about
    # the tile, ordinary appeal or remedy substance before actual consent.
    public={'id','origin','reviewer','status','requested','expires','authorized','closed','decision','start_term'}
    base={k:deepcopy(v) for k,v in q.items() if k in public}
    if s==q['origin'] or (q['authorized'] is not None and q['status']!='paused'):
        base['evidence']=deepcopy(q['evidence'])
    return base


def observe(w,s,o):
    now=o['turn'];cases=w['civic_appeal']['cases']
    inside={k:q for k,q in sorted(cases.items()) if s in q['parties']}
    t=o['targets'];t.update({order:[] for order in ORDERS})
    o['civic_appeal']={'docket':{k:_view(q,s) for k,q in inside.items()},'rules':deepcopy(RULES)}
    if not _authority(w,s,now):return o
    already={q['appeal'] for q in inside.values() if q['origin']==s}
    for aid,a in sorted(w['land_governance'][s]['appeals'].items()):
        title=w['land_governance'][s]['titles'].get(a['tile'])
        if (aid in already or a['status']!='denied' or not title or title['use']=='mixed' or title['revision']!=a['revision']
                or not _title(w,s,{**a,'municipality':title['municipality']})):
            continue
        t['request_civic_review']+=[f'{aid}@{p}' for p in sorted(o['contacts']) if p!=s and _authority(w,p,now)]
    for k,q in inside.items():
        if q['status'] not in ('awaiting','authorized','paused') or now>q['expires']:continue
        t['decline_civic_review'].append(k)
        mandates=_match(w,q,now)
        if q['status'] in ('awaiting','paused') and q['signatures'].get(s)!=mandates[s] and mandates[s]:
            t['consent_civic_review'].append(k)
        elif (q['status']=='authorized' and q['reviewer']==s
                and mandates==q['signatures'] and all(mandates.values())):
            t['decide_civic_review']+=[f'{k}@{r}' for r in RULES['remedies']]
    return o


def advance(w,out,active,obs,i,ev):
    now=i+1;cases=out['civic_appeal']['cases']
    def notify(kind,s,q,msg,**data):
        ev(kind,s,msg,private_to=sorted(q['parties']),case=q['id'],deltas={},**data)
    def deny(s):
        ev('civic_review_deferred',s,'No current authority is available for that docket action.',private_to=[s],deltas={})

    # Election resolution has already run. A newly elected mandate at this
    # boundary can administer a later observed order but cannot retroactively
    # validate an action not signed under that mandate.
    for q in cases.values():
        if q['status'] not in ('awaiting','authorized','paused'):continue
        if not _title(out,q['origin'],q) or not all(politics.is_active(out,s) for s in q['parties']):
            q.update(status='ended_jurisdiction',closed=now)
            notify('civic_review_jurisdiction_ended',q['origin'],q,'The title or its authority changed; no remedy can be awarded.')
            continue
        mandates=_match(out,q,now)
        if any(q['signatures'][s]!=mandates[s] for s in q['signatures']):
            q.update(signatures={},status='paused',authorized=None)
            notify('civic_review_succession_pause',q['origin'],q,'At least one mandate changed; both must reconfirm.')

    decisions=[]
    for s,a in sorted(active.items()):
        order,raw=a['order'],a['target']
        if order not in ORDERS:continue
        auth=_authority(out,s,now)
        if raw not in obs[s]['targets'].get(order,()) or not auth:
            deny(s);continue
        key,_,arg=raw.partition('@')
        if order=='request_civic_review':
            aid=key;reviewer=arg
            local=out['land_governance'][s]
            prior=local['appeals'].get(key)
            title=prior and local['titles'].get(prior['tile'])
            if (not prior or not title or prior['status']!='denied' or not _authority(out,reviewer,now)
                    or not _title(out,s,{**prior,'municipality':title['municipality']})
                    or any(q['appeal']==aid and q['origin']==s for q in cases.values())):
                deny(s);continue
            evidence={'tile':prior['tile'],'revision':prior['revision'],'municipality':title['municipality'],
                      'local_decision':{'closed':prior['closed_turn'],'status':'denied'},'current_use':title['use']}
            q={'id':f'civreview-{now:03d}-{s}','appeal':aid,'origin':s,'reviewer':reviewer,'parties':sorted((s,reviewer)),
               'requested':now,'expires':now+RULES['window'],'status':'awaiting','authorized':None,'closed':None,
               'decision':None,'start_term':auth['term'],'signatures':{s:auth},'evidence':evidence,
               **{k:evidence[k] for k in ('tile','revision','municipality')}}
            cases[q['id']]=q
            notify('civic_review_requested',s,q,'A strictly scoped independent review was invited.')
            continue
        q=cases[key]
        if q['status'] not in ('awaiting','authorized','paused') or now>q['expires'] or s not in q['parties']:
            deny(s);continue
        if order=='decline_civic_review':
            q.update(status='declined',closed=now)
            notify('civic_review_declined',s,q,'The party closed review without changing the title.')
        elif order=='consent_civic_review':
            if q['status'] not in ('awaiting','paused') or q['signatures'].get(s)==auth:
                deny(s);continue
            q['signatures'][s]=auth
            notify('civic_review_signed',s,q,'Recorded that elected delegate’s dated signature.')
        else: decisions.append((s,q,arg))

    for s,q,result in decisions:
        mandates=_match(out,q,now);title=_title(out,q['origin'],q)
        if (q['reviewer']!=s or q['status']!='authorized' or not all(mandates.values())
                or mandates!=q['signatures'] or not title or result not in RULES['remedies']):
            deny(s);continue
        if result=='mixed':title.update(use='mixed',external_review=q['id'])
        q.update(status='resolved',closed=now,decision=result)
        notify('civic_review_resolved',s,q,'The limited review closed; ownership and funds are unchanged.',remedy=result)

    for q in cases.values():
        if q['status'] in ('awaiting','paused'):
            mandates=_match(out,q,now)
            if all(mandates.values()) and mandates==q['signatures']:
                q.update(status='authorized',authorized=now)
                notify('civic_review_authorized',q['origin'],q,'Both elected mandates permit narrowly scoped evidence.')
        if q['status'] in ('awaiting','paused','authorized') and now>=q['expires']:
            q.update(status='expired',closed=now)
            notify('civic_review_expired',q['origin'],q,'The review deadline passed; no title change was made.')
