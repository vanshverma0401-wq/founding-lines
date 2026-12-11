"""Optional household civilian service rights across a fictional board jurisdiction."""
from copy import deepcopy

ORDERS=('register_service_client','authorize_service_pass','deliver_service_grant','leave_service_register')
RULES={'register_effort':1,'grant_effort':1,'grant_timber':2,'shelter_gain':1,'repeat_window':4}
PROMPT=("A household can register itself at its governor's operating civic outpost. If board control changes, "
        "the controller and effective civic administrator may differ, and old passes stop. A new effective "
        "administrator may authorize registered other-charter households after bilateral recovery peace. "
        "An eligible grant costs one effort and two timber from the serving administrator and funds one "
        "real shelter place in the recipient's own household ledger. No person migrates or is removed by a grant. "
        "Households may withdraw their own registration. Private client records stay between participating charters.")


def initialize(w):
    w['service_continuity']={'clients':{},'grants':[]}
    return w


def _served(site):
    return bool(site['administration'] and site['status'] in ('served','reopened'))


def _pact(w,a,b,now):
    if a==b:return True
    p=w['recovery']['pacts'].get('pact-'+''.join(sorted((a,b))),{})
    return bool(p.get('ratified_turn') and p['ratified_turn']<=now and sorted(p['confirmed'])==sorted((a,b)))


def _legal(w,c,site,now):
    admin=site['administration']
    # A pass authorizes only the current effective administration and board term.
    if (not _served(site) or c['status']!='registered' or
        not w['society'][c['seat']]['cohorts'].get(c['household'],{}).get('population')):
        return False
    if admin==c['seat']:return True
    return c.get('pass')=={'admin':admin,'term':site['since']} and _pact(w,admin,c['seat'],now)


def observation(w,s,obs):
    book=w['service_continuity'];sites=w['recovery']['sites'];now=obs['turn']
    private={key:deepcopy(c) for key,c in sorted(book['clients'].items())
             if s==c['seat'] or s in (sites[c['site']]['owner'],sites[c['site']]['administration'])
             and c['status']=='registered'}
    for key,c in private.items():
        site=sites[c['site']]
        c['effective_administrator']=site['administration']
        c['current_controller']=site['owner']
        c['access_available']=_legal(w,c,site,now)
    register=[f'{key}@{g}' for key,q in sorted(sites.items()) if _served(q) and q['owner']==s and q['administration']==s
              for g,o in sorted(w['society'][s]['cohorts'].items()) if o['population']>0 and
              (f'{key}@{g}' not in book['clients'] or book['clients'][f'{key}@{g}']['status']=='withdrawn')]
    allow=[key for key,c in private.items() if s==c['effective_administrator']!=c['seat']
           and c['status']=='registered' and _served(sites[c['site']]) and _pact(w,s,c['seat'],now)
           and not c['access_available']]
    grant=[key for key,c in private.items() if c['access_available'] and c['effective_administrator']==s
           and now>=c['next_grant_turn']]
    leave=[key for key,c in private.items() if c['seat']==s and c['status']=='registered']
    obs['service_continuity']={'clients':private,'recent_grants':[deepcopy(g) for g in book['grants']
                           if s in (g['admin'],g['recipient'])][-8:],'rules':deepcopy(RULES)}
    obs['targets'].update(register_service_client=register,authorize_service_pass=allow,
                          deliver_service_grant=grant,leave_service_register=leave)
    return obs


