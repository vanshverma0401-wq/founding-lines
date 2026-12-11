"""Private, voluntary cross-charter grants between two existing town works ledgers."""
from copy import deepcopy
from civic_appeal import _authority
import town_services

ORDERS=('request_works_compact','grant_works_compact','decline_works_compact')
RULES={'timber':4,'offer_turns':3}
PROMPT=("A lawfully elected delegate can ask a known peer for a four-timber public works grant for "
        "an inhabited home-charter town. The peer can independently select its own town and grant only "
        "unreserved local cash. No private or project escrow stocks are used. Either party can refuse "
        "before a grant commits. The original elected mandates and named towns must still be current; "
        "succession does not carry an old mandate forward. A new authority may file a fresh request.")


def initialize(w):
    w['town_budget_compacts']={'requests':{}}


def _known(w,s,o):
    return [p for p in sorted(o['contacts']) if p!=s and _authority(w,p,o['turn'])]


def _live(w,q,now):
    return (all(_authority(w,p,now)==q['mandates'][p] for p in q['parties'])
            and q['target'] in town_services._towns(w,q['recipient']))


def observe(w,s,o):
    now=o['turn'];registry=w['town_budget_compacts']['requests']
    cases={k:deepcopy(q) for k,q in sorted(registry.items()) if s in q['parties']}
    o['town_budget_compacts']={'rules':deepcopy(RULES),'requests':cases}
    t=o['targets'];t.update({k:[] for k in ORDERS})
    if not _authority(w,s,now):return o
    sites=town_services._towns(w,s)
    open_cases=[q for q in cases.values() if q['status']=='open' and now<=q['expires'] and _live(w,q,now)]
    blocks={(q['target'],q['donor']) for q in open_cases if q['recipient']==s}
    t['request_works_compact']=[f'{site}@{peer}' for site in sites for peer in _known(w,s,o)
                                  if (site,peer) not in blocks]
    t['decline_works_compact']=[q['id'] for q in open_cases]
    t['grant_works_compact']=[f"{q['id']}@{site}" for q in open_cases if q['donor']==s for site in sites]
    return o


def advance(w,out,active,obs,i,ev):
    now=i+1;rows=out['town_budget_compacts']['requests']
    def issue(kind,s,msg,q,**kw):
        ev(kind,s,msg,compact=q['id'],private_to=q['parties'],**kw)
    def deny(s):
        ev('works_compact_deferred',s,'The requested decision lacks current authority or lawful local funds.',
           private_to=[s],deltas={})
    for q in rows.values():
        if q['status']!='open':continue
        if not _live(out,q,now):
            q.update(status='superseded',closed=now)
            issue('works_compact_superseded',q['recipient'],'A changed mandate or municipality closed the unpaid request.',
                  q,deltas={})
        elif now>q['expires']:
            q.update(status='expired',closed=now)
            issue('works_compact_expired',q['recipient'],'The dated request expired without transferring funds.',q,deltas={})
    granting=[]
    for s,a in sorted(active.items()):
        order,k=a['order'],a['target']
        if order not in ORDERS:continue
        mine=_authority(out,s,now)
        if k not in obs[s]['targets'].get(order,[]) or not mine:
            deny(s);continue
        qid,_,arg=k.partition('@')
        if order=='request_works_compact':
            donor=arg;site=qid;theirs=_authority(out,donor,now)
            if not theirs or site not in town_services._towns(out,s):
                deny(s);continue
            qid=f'compact-{now:03d}-{s}'
            q={'id':qid,'parties':sorted((s,donor)),'recipient':s,'donor':donor,'target':site,'status':'open',
               'mandates':{s:mine,donor:theirs},'opened':now,'expires':now+RULES['offer_turns']}
            rows[qid]=q
            issue('works_compact_requested',s,'Recorded an addressed grant request; no funds are pledged.',q,deltas={})
        else:
            q=rows[qid]
            if q['status']!='open' or s not in q['parties']:
                deny(s);continue
            if order=='decline_works_compact':
                q.update(status='declined',closed=now)
                issue('works_compact_declined',s,'Rejected the transfer without spending other accounts.',q,deltas={})
            else:granting.append((s,q,arg))
    for s,q,site in granting:
        if q['status']!='open' or q['donor']!=s or not _live(out,q,now):
            deny(s);continue
        moved=town_services.grant_between_towns(out,s,site,q['recipient'],q['target'],RULES['timber'])
        if not moved:
            deny(s);continue
        q.update(status='paid',closed=now,donor_town=site,paid=moved)
        issue('works_compact_paid',s,'Transferred only unreserved donor-town timber into the receiving town.',
              q,donor_town=site,receiving_town=q['target'],
              transfers={site:{'town_budget':-moved},q['target']:{'town_budget':moved}},deltas={})
