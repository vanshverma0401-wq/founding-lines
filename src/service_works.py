"""Opt-in paid household shelter works under a dated civilian service charter."""
from copy import deepcopy

from service_continuity import _legal

ORDERS=('book_service_works','work_service_works','cancel_service_works')
COSTS={'book_service_works':(1,4),'work_service_works':(2,0),'cancel_service_works':(0,0)}
RULES={'reservation':4,'stage_timber':2,'steps':2,'shelter_gain':2,'repeat_window':4}
PROMPT=("At an operating service board you may reserve four timber and one effort for two real shelter places "
        "instead of the instant single-place grant. Spend two later orders at two effort each; each spends "
        "two reserved timber. Current administration, registered household and access must survive to completion. "
        "A charter control change, withdrawal or cancellation closes the project and returns only unspent "
        "timber to the original funding seat. Already spent work and old access cannot transfer.")


def initialize(w):
    w['service_works']={'active':{},'history':[]}


def _access(w,client_id,now):
    client=w['service_continuity']['clients'].get(client_id)
    if not client:return None,None
    site=w['recovery']['sites'][client['site']]
    return client,site


def _invalidate(w,q,now):
    c,site=_access(w,q['client'],now)
    if site is None or site['administration']!=q['admin'] or site['since']!=q['term']:
        return 'charter_interrupted'
    if not _legal(w,c,site,now):
        return 'consent_or_access_ended'
    return None


def observation(w,s,obs):
    local=w['service_works'];active=local['active'];now=obs['turn']
    booked={q['client'] for q in active.values()}
    grants=obs['targets']['deliver_service_grant']
    book=[k for k in grants if k not in booked]
    obs['targets']['deliver_service_grant']=book
    own={k:deepcopy(q) for k,q in sorted(active.items()) if s in (q['admin'],q['recipient'])}
    history=[deepcopy(q) for q in local['history'] if s in (q['admin'],q['recipient'])][-8:]
    obs['service_works']={'active':own,'recent_history':history,'rules':deepcopy(RULES)}
    obs['targets'].update(book_service_works=book.copy(),
                          work_service_works=[k for k,q in own.items() if q['admin']==s and not _invalidate(w,q,now)],
                          cancel_service_works=[k for k,q in own.items() if q['admin']==s])
    return obs


def _emit(ev,kind,q,**kw):
    ev(kind,q['admin'],kind.replace('_',' ').capitalize()+'.',where=q['site'],client=q['client'],
       works=q['id'],private_to=sorted({q['admin'],q['recipient']}),**kw)


def _close(out,q,now,reason,ev):
    local=out['service_works']; refund=q['escrow']
    q.update(status='closed',closed=now,reason=reason,escrow=0,refund=refund)
    local['active'].pop(q['id']);local['history'].append(q)
    out['seats'][q['admin']]['timber']+=refund
    assert q['spent']+refund==RULES['reservation']
    _emit(ev,'service_works_closed',q,reason=reason,refund=refund,deltas={'timber':refund,'service_escrow':-refund})


def advance(w,out,active,obs,i,ev):
    now=i+1;local=out['service_works']
    for _,q in sorted(local['active'].copy().items()):
        why=_invalidate(out,q,now)
        if why:_close(out,q,now,why,ev)
    for s,a in sorted(active.items()):
        op,key=a['order'],a['target']
        if op not in ORDERS:continue
        def fail(reason):
            ev('service_works_deferred',s,'Civilian works could not proceed.',order=op,reason=reason,
               private_to=[s],deltas={})
        if key not in obs[s]['targets'][op]:
            fail('target_unavailable');continue
        if op=='book_service_works':
            c,site=_access(out,key,now);price=RULES['reservation']; stock=out['seats'][s]
            if (not c or site['administration']!=s or not _legal(out,c,site,now)
                or now<c['next_grant_turn'] or any(x['client']==key for x in local['active'].values())):
                fail('current_access_required');continue
            if a['effort']<COSTS[op][0] or stock['timber']<price:
                fail('unfunded_work_or_reservation');continue
            stock['timber']-=price; ident=f'service-works-{s}-{now:03d}'
            q={'id':ident,'client':key,'site':c['site'],'admin':s,'recipient':c['seat'],'term':site['since'],
               'started':now,'finished_steps':0,'escrow':price,'spent':0,'status':'active'}
            local['active'][ident]=q
            _emit(ev,'service_works_booked',q,deltas={'timber':-price,'service_escrow':price})
            continue
        q=local['active'].get(key)
        if not q or q['admin']!=s:
            fail('commitment_closed_before_work');continue
        if op=='cancel_service_works':
            _close(out,q,now,'administrator_cancelled',ev);continue
        price=RULES['stage_timber']
        if a['effort']<COSTS[op][0] or q['started']>=now or q['escrow']<price:
            fail('later_funded_work_required');continue
        q['escrow']-=price;q['spent']+=price;q['finished_steps']+=1
        _emit(ev,'service_works_progress',q,step=q['finished_steps'],
              deltas={'service_escrow':-price,'service_spent':price})
        if q['finished_steps']<RULES['steps']:continue
        client,_=_access(out,q['client'],now); recipient=q['recipient'];gain=RULES['shelter_gain']
        seat=out['seats'][recipient];house=out['society'][recipient]['cohorts'][client['household']]
        seat['shelter']+=gain;house['shelter']+=gain
        seat['open_lodging']=max(0,seat['shelter']-seat['population']-seat.get('lodging_used',0))
        client['next_grant_turn']=now+RULES['repeat_window']
        assert q['escrow']==0 and q['spent']==RULES['reservation']
        q.update(status='completed',closed=now)
        local['active'].pop(key);local['history'].append(q)
        _emit(ev,'service_works_completed',q,deltas={},shelter=gain)
        ev('service_works_shelter_added',recipient,'Credited the registered household with real shelter.',
           where=q['site'],client=q['client'],works=q['id'],household=client['household'],
           private_to=sorted({q['admin'],recipient}),deltas={'shelter':gain})
