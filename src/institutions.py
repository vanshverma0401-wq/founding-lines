"""Opt-in fictional local council and public shelter program."""
from __future__ import annotations

from copy import deepcopy
import government_forms

ORDERS = ('council_fund','council_propose','council_enact','council_withdraw')
PROGRAMS = ('open_access','highest_need')
RULES = {
    'contribution_timber': 4, 'treasury_capacity': 24,
    'proposal_wait_turns': 2, 'implementation_window_turns': 3,
    'timber_per_household_group': 2, 'work_per_household_group': 1,
    'added_shelter_per_group': 1, 'strain_threshold': 2,
    'quorum': 'Strict majority of the full local population. Ties do not pass.',
    'open_access': 'All resident household groups are eligible for shelter improvement.',
    'highest_need': 'Only groups tied for highest positive shelter/strain priority are eligible.',
    'delegates': 'Eligible groups support; ineligible groups support if they have no unmet need, otherwise oppose.',
    'feedback': 'A completed improvement increases served household trust; remaining unmet needy groups lose trust.',
}


def initialize(w):
    if 'institutions' in w:
        raise ValueError('Institutions already initialized')
    if 'society' not in w:
        raise ValueError('Institutions require household society')
    w['institutions'] = {s:{'jurisdiction':f'council-{s}', 'public_timber':0,
                            'active':None,'history':[],'legitimacy':0,
                            'trust':{k:0 for k in local['cohorts']}}
                         for s, local in sorted(w['society'].items())}
    return w


def _need(g):
    return int(g['shelter']<=g['population']) + max(0,g.get('strain',0) - RULES['strain_threshold'] + 1)


def _eligibility(groups, program):
    if program == 'open_access':
        return sorted(k for k,g in groups.items() if g['population']>0)
    scores = {k:_need(g) for k,g in groups.items() if g['population']>0}
    peak=max(scores.values(),default=0)
    return sorted(k for k,v in scores.items() if v==peak and peak>0)


def observation(w,s,obs):
    local=w['institutions'][s]
    groups=w['society'][s]['cohorts']
    key=local['jurisdiction']; proposal=local['active']
    eligibility={program:_eligibility(groups,program) for program in PROGRAMS}
    preview={p:{'eligible':ready,'timber':len(ready)*RULES['timber_per_household_group'],
                'effort':len(ready)*RULES['work_per_household_group']}
             for p,ready in eligibility.items()}
    t=obs['turn']
    enact=(proposal and proposal['status']=='approved' and t<=proposal['enact_by']
           and proposal['eligible']==eligibility[proposal['program']]
           and local['public_timber']>=preview[proposal['program']]['timber'])
    targets = {
        'council_fund':[key] if (w['seats'][s]['timber']>=RULES['contribution_timber']
                                and local['public_timber']+RULES['contribution_timber']<=RULES['treasury_capacity']) else [],
        'council_propose':[f'{key}@{p}' for p in PROGRAMS if preview[p]['eligible']] if not proposal else [],
        'council_enact':[proposal['id']] if enact else [],
        'council_withdraw':[proposal['id']] if (proposal and
            ((proposal['status']=='pending' and t<proposal['votes_at']) or (
              proposal['status']=='approved' and t<=proposal['enact_by']))) else [],
    }
    return {**deepcopy(local),'rules':deepcopy(RULES),'eligibility_preview':preview},targets


def _close(local, status, turn):
    item=local['active']
    item.update(status=status,closed_turn=turn)
    local['history'].append(item)
    local['active']=None


def _due(out,s,turn,ev):
    local=out['institutions'][s]
    item=local['active']
    if not item:return
    if item['status']=='approved' and turn>item['enact_by']:
        ev('council_expired',s,'Approved shelter rule expired without spending.',
           jurisdiction=local['jurisdiction'],proposal=item['id'])
        _close(local,'expired',turn)
    if item['status']=='pending' and turn==item['votes_at']:
        groups=out['society'][s]['cohorts']
        eligible=_eligibility(groups,item['program'])
        votes=[]
        authored='government_forms' in out
        form=government_forms.mode(out,s,turn)
        weight=government_forms.weights(groups,form)
        for k,g in sorted(groups.items()):
            n=g['population']
            if n<1:continue
            reason=('eligibility' if k in eligible else
                    'excluded_needy' if _need(g)>0 else 'supports_other_households')
            row={'cohort':k,'resident_weight':n,'eligible':k in eligible,'need':_need(g),
                 'vote':'no' if reason=='excluded_needy' else 'yes','reason':reason}
            if authored:row['representation_weight']=weight[k]
            votes.append(row)
        total=sum(v['resident_weight'] for v in votes)
        yes=sum(v['resident_weight'] for v in votes if v['vote']=='yes')
        weight_total=sum(weight.values())
        weight_yes=sum(weight[v['cohort']] for v in votes if v['vote']=='yes')
        approve=bool(eligible and weight_yes*2>weight_total)
        item.update(voted_turn=turn,votes=votes,eligible=eligible,residents=total,support=yes)
        details={}
        if authored:
            details={'representation_form':form,'vote_total_weight':weight_total,'supporting_weight':weight_yes}
            item.update(details)
        ev('council_vote',s,'Council approved the shelter rule.' if approve else 'Council rejected the shelter rule.',
           jurisdiction=local['jurisdiction'],proposal=item['id'],passed=approve,detail=deepcopy(votes),**details)
        if approve:
            item.update(status='approved',enact_by=turn+RULES['implementation_window_turns'])
        else:
            _close(local,'rejected',turn)


