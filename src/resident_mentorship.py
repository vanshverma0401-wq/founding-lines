"""Opt-in resident-led occupational transfer at a local Learning House."""
from copy import deepcopy

from generations import age_group, OCCUPATIONS

ORDERS=('begin_mentorship','work_mentorship','end_mentorship')
COSTS={'begin_mentorship':(2,3),'work_mentorship':(2,0),'end_mentorship':(0,0)}
LESSONS=2
PROMPT=("A resettled adult with a recorded occupation can mentor an eligible local adult at your "
        "Learning House. Select the listed mentor@learner, pay 3 timber and 2 effort once, then "
        "work the named mentorship twice on later turns at 2 effort. Both must remain eligible "
        "at your home. End or departure stops unfinished teaching without refund. Completion gives "
        "the pupil a real occupation and provenance, not a clone of the mentor or a shared identity.")


def initialize(w):
    w['resident_mentorship']={s:{'active':None,'history':[]} for s in sorted(w['generations'])}


def _eligible(w,s,mentor,learner,t):
    local=w['generations'][s];people=local['residents'];home=f'home-{s}'
    cohorts=w['society'][s]['cohorts']
    teacher,pupil=people.get(mentor),people.get(learner)
    if (mentor==learner or 'learning_house' not in w['society'][s]['capabilities'] or
        any(not p or p['place']!=home or age_group(p,t)!='adult' or cohorts[p['cohort']]['missing']
            for p in (teacher,pupil)) or teacher['occupation'] not in OCCUPATIONS or
        not teacher.get('migration_lineage') or teacher.get('origin_seat')==s or pupil['occupation']):
        return False
    school=local['school']
    return not school or school['resident'] not in (mentor,learner)


def observation(w,s,obs):
    local=w['resident_mentorship'][s];pending=local['active'];turn=w['turn']
    people=w['generations'][s]['residents']
    pairs={}
    if pending is None:
        for mentor,p in sorted(people.items()):
            if p['occupation'] not in OCCUPATIONS or not p.get('migration_lineage') or p.get('origin_seat')==s:
                continue
            for learner,x in sorted(people.items()):
                if _eligible(w,s,mentor,learner,turn):
                    pairs[mentor+'@'+learner]={'occupation':p['occupation'],'learner_cohort':x['cohort']}
    elif 'enroll_occupation' in obs['targets']:
        busy={pending['mentor'],pending['learner']}
        obs['targets']['enroll_occupation']=[x for x in obs['targets']['enroll_occupation'] if x.split('@')[0] not in busy]
    obs['resident_mentorship']={**deepcopy(local),'candidates':pairs,'lessons_required':LESSONS,'costs':{k:list(v) for k,v in COSTS.items()}}
    obs['targets'].update(begin_mentorship=sorted(pairs),end_mentorship=[pending['id']] if pending else [],
                          work_mentorship=[pending['id']] if pending and _eligible(
                              w,s,pending['mentor'],pending['learner'],turn) else [])
    return obs


def _close(local,q,now,status,reason,ev):
    q.update(status=status,finished_turn=now,reason=reason)
    local['history'].append(q)
    local['active']=None
    ev('mentorship_'+status,q['seat'],'Recorded the local mentorship result.',
       mentorship=q['id'],mentor=q['mentor'],learner=q['learner'],occupation=q['occupation'],
       progress=q['progress'],reason=reason,private_to=[q['seat']],deltas={})


def advance(out,active,obs,i,ev):
    now=i+1
    for s,a in sorted(active.items()):
        order,target=a['order'],a['target']
        if order not in ORDERS:continue
        local=out['resident_mentorship'][s];pending=local['active'];st=out['seats'][s]
        effort,timber=COSTS[order]
        def fail(reason):
            ev('mentorship_deferred',s,'Local mentorship order was not resolved.',order=order,
               reason=reason,private_to=[s],deltas={})
        if target not in obs[s]['targets'][order]:
            fail('target_unavailable');continue
        if a['effort']<effort or st['timber']<timber:
            fail('unfunded_work_or_tuition');continue
        if order=='begin_mentorship':
            mentor,learner=target.split('@')
            if pending or not _eligible(out,s,mentor,learner,now):
                fail('participants_unavailable');continue
            resident=out['generations'][s]['residents'][mentor]
            q={'id':f'mentor-{s}-{now:03d}','seat':s,'mentor':mentor,'learner':learner,
               'place':f'home-{s}','occupation':resident['occupation'],'status':'active','started':now,
               'source_move':resident['migration_lineage'][-1]['request'],'progress':0,'tuition_timber':timber}
            st['timber']-=timber;local['active']=q
            ev('mentorship_started',s,'Paid tuition once for local resident-led lessons.',
               mentorship=q['id'],mentor=mentor,learner=learner,occupation=q['occupation'],
               private_to=[s],deltas={'timber':-timber})
        elif order=='end_mentorship':
            _close(local,pending,now,'declined','governor_ended',ev)
        elif (pending['started']>=now or not _eligible(out,s,pending['mentor'],pending['learner'],now)):
            fail('later_local_attendance_required')
        else:
            pending['progress']+=1
            if pending['progress']==LESSONS:
                learner=out['generations'][s]['residents'][pending['learner']]
                learner['occupation']=pending['occupation']
                learner['occupation_provenance']={k:pending[k] for k in ('id','mentor','place','source_move')}
                _close(local,pending,now,'completed','lessons_attended',ev)
            else:
                ev('mentorship_lesson',s,'One later lesson counted at the local Learning House.',
                   mentorship=pending['id'],progress=pending['progress'],private_to=[s],deltas={})


def settle_presence(out,now,ev):
    """Check after meals and both dated relocations; only a vanished participant ends pending tuition."""
    for s,local in sorted(out['resident_mentorship'].items()):
        q=local['active']
        if not q:continue
        people=out['generations'][s]['residents']
        if any(k not in people or people[k]['place']!=q['place'] or age_group(people[k],now)!='adult'
               for k in (q['mentor'],q['learner'])):
            _close(local,q,now,'interrupted','participant_left_or_aged',ev)
