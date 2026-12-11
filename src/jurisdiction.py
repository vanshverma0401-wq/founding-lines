"""Optional fictional municipal land-use rights and delegated succession."""
from __future__ import annotations

from copy import deepcopy
import government_forms

ORDERS = ('nominate_delegate','register_title','appeal_title','municipal_compact')
USES = ('commons','cultivation','works')
RULES = {
    'first_election_turn':4,'term_turns':5,'minimum_delegate_population':2,
    'minimum_civic_trust':-2,'title_effort':1,'compact_effort':2,
    'appeal_wait_turns':2,'hardship_review_threshold':2,
    'boundary':'Nearest own recorded settlement in orthogonal distance; ties use settlement ID.',
    'election':'Resident weights follow their own enrolled delegate, else the eligible nominee with uniquely highest trust. Strict majority required.',
    'authority':'Only an elected delegate in a current term may register new titles or cross-municipal compacts.',
    'rights':{'mixed':['plant','build_road'],'commons':[],'cultivation':['plant'],'works':['build_road']},
    'appeal':'A current title can receive one local appeal. A qualifying household hardship can restore mixed use.',
    'succession':'A change in delegate advances the docket term and adds one turn to pending reviews.',
}


def initialize(w):
    if 'land_governance' in w:
        raise ValueError('Jurisdiction already initialized')
    if 'society' not in w:
        raise ValueError('Jurisdiction requires household society')
    w['land_governance']={s:{'leader':None,'term':0,'next_election':RULES['first_election_turn'],
                             'nominees':[],'election':None,'titles':{},'appeals':{},'compacts':{}}
                          for s in sorted(w['seats'])}
    return w


def _xy(t):
    _,x,y=t.split('-')
    return int(x),int(y)


def _distance(a,b):
    p,q=_xy(a),_xy(b)
    return abs(p[0]-q[0])+abs(p[1]-q[1])


def _city(w,s,k):
    local=[(a['id'],a['tile']) for a in w['settlements'] if a['seat']==s
           and w['ownership'].get(a['tile'])==s]
    if not local:return None
    return min(local,key=lambda p:(_distance(p[1],k),p[0]))[0]


def _qualifying(w,s):
    trust=w.get('institutions',{}).get(s,{}).get('trust',{})
    return {k:trust.get(k,0) for k,g in w['society'][s]['cohorts'].items()
            if g['population']>=RULES['minimum_delegate_population']
            and trust.get(k,0)>=RULES['minimum_civic_trust']}


def _asset_rights(w,s,tile):
    active_field=any(f['tile']==tile and f['status']!='harvested' for f in w.get('fields',{}).values())
    active_road=any(tile in v['endpoints']
                    for key in ('roads','projects') for v in w.get('civic',{}).get(key,{}).values())
    allowed=set(RULES['rights'])
    if active_field:allowed-={'commons','works'}
    if active_road:allowed-={'commons','cultivation'}
    return allowed


def permit(w,s,order,target):
    """Limit existing plant and road choices without changing any model action."""
    if order not in ('plant','build_road'):
        return True
    local=w['land_governance'][s]
    ends=[target] if order=='plant' else target.split('@')
    if order=='build_road' and (len(ends)!=2 or _distance(*ends)!=1):
        return False
    for t in ends:
        if w['ownership'].get(t)!=s:
            if order=='build_road':return False
            continue  # Unclaimed planting stays under the base rule.
        title=local['titles'].get(t,{}).get('use','mixed')
        if order not in RULES['rights'][title]:return False
    if order=='build_road':
        boroughs=sorted(_city(w,s,t) or '' for t in ends)
        if boroughs[0]!=boroughs[1]:
            key='@'.join(sorted(ends))
            return local['compacts'].get(key,{}).get('municipalities')==boroughs
    return True


