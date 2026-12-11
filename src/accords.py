"""Optional fictional multilateral cooperation and civic repair accounts."""
from itertools import combinations
from copy import deepcopy

ORDERS=('propose_accord','ratify_accord','pooled_contribution','petition_review','review_petition')
RULES={'invite_window':3,'pledge':2,'target_pool':6,'petition_window':3,'service_bonus':1}
PROMPT=("Invite two known peers to a shared food project, using a listed pair of seats. "
        "Both must ratify the accord. Members can transfer two private food at a time into the ring-fenced pool. "
        "Once it reaches six, the shared institution adds one food to each member's future farm seasons. "
        "A member can petition for a two-food relief release; a nonrequesting member can approve it from the pool "
        "by petition ID. Membership data and petitions are only visible to the recorded members.")


def initialize(w):
    w['accords']={'projects':{},'petitions':{}}


def observation(w,o,s,i):
    now=i+1
    state=w['accords']
    projects={k:deepcopy(p) for k,p in state['projects'].items() if s in p['members']}
    petitions={k:deepcopy(j) for k,j in state['petitions'].items() if j['project'] in projects}
    active={k for k,v in projects.items() if v['status']=='active'}
    existing={tuple(v['members']) for v in projects.values() if v['status'] in ('proposed','active')}
    o['accords']={'projects':projects,'petitions':petitions,'rules':deepcopy(RULES)}
    o['targets'].update(
        propose_accord=[f'{a}@{b}' for a,b in combinations(sorted(o['contacts']),2)
                        if tuple(sorted((a,b,s))) not in existing],
        ratify_accord=[k for k,v in projects.items() if v['status']=='proposed' and
                       s not in v['ratified'] and now<=v['invite_until']],
        pooled_contribution=sorted(active),
        petition_review=sorted(k for k in active if not any(j['project']==k and j['requester']==s
                           and j['status']=='pending' for j in petitions.values())),
        review_petition=[k for k,j in petitions.items() if j['status']=='pending' and
                         j['requester']!=s and j['review_until']>=now and projects[j['project']]['pool']>=RULES['pledge']])
    return o


def production_bonus(w,s):
    return min(2,sum(s in p['members'] and p['status']=='active' and p['built_turn'] is not None
                     for p in w['accords']['projects'].values()))


def advance(w,out,active,obs,i,ev,fail):
    now=i+1;d=out['accords'];old=w['accords']
    proposals={};rat={};pays={};reviews={}
    def emit(k,s,txt,project,**kw):
        ev(k,s,txt,private_to=project['members'],accord=project['id'],**kw)
    for s,a in sorted(active.items()):
        kind,k=a['order'],a['target']
        if kind not in ORDERS:continue
        if k not in obs[s]['targets'][kind]:
            fail(s,'target is not available from the member observation');continue
        if kind=='propose_accord':
            members=tuple(sorted((s,*k.split('@'))))
            proposals.setdefault(members,[]).append(s)
        elif kind=='ratify_accord':rat.setdefault(k,[]).append(s)
        elif kind=='pooled_contribution':pays.setdefault(k,[]).append(s)
        elif kind=='review_petition':reviews.setdefault(k,[]).append(s)
        elif kind=='petition_review':
            nid=f'petition-{now:03d}-{s}'
            d['petitions'][nid]={'id':nid,'project':k,'requester':s,'status':'pending',
                                 'request_turn':now,'review_until':now+RULES['petition_window']}
            emit('accord_petitioned',s,'Petitioned for accountable relief from pooled contributions.',d['projects'][k],petition=nid)
    for members,sponsors in sorted(proposals.items()):
        aid=f"accord-{now:03d}-"+''.join(members)
        p={'id':aid,'members':list(members),'status':'proposed','invite_until':now+RULES['invite_window'],
           'ratified':sorted(sponsors),'pool':0,'paid':0,'built_turn':None}
        d['projects'][aid]=p
        for s in sponsors:
            emit('accord_proposed',s,'Proposed a shared fictional food institution to two recorded peers.',p)
    for k,p in sorted(old['projects'].items()):
        q=d['projects'][k]
        if p['status']=='proposed':
            q['ratified']=sorted(set(p['ratified'])|set(rat.get(k,[])))
            for s in rat.get(k,[]):emit('accord_ratified',s,'Ratified the member agreement.',p)
            if q['ratified']==p['members']:
                q.update(status='active',ratified_turn=now)
                emit('accord_activated',q['ratified'][0],'Every invited partner ratified.',p)
            elif now>=p['invite_until']:
                q.update(status='expired')
                emit('accord_expired',p['ratified'][0],'The invitation period ended before all partners ratified.',p)
        if p['status']!='active':continue
        for s in pays.get(k,[]):
            f=RULES['pledge'];seat=out['seats'][s]
            if seat['food']<f:
                fail(s,'insufficient private food for the pledged pool');continue
            seat['food']-=f;q['pool']+=f;q['paid']+=f
            emit('accord_contributed',s,'Transferred private food into the member pool.',p,deltas={'food':-f},pool_delta=f)
        if p['built_turn'] is None and q['pool']>=RULES['target_pool']:
            f=RULES['target_pool'];q['pool']-=f;q['built_turn']=now
            emit('accord_project_committed',p['members'][0],'The jointly funded institution opened; farm support starts next season.',p,
                 pool_delta=-f)
    # All petitions compete against the reserved pool. Equal-turn oversubscription
    # rejects all affected petitions rather than awarding the lowest ID priority.
    by_project={}
    for k,js in reviews.items():
        if js:by_project.setdefault(old['petitions'][k]['project'],[]).append(k)
    for aid,ids in sorted(by_project.items()):
        p=d['projects'][aid];size=len(ids)*RULES['pledge']
        if size>p['pool']:
            for jid in ids:
                for s in reviews[jid]:fail(s,'same-turn petitions exceeded the shared reserve')
            continue
        for jid in sorted(ids):
            j=d['petitions'][jid];f=RULES['pledge'];s=j['requester']
            p['pool']-=f;out['seats'][s]['food']+=f
            j.update(status='granted',reviewed_turn=now,reviewers=sorted(reviews[jid]))
            emit('accord_relief_granted',s,'A nonrequesting member approved the reserve release.',p,
                 petition=jid,deltas={'food':f},pool_delta=-f,reviewers=j['reviewers'])
    for k,old_j in sorted(old['petitions'].items()):
        j=d['petitions'][k]
        if j['status']=='pending' and old_j['review_until']<=now:
            j.update(status='expired')
            p=d['projects'][j['project']]
            emit('accord_petition_expired',j['requester'],'Relief review expired without approval.',p,petition=k)
