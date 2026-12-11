"""Fictional languages, authored works, ceremonial calendars and institutional memory."""
from __future__ import annotations

from copy import deepcopy

ORDERS=('commission_art','schedule_gathering','retire_gathering',
        'start_interpretation','work_interpretation','read_interpretation')
RULES={'art_timber':2,'art_effort':2,'gathering_food':2,'gathering_effort':1,
       'gathering_interval':4,'participation_cap':3,'interpret_timber':3,
       'interpret_effort':2,'interpret_turns':2,'read_effort':1}
LANGUAGES={'a':('Rill Notes','Alder Cant'),'b':('Pebble Lines','Moor Talk'),
           'c':('Seed Speech','Lantern Signs'),'d':('Thread Verse','River Call')}
PROMPT=(
    'Each household keeps its invented founding language. Commission an expressive work with two timber '
    'and two effort. Schedule a recurring voluntary gathering from that work with two food and one effort; '
    'actual attendance requires served households and reserves, and the calendar preserves its own lineage. '
    'Interpret a delivered peer archive: three timber and two effort to start, two later two-effort turns '
    'to open it locally. A separate reading order of one effort produces exactly two education points. '
    'No identity or language is automatically replaced by study or participation.'
)


def initialize(w):
    if 'heritage' in w:raise ValueError('Heritage already initialized')
    if 'culture' not in w:raise ValueError('Heritage requires the local archive')
    w['heritage']={}
    for s,h in sorted(w['society'].items()):
        groups={}
        for i,(k,g) in enumerate(sorted(h['cohorts'].items())):
            groups[k]={'id':k,'language':LANGUAGES[s][i%len(LANGUAGES[s])],
                      'identity':f'heritage-{k}','attendance':0}
        w['heritage'][s]={'groups':groups,'art':{},'calendars':{},'interpreter':None,
                          'interpreted':{},'readings':{},'memory':[]}
    return w


def _archive_known(w,s):
    return {k:x for k,x in w['culture']['exchanges'].items() if x['to']==s and x['status'] in ('delivered','studied')}


def observation(w,s,o):
    h=w['heritage'][s]
    o['heritage']={**deepcopy({k:v for k,v in h.items() if k!='memory'}),
                   'memory_count':len(h['memory']),'recent_memory':deepcopy(h['memory'][-3:]),
                   'rules':deepcopy(RULES)}
    ready=_archive_known(w,s)
    o['targets'].update(
        commission_art=sorted(k for k in h['groups'] if k not in h['art']),
        schedule_gathering=sorted(x['id'] for x in h['art'].values() if x['id'] not in h['calendars']),
        retire_gathering=sorted(h['calendars']),
        start_interpretation=sorted(k for k,q in ready.items() if q['archive'] not in h['interpreted'])
            if h['interpreter'] is None else [],
        work_interpretation=[h['interpreter']['exchange']] if h['interpreter'] else [],
        read_interpretation=sorted(k for k in h['interpreted'] if k not in h['readings']),
    )
    return o