def observation(w,s,ob):
    local=w['land_governance'][s];t=ob['turn'];qualified=_qualifying(w,s)
    power=(local['leader'] in qualified and t<local['next_election'])
    own=set(ob['own_tiles'])
    pending={d['tile'] for d in local['appeals'].values() if d['status']=='pending'}
    titles=[]
    for k in sorted(own):
        if not power or k in pending or ob['tiles'].get(k,{}).get('terrain')=='river':continue
        allowed=_asset_rights(w,s,k)
        old=local['titles'].get(k,{}).get('use','mixed')
        titles.extend(f'{k}@{r}' for r in USES if r in allowed and r!=old)
    compacts=[]
    for k in sorted(own):
        if not power:break
        city=_city(w,s,k)
        for l in sorted(own):
            if l<=k or _distance(k,l)!=1 or ob['tiles'].get(l,{}).get('terrain')=='river' or (
               ob['tiles'].get(k,{}).get('terrain')=='river'):continue
            other=_city(w,s,l)
            edge=f'{k}@{l}'
            if city and other and city!=other and local['compacts'].get(edge,{}).get('municipalities')!=sorted([city,other]):
                compacts.append(edge)
    # Expose only local history; exact venue and right accompany each owned title.
    view={'leader':local['leader'],'term':local['term'],'next_election':local['next_election'],
          'nominees':deepcopy(local['nominees']),'election':deepcopy(local['election']),
          'titles':{k:deepcopy(d) for k,d in local['titles'].items() if k in own},
          'appeals':deepcopy(local['appeals']),'compacts':{k:deepcopy(d) for k,d in local['compacts'].items()
                                                       if set(d['endpoints'])<=own},
          'municipalities':{k:_city(w,s,k) for k in sorted(own)},'rules':deepcopy(RULES)}
    return view, {
        'nominate_delegate': sorted(set(qualified)-set(local['nominees'])) if t<local['next_election'] else [],
        'register_title':titles,
        'appeal_title':sorted(k for k,d in local['titles'].items()
                             if k in own and k not in pending and not d.get('reviewed') and d['use']!='mixed'),
        'municipal_compact':sorted(compacts),
    }


def filter_targets(w,s,ob):
    """Apply new title and compact rights after the base terrain/workshop menu."""
    for order in ('plant','build_road'):
        if order in ob['targets']:
            ob['targets'][order]=[x for x in ob['targets'][order] if permit(w,s,order,x)]
    return ob


def _election(w,s,t,ev):
    local=w['land_governance'][s]
    groups=w['society'][s]['cohorts']; qualified=_qualifying(w,s)
    former=local['leader']
    candidates=sorted(set(local['nominees']) & set(qualified))
    voted=[]
    authored='government_forms' in w
    form=government_forms.mode(w,s,t)
    weight=government_forms.weights(groups,form)
    best=max((qualified[k] for k in candidates),default=None)
    favorites=[k for k in candidates if qualified[k]==best]
    for k,g in sorted(groups.items()):
        if g['population']<=0:continue
        choice=k if k in candidates else favorites[0] if len(favorites)==1 else None
        item={'district':k,'eligible_residents':g['population'],'delegate':choice}
        if authored:item['representation_weight']=weight[k]
        voted.append(item)
    population=sum(v['eligible_residents'] for v in voted)
    total_weight=sum(weight.values())
    totals={k:sum(weight[v['district']] for v in voted if v['delegate']==k) for k in candidates}
    leader=next((k for k in candidates if totals[k]*2>total_weight),None)
    deadline=t+RULES['term_turns']
    local.update(leader=leader,term=local['term']+1,next_election=deadline,nominees=[],
                 election={'turn':t,'vote_weights':voted,'totals':totals,'population':population,'delegate':leader})
    if authored:local['election'].update(representation_form=form,total_weight=total_weight)
    ev('municipal_election',s,'Local delegates elected a leader.' if leader else 'No majority: the jurisdiction entered caretaker status.',
       leadership_before=former,leadership_after=leader,term=local['term'],ballot=deepcopy(local['election']))
    if former!=leader:
        for a in local['appeals'].values():
            if a['status']=='pending':
                a['reviews_at']+=1;a['jurisdiction_term']=local['term']
                ev('appeal_transferred',s,'The new term inherited the pending appeal and moved its review one turn.',
                   where=a['tile'],appeal=a['id'],reviews_at=a['reviews_at'],term=local['term'])


def _review(w,s,t,ev):
    local=w['land_governance'][s]
    for a in local['appeals'].values():
        if a['status']!='pending' or t<a['reviews_at']:continue
        k=a['tile']; title=local['titles'].get(k)
        if not title or title['revision']!=a['revision'] or w['ownership'].get(k)!=s:
            a.update(status='dismissed',closed_turn=t)
            ev('title_appeal_dismissed',s,'The original title or jurisdiction is no longer active.',
               where=k,appeal=a['id'])
            continue
        hardship=sorted(g for g,d in w['society'][s]['cohorts'].items()
                        if d['population']>0 and d['strain']>=RULES['hardship_review_threshold'])
        a.update(status='upheld' if hardship else 'denied',closed_turn=t,qualifying_groups=hardship)
        title['reviewed']=True
        if hardship:
            prior=title['use'];title['use']='mixed'
            ev('title_appeal_upheld',s,'Reviewed hardship restored mixed-use permissions.',
               where=k,appeal=a['id'],title_before=prior,title_after='mixed',qualifying_groups=hardship)
        else:
            ev('title_appeal_denied',s,'No household met the recorded hardship threshold; title remains active.',
               where=k,appeal=a['id'],title_after=title['use'])