def advance(w,out,active,obs,i,ev,fail):
    """Advance ballots and execute only the governor's explicit local decision."""
    turn=i+1
    for s in sorted(out['institutions']):
        _due(out,s,turn,ev)
    for s,a in sorted(active.items()):
        order,target=a['order'],a['target']
        if order not in ORDERS:continue
        local=out['institutions'][s]; jurisdiction=local['jurisdiction']
        groups=out['society'][s]['cohorts']; stock=out['seats'][s]
        if target not in obs[s]['targets'].get(order,[]):
            fail(s,'action not available in this recorded local jurisdiction');continue
        if order=='council_fund':
            q=RULES['contribution_timber']
            if stock['timber']<q or local['public_timber']+q>RULES['treasury_capacity']:
                fail(s,'private timber or public budget limit prevents contribution');continue
            stock['timber']-=q;local['public_timber']+=q
            ev('council_funded',s,'Transferred private timber into the local public budget.',
               jurisdiction=jurisdiction,deltas={'timber':-q,'council_timber':q})
        elif order=='council_propose':
            p=target.split('@')[-1]
            if local['active'] or p not in PROGRAMS or not _eligibility(groups,p):
                fail(s,'council docket or program eligibility changed');continue
            proposal={'id':f'{jurisdiction}-{turn:03d}','jurisdiction':jurisdiction,'program':p,
                      'status':'pending','proposed_turn':turn,'votes_at':turn+RULES['proposal_wait_turns']}
            local['active']=proposal
            ev('council_proposed',s,'Proposed a local shelter eligibility rule; nothing was spent.',
               jurisdiction=jurisdiction,proposal=proposal['id'],program=p,votes_at=proposal['votes_at'])
        elif order=='council_withdraw':
            item=local['active']
            if not item or item['id']!=target:
                fail(s,'proposal already closed');continue
            ev('council_withdrawn',s,'Governor withdrew the local docket item without spending.',
               jurisdiction=jurisdiction,proposal=target)
            _close(local,'withdrawn',turn)
        else:
            item=local['active']
            if not item or item['id']!=target or item['status']!='approved':
                fail(s,'the council did not approve this item');continue
            eligible=_eligibility(groups,item['program'])
            if not eligible or eligible!=item['eligible']:
                fail(s,'household eligibility changed since ballot; begin a new proposal');continue
            q=len(eligible)*RULES['timber_per_household_group']
            effort=len(eligible)*RULES['work_per_household_group']
            if a['effort']<effort or local['public_timber']<q:
                fail(s,'insufficient allocated effort or local public budget');continue
            local['public_timber']-=q
            trust=local['trust']; legitimacy=local['legitimacy']; records=[]
            for k,g in sorted(groups.items()):
                old=trust.get(k,0)
                before=g['shelter']; need=_need(g)
                if k in eligible:
                    g['shelter']+=RULES['added_shelter_per_group']
                    trust[k]=min(5,old+1)
                elif need and g['population']>0:
                    trust[k]=max(-5,old-1)
                records.append({'cohort':k,'eligible':k in eligible,'need_before':need,
                                'shelter_before':before,'shelter_after':g['shelter'],
                                'trust_before':old,'trust_after':trust.get(k,0)})
            increase=len(eligible)*RULES['added_shelter_per_group']
            stock['shelter']+=increase
            stock['open_lodging']=max(0,stock['shelter']-stock['population']-stock.get('lodging_used',0))
            local['legitimacy']=sum(trust.values())
            ev('council_program_delivered',s,'Spent public timber on approved household shelter improvements.',
               jurisdiction=jurisdiction,proposal=target,households=records,legitimacy_before=legitimacy,
               legitimacy_after=local['legitimacy'],deltas={'council_timber':-q,'shelter':increase})
            item.update(delivered=records,public_timber_spent=q,shelter_added=increase)
            _close(local,'implemented',turn)