def advance(w,out,active,obs,i,ev):
    now=i+1
    for s,a in sorted(active.items()):
        kind,target=a['order'],a['target']
        if kind not in ORDERS:continue
        h=out['heritage'][s]; st=out['seats'][s]
        def fail(reason):
            ev('heritage_deferred',s,'Heritage: '+reason+'.',order=kind,reason=reason,private_to=[s],deltas={})
        def evmem(e_kind,txt,deltas=None,**fields):
            payload=dict(kind=e_kind,turn=now,**fields)
            h['memory'].append(deepcopy(payload))
            ev(e_kind,s,txt,private_to=[s],deltas=deltas or {},**fields)
        if target not in obs[s]['targets'][kind]:
            fail('target is unavailable in the recorded observation');continue
        if kind=='commission_art':
            cost=RULES['art_timber'];effort=RULES['art_effort']
            if a['effort']<effort or st['timber']<cost:
                fail(f'requires {effort} effort and {cost} timber');continue
            st['timber']-=cost
            g=h['groups'][target]; aid='work-'+target
            h['art'][target]={'id':aid,'cohort':target,'language':g['language'],
                             'root_identity':g['identity'],'created_turn':now,'edition':1}
            evmem('expressive_work_created','Commissioned a permanent local work without changing a language.',
                  {'timber':-cost},work=aid,cohort=target,language=g['language'])
        elif kind=='schedule_gathering':
            cost=RULES['gathering_food'];effort=RULES['gathering_effort']
            if a['effort']<effort or st['food']<cost:
                fail(f'requires {effort} effort and {cost} food');continue
            st['food']-=cost
            art=next(q for q in h['art'].values() if q['id']==target)
            h['calendars'][target]={'work':target,'host':art['cohort'],'started_turn':now,
                                    'next_turn':now+1,'occurrences':0,'last_attendance':{}}
            evmem('ceremonial_calendar_added','Scheduled a voluntary recurring game gathering.',
                  {'food':-cost},work=target,host=art['cohort'],next_turn=now+1)
        elif kind=='retire_gathering':
            q=h['calendars'].pop(target)
            evmem('ceremonial_calendar_retired','Ended the calendar, preserving the authored work and record.',
                  work=target,occurrences=q['occurrences'])
        elif kind=='start_interpretation':
            cost=RULES['interpret_timber'];effort=RULES['interpret_effort']
            if a['effort']<effort or st['timber']<cost:
                fail(f'requires {effort} effort and {cost} timber');continue
            q=_archive_known(w,s)[target]
            st['timber']-=cost
            h['interpreter']={'exchange':target,'archive':q['archive'],'copy':deepcopy(q['copy']),
                              'started_turn':now,'progress':0}
            evmem('interpretation_queued','Paid once to begin interpretation of a delivered archive.',
                  {'timber':-cost},archive=q['archive'],exchange=target)
        elif kind=='work_interpretation':
            q=h['interpreter']
            if a['effort']<RULES['interpret_effort'] or q['started_turn']>=now:
                fail('requires two effort in a later season');continue
            q['progress']+=1
            done=q['progress']==RULES['interpret_turns']
            if done:
                h['interpreted'][q['archive']]={'exchange':target,'source':deepcopy(q['copy']),
                                                 'opened_turn':now,'scope':'local-reading-room'}
                h['interpreter']=None
            evmem('interpretation_opened' if done else 'interpretation_worked',
                  'Opened a localized archive for civic readers.' if done else 'Recorded interpreter work.',
                  archive=q['archive'],exchange=target,progress=q['progress'])
        elif kind=='read_interpretation':
            if a['effort']<RULES['read_effort']:
                fail('requires one reserved effort');continue
            c=out['culture']['local'][s]
            h['readings'][target]={'read_turn':now,'academy_education':2}
            c['education_points']+=2
            evmem('localized_archive_read','Used an opened cultural archive for local civic learning.',
                  archive=target,education_delta=2)


def after_feed(out,s,turn,ev):
    h=out['heritage'][s]; st=out['seats'][s]; cohorts=out['society'][s]['cohorts']
    for k,q in sorted(h['calendars'].items()):
        if q['next_turn']!=turn:continue
        q['next_turn']+=RULES['gathering_interval']
        # Attendance is an abstract household participation rule, not a claim about human beliefs.
        participating={g:min(y['fed'],RULES['participation_cap']) for g,y in sorted(cohorts.items())
                       if y['missing']==0 and y['fed']>0}
        holiday_ok=q['host'] in participating and st['food']>0
        q['last_attendance']=participating if holiday_ok else {}
        if holiday_ok:
            st['food']-=1; q['occurrences']+=1
            for g,n in participating.items():h['groups'][g]['attendance']+=n
        kind='ceremonial_gathering_held' if holiday_ok else 'ceremonial_gathering_deferred'
        log={'kind':kind,'turn':turn,'work':k,'attendance':deepcopy(q['last_attendance']),
             'next_turn':q['next_turn']}
        h['memory'].append(log)
        ev(kind,s,'Recorded attendance without altering identities.' if holiday_ok else 'The host or venue lacked funds after meals.',
           work=k,attendance=deepcopy(q['last_attendance']),next_turn=q['next_turn'],
           private_to=[s],deltas={'food':-1} if holiday_ok else {})