def advance(w,out,active,obs,i,ev):
    now=i+1; book=out['service_continuity']; sites=out['recovery']['sites']
    for key,p in sorted(book['clients'].items()):
        site=sites[p['site']]
        if p.get('pass') and p['pass']!={'admin':site['administration'],'term':site['since']}:
            prior=p['pass']['admin'];p['pass']=None
            ev('service_pass_lapsed',p['seat'],'The prior permission ended with changed civic administration.',
               where=p['site'],private_to=sorted({p['seat'],prior}),client=key,deltas={})
    # Withdrawal is decisive before this turn's administrative approvals or grants.
    for s,a in sorted(active.items(),key=lambda x:(x[1]['order']!='leave_service_register',x[0])):
        kind,target=a['order'],a['target']
        if kind not in ORDERS:continue
        def fail(msg):
            ev('service_continuity_deferred',s,msg,private_to=[s],order=kind,reason=msg,deltas={})
        if target not in obs[s]['targets'].get(kind,[]):
            fail('This service action was not available in the recorded local rights.');continue
        if kind=='register_service_client':
            tile,g=target.split('@');p=sites.get(tile)
            if not p or not _served(p) or p['owner']!=s or p['administration']!=s or a['effort']<RULES['register_effort']:
                fail('Registration requires operating local services and allocated effort.');continue
            previous=book['clients'].get(target,{})
            book['clients'][target]={'id':target,'seat':s,'household':g,'site':tile,'status':'registered',
                'registered_turn':now,'next_grant_turn':max(now+1,previous.get('next_grant_turn',0)),'pass':None}
            ev('service_client_registered',s,'An existing household registered for local civic services.',
               where=tile,private_to=[s],client=target,household=g,deltas={})
            continue
        c=book['clients'].get(target)
        if not c or c['status']!='registered':
            fail('The recipient household withdrew or its record is not active.');continue
        site=sites[c['site']];recipient=c['seat']; household=c['household']
        if kind=='leave_service_register':
            if recipient!=s:fail('Only the registered household charter may withdraw.');continue
            c.update(status='withdrawn',withdrawn_turn=now,**{'pass':None})
            ev('service_client_withdrawn',s,'The household withdrew its request and ended all access.',
               where=c['site'],private_to=sorted({s,site['owner']}),client=target,deltas={})
        elif kind=='authorize_service_pass':
            if not _served(site) or site['administration']!=s or not _pact(out,s,recipient,now):
                fail('No effective administering mandate and ratified bilateral service arrangement.');continue
            c['pass']={'admin':s,'term':site['since']}
            ev('service_pass_authorized',s,'The effective administrator authorized current-term cross-charter access.',
               where=c['site'],peer=recipient,private_to=sorted({s,recipient}),client=target,deltas={})
        else:
            source=out['seats'][s]; cost=RULES['grant_timber']; gain=RULES['shelter_gain']
            if (site['administration']!=s or not _legal(out,c,site,now) or now<c['next_grant_turn']
                or source['timber']<cost or a['effort']<RULES['grant_effort']):
                fail('A current pass, effective administration, allocated work and timber are required.');continue
            source['timber']-=cost
            town=out['seats'][recipient]; group=out['society'][recipient]['cohorts'][household]
            group['shelter']+=gain; town['shelter']+=gain
            town['open_lodging']=max(0,town['shelter']-town['population']-town.get('lodging_used',0))
            c['next_grant_turn']=now+RULES['repeat_window']
            receipt={'turn':now,'site':c['site'],'client':target,'admin':s,'recipient':recipient,
                     'household':household,'timber_paid':cost,'shelter_added':gain,'term':site['since']}
            book['grants'].append(receipt)
            ev('service_grant_delivered',s,'The current administrator funded actual household shelter.',
               where=c['site'],peer=recipient if s!=recipient else None,private_to=sorted({s,recipient}),
               client=target,receipt=deepcopy(receipt),
               deltas={'timber':-cost},
               **({} if 'service_works' in out else {'transfers':{
                   s:{'timber':-cost},recipient:{**({'timber':-cost} if s==recipient else {}),'shelter':gain}}}))
            if 'service_works' in out:
                ev('service_grant_shelter_added',recipient,'Credited the registered household with real shelter.',
                   where=c['site'],client=target,household=household,
                   private_to=sorted({s,recipient}),deltas={'shelter':gain})