def advance(w,out,active,obs,i,ev,fail):
    t=i+1
    for s,local in sorted(out['land_governance'].items()):
        for k in [k for k in local['titles'] if out['ownership'].get(k)!=s]:
            del local['titles'][k]
            ev('title_jurisdiction_ended',s,'Ownership changed; the former local title became inactive.',where=k)
        for key,compact in sorted(list(local['compacts'].items())):
            ends=compact['endpoints']
            cities=sorted(_city(out,s,k) or '' for k in ends)
            if any(out['ownership'].get(k)!=s for k in ends) or cities!=compact['municipalities']:
                del local['compacts'][key]
                ev('municipal_compact_ended',s,'Changed ownership or municipal boundaries ended the compact.',
                   where=ends[0],target_tile=ends[1],compact=key)
        if local['next_election']==t:
            _election(out,s,t,ev)
        _review(out,s,t,ev)
    for s,a in sorted(active.items()):
        kind,target=a['order'],a['target']
        if kind not in ORDERS:continue
        local=out['land_governance'][s]
        if target not in obs[s]['targets'].get(kind,()):
            fail(s,'action was not available in the recorded municipal jurisdiction');continue
        if kind=='nominate_delegate':
            if target not in _qualifying(out,s) or target in local['nominees'] or t>=local['next_election']:
                fail(s,'nominee is already nominated or ineligible');continue
            local['nominees'].append(target);local['nominees'].sort()
            ev('delegate_nominated',s,'Nominated an eligible local household delegate.',
               candidate=target,election_turn=local['next_election'])
        elif kind=='appeal_title':
            current=local['titles'].get(target)
            if (not current or current['use']=='mixed' or current.get('reviewed')
                or out['ownership'].get(target)!=s or any(x['tile']==target and x['status']=='pending'
                                                         for x in local['appeals'].values())):
                fail(s,'local title cannot be appealed again or no longer applies');continue
            oid=f'appeal-{t:03d}-{s}'
            local['appeals'][oid]={'id':oid,'tile':target,'revision':current['revision'],
                                  'status':'pending','filed_turn':t,'reviews_at':t+RULES['appeal_wait_turns'],
                                  'jurisdiction_term':local['term']}
            ev('title_appealed',s,'Filed a household hardship review of the existing land-use title.',
               where=target,appeal=oid,reviews_at=t+RULES['appeal_wait_turns'])
        elif local['leader'] not in _qualifying(out,s):
            fail(s,'an elected and eligible leader must authorize land-use decisions')
        elif kind=='register_title':
            tile,right=target.split('@'); effort=RULES['title_effort']
            if (a['effort']<effort or out['ownership'].get(tile)!=s
                or right not in _asset_rights(out,s,tile)
                or any(x['tile']==tile and x['status']=='pending' for x in local['appeals'].values())):
                fail(s,'title lacks allocated labor, local authority, or compatible existing use');continue
            before=local['titles'].get(tile,{}).get('use','mixed')
            local['titles'][tile]={'tile':tile,'seat':s,'municipality':_city(out,s,tile),'use':right,
                                   'revision':f'title-{t:03d}-{s}','term':local['term'],'reviewed':False}
            ev('title_registered',s,'Registered a land-use title that changes permitted actions.',
               where=tile,title_before=before,title_after=right,delegate=local['leader'],term=local['term'])
        else:
            ends=target.split('@'); cities=sorted(_city(out,s,x) or '' for x in ends)
            if (a['effort']<RULES['compact_effort'] or any(out['ownership'].get(x)!=s for x in ends)
                or not cities[0] or cities[0]==cities[1] or _distance(*ends)!=1):
                fail(s,'authorized compact needs allocated work and two neighboring local municipalities');continue
            local['compacts'][target]={'id':target,'endpoints':ends,'municipalities':cities,
                                       'term':local['term'],'signed_turn':t}
            ev('municipal_compact_signed',s,'Two local municipalities authorized a shared road crossing.',
               where=ends[0],target_tile=ends[1],compact=target,municipalities=cities)
