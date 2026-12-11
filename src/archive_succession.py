"""Optional long-lived education records with a finite training appointment."""
from copy import deepcopy
import generations

ORDERS=('preserve_occupation','enroll_archive_successor','teach_archive_successor','cancel_archive_successor')
COSTS={'preserve_occupation':(2,3),'enroll_archive_successor':(1,2),
       'teach_archive_successor':(2,0),'cancel_archive_successor':(0,0)}
TERM=3
PROMPT=("In the Scholastic era a Learning House can preserve a locally mentored worker's skill and heritage "
        "provenance with two effort and three timber. If no adult of that trade remains, enroll an eligible "
        "adult using archive@resident (one effort and two timber). Teach on two later turns before the "
        "three-turn deadline. Ending, expiration or loss of local attendance does not refund tuition. "
        "The student learns the occupation but keeps their own household and heritage.")


def initialize(w):
    w['archive_succession']={s:{'records':{},'course':None,'history':[]} for s in sorted(w['seats'])}


def _adults(w,s,now):
    return {k:p for k,p in w['generations'][s]['residents'].items() if generations.age_group(p,now)=='adult'}


def _available(w,s,p):
    return (p['place']==f'home-{s}' and not w['society'][s]['cohorts'][p['cohort']]['missing'])


def _options(w,s,now):
    local=w['archive_succession'][s];gen=w['generations'][s];mentor=w['resident_mentorship'][s]
    picks={k:[] for k in ORDERS}; adults=_adults(w,s,now);course=local['course']
    if gen['era']=='founding' or 'learning_house' not in w['society'][s]['capabilities']:return picks
    active_trades={p['occupation'] for p in adults.values() if p['occupation']}
    recorded={q['occupation'] for q in local['records'].values()}
    picks['preserve_occupation']=sorted(k for k,p in adults.items() if _available(w,s,p) and p['occupation'] not in recorded
                and any(q['status']=='completed' and q['learner']==k and
                        q['id']==p.get('occupation_provenance',{}).get('id') for q in mentor['history']))
    if course:
        picks['cancel_archive_successor']=[course['id']]
        p=adults.get(course['learner'])
        if p and _available(w,s,p) and now<=course['deadline']:
            picks['teach_archive_successor']=[course['id']]
    else:
        busy={mentor['active']['learner']} if mentor['active'] else set()
        if gen['school']:busy.add(gen['school']['resident'])
        picks['enroll_archive_successor']=sorted(q['id']+'@'+k for q in local['records'].values()
                if q['occupation'] not in active_trades
                for k,p in adults.items() if k not in busy and not p['occupation'] and _available(w,s,p))
    return picks


def observation(w,s,o):
    x=w['archive_succession'][s];course=x['course']
    o['archive_succession']={'records':deepcopy(x['records']),'course':deepcopy(course),
                            'recent_history':deepcopy(x['history'][-6:]),'term':TERM}
    o['targets'].update(_options(w,s,o['turn']))
    if course:
        pupil=course['learner']
        o['targets']['enroll_occupation']=[t for t in o['targets']['enroll_occupation'] if t.split('@')[0]!=pupil]
        o['targets']['begin_mentorship']=[t for t in o['targets']['begin_mentorship'] if t.split('@')[1]!=pupil]
        candidates=o['resident_mentorship']['candidates']
        for k in list(candidates):
            if k.split('@')[1]==pupil:candidates.pop(k)
    return o


def _event(ev,s,kind,**kw):
    ev('archive_succession_'+kind,s,'Local archive education: '+kind.replace('_',' ')+'.',
       private_to=[s],**kw)


def _close(local,s,now,status,ev):
    c=local['course'];c.update(status=status,finished=now)
    local['history'].append(c)
    local['course']=None
    _event(ev,s,status,course=c['id'],learner=c['learner'],archive=c['archive'],deltas={})


def advance(out,active,obs,i,ev):
    now=i+1
    for s,local in sorted(out['archive_succession'].items()):
        if local['course'] and local['course']['deadline']<now:_close(local,s,now,'expired',ev)
        a=active[s];order,target=a['order'],a['target']
        if order not in ORDERS:continue
        effort,cost=COSTS[order];seat=out['seats'][s]
        def fail(reason):_event(ev,s,'deferred',order=order,reason=reason,deltas={})
        if target not in obs[s]['targets'][order] or target not in _options(out,s,now)[order]:
            fail('current_archive_opportunity_required');continue
        if a['effort']<effort or seat['timber']<cost:
            fail('unfunded_staff_or_tuition');continue
        people=out['generations'][s]['residents']
        if order=='preserve_occupation':
            p=people[target];source=p['occupation_provenance']
            group=out['heritage'][s]['groups'][p['cohort']];ident='succession-'+s+'-'+p['occupation']
            seat['timber']-=cost
            local['records'][ident]={'id':ident,'author':target,'occupation':p['occupation'],'sealed':now,
                    'source_mentor':source['mentor'],'source_course':source['id'],'source_move':source['source_move'],
                    'identity':group['identity'],'language':group['language']}
            _event(ev,s,'preserved',archive=ident,author=target,deltas={'timber':-cost})
        elif order=='enroll_archive_successor':
            aid,pupil=target.split('@');seat['timber']-=cost
            local['course']={'id':f'successor-{s}-{now:03d}','archive':aid,'learner':pupil,
                             'started':now,'deadline':now+TERM,'progress':0}
            _event(ev,s,'enrolled',archive=aid,learner=pupil,deadline=now+TERM,deltas={'timber':-cost})
        elif order=='cancel_archive_successor':
            _close(local,s,now,'cancelled',ev)
        else:
            c=local['course'];c['progress']+=1
            _event(ev,s,'lesson',course=c['id'],progress=c['progress'],deltas={})
            if c['progress']==2:
                ar=local['records'][c['archive']]; ar['last_applied']=now; ar['applications']=ar.get('applications',0)+1
                p=people[c['learner']]; p['occupation']=ar['occupation']
                p['archive_occupation_provenance']={'archive':ar['id'],'author':ar['author'],'finished':now}
                _close(local,s,now,'completed',ev)


def settle_presence(out,now,ev):
    for s,l in sorted(out['archive_succession'].items()):
        c=l['course'];p=_adults(out,s,now).get(c['learner']) if c else None
        if c and (not p or p['place']!=f'home-{s}'):_close(l,s,now,'interrupted',ev)
