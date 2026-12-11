"""Optional, local constitutional referendums with actual alternative ballot weights."""
from copy import deepcopy

ORDERS=('propose_civic_form','withdraw_civic_form')
FORMS=('resident_weighted','equal_wards')
RULES={'notice_turns':2,'trusted_delegate_threshold':2,
       'ratification':'Current representation, strict majority. A cohort supports if its share is preserved or its trust is at least two.',
       'effective':'A ratified form changes subsequent civic programs and delegate elections starting next turn.'}
PROMPT=("An elected local governor may schedule an amendment choosing separate resident-weighted or equal-ward "
        "representation. The current charter governs the vote after two turns' notice. Cohorts use their "
        "recorded representation share and civic trust; strict majority required. An adopted amendment takes "
        "effect only next turn and changes both shelter program and delegate election weights. No other seat "
        "can propose an amendment for your local charter.")


def initialize(w):
    w['government_forms']={s:{'current':'resident_weighted','amendment':None,'history':[]}
                           for s in sorted(w['seats'])}
    return w


def mode(w,s,turn):
    local=w.get('government_forms',{}).get(s)
    if not local:return 'resident_weighted'
    agenda=local['amendment']
    if agenda and agenda['status']=='ratified' and turn>=agenda['effective_turn']:
        return agenda['form']
    return local['current']


def weights(groups,form):
    return {s:(q['population'] if form=='resident_weighted' else 1)
            for s,q in sorted(groups.items()) if q['population']>0}


def _authorized(w,s,turn):
    town=w['land_governance'][s]; leader=town['leader']
    if not leader or turn>=town['next_election']:return False
    district=w['society'][s]['cohorts'].get(leader)
    trust=w['institutions'][s]['trust'].get(leader,0)
    return bool(district and district['population']>=2 and trust>=-2)


def observation(w,s,obs):
    local=w['government_forms'][s];turn=obs['turn'];p=local['amendment'];form=mode(w,s,turn)
    menus=obs['targets']
    active=_authorized(w,s,turn)
    menus['propose_civic_form']=[x for x in FORMS if x!=form] if active and not p else []
    menus['withdraw_civic_form']=[p['id']] if active and p and p['status']=='scheduled' and turn<p['vote_turn'] else []
    groups=w['society'][s]['cohorts']
    obs['government_forms']={**deepcopy(local),'active_form':form,'current_weights':weights(groups,form),
                            'form_weights':{k:weights(groups,k) for k in FORMS},'rules':deepcopy(RULES)}
    return obs


def _decide(w,s,p,now):
    groups=w['society'][s]['cohorts']; trust=w['institutions'][s]['trust']
    current=mode(w,s,now); old=weights(groups,current); proposed=weights(groups,p['form'])
    prior=sum(old.values()); after=sum(proposed.values())
    voters=[]
    for k,n in old.items():
        balance=proposed[k]*prior>=n*after
        support=balance or trust.get(k,0)>=RULES['trusted_delegate_threshold']
        voters.append({'cohort':k,'supports':support,'current_weight':n,'proposed_weight':proposed[k],
                       'population':groups[k]['population'],'reason':'share_preserved' if balance else (
                        'earned_civic_trust' if support else 'representation_share_reduced')})
    yes=sum(v['current_weight'] for v in voters if v['supports'])
    return {'mode':current,'votes':voters,'total_weight':prior,'supporting_weight':yes,
            'passed':bool(prior and yes*2>prior)}


def advance(w,out,active,obs,i,ev):
    now=i+1; local_all=out['government_forms']
    for s,local in sorted(local_all.items()):
        p=local['amendment']
        if not p:continue
        if p['status']=='ratified' and p['effective_turn']<=now:
            old=local['current'];local['current']=p['form'];p.update(status='enacted',closed_turn=now)
            local['history'].append(p);local['amendment']=None
            ev('government_form_enacted',s,'New civic ballot weights now apply.',private_to=[s],
               prior_form=old,form=p['form'],amendment=p['id'],deltas={})
        elif p['status']=='scheduled' and p['vote_turn']==now:
            ballot=_decide(out,s,p,now);p['ballot']=ballot
            ev('government_form_vote',s,'The current charter determined the amendment ballot.',
               private_to=[s],amendment=p['id'],ballot=deepcopy(ballot),deltas={})
            if ballot['passed']:p.update(status='ratified',effective_turn=now+1)
            else:
                p.update(status='rejected',closed_turn=now)
                local['history'].append(p); local['amendment']=None
    for s,a in sorted(active.items()):
        order,k=a['order'],a['target']
        if order not in ORDERS:continue
        local=local_all[s]
        if k not in obs[s]['targets'].get(order,[]) or not _authorized(out,s,now):
            ev('government_form_deferred',s,'The local elected mandate or recorded amendment target is unavailable.',
               private_to=[s],order=order,deltas={});continue
        if order=='propose_civic_form':
            if local['amendment'] or k not in FORMS or k==local['current']:
                ev('government_form_deferred',s,'The docket is occupied or the form is not a change.',
                   private_to=[s],order=order,deltas={});continue
            p={'id':f'form-{now:03d}-{s}','form':k,'status':'scheduled','proposed_turn':now,
               'vote_turn':now+RULES['notice_turns']}
            local['amendment']=p
            ev('government_form_proposed',s,'Scheduled a household amendment ballot.',private_to=[s],
               form=k,amendment=p['id'],vote_turn=p['vote_turn'],deltas={})
        else:
            p=local['amendment']
            if not p or p['id']!=k or p['status']!='scheduled':continue
            p.update(status='withdrawn',closed_turn=now)
            local['history'].append(p);local['amendment']=None
            ev('government_form_withdrawn',s,'Withdrawn before the scheduled vote.',
               private_to=[s],amendment=k,deltas={})
