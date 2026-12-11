"""Optional local institutions; active era and real inhabited sites open choices."""
from copy import deepcopy

ORDERS=('charter_network_site','maintain_network_site','teach_local_archive','deposit_local_relief')
COSTS={'charter_network_site':(2,3),'maintain_network_site':(1,1),
       'teach_local_archive':(2,0),'deposit_local_relief':(1,0)}
RULES={'service_turns':5,'public_food_deposit':3,'local_capacity':2,'education_grant':2}
PROMPT=('Networked polities can pay to charter a real inhabited outpost as a Reading Room or Provisions Club. '
        'Both cost 2 effort and 3 timber. Local teaching needs an active Reading Room, fed residents and a known archive. '
        'The historical edition is retained; each one teaches once per town. A Provisions Club sends three private food '
        'to the ordinary local public reserve, where its dated reserve policy governs use. Institutions lapse automatically '
        'after five turns without one effort and one timber maintenance; archived knowledge and donated food are not erased.')


def initialize(w):
    w['civic_network']={'charters':{},'lessons':{},'transfers':[]}
    return w


def sites(w,s):
    return {k:q for k,q in w['settlement_development']['colonies'].items() if q['seat']==s and
            q['population']>0 and w['ownership'].get(q['tile'])==s}


def archives(w,s):
    return {**w['culture']['local'][s]['archives'],
            **{k:v['copy'] for k,v in w['culture']['local'][s]['studied'].items()}}


def operational(project,turn):
    return project['active'] and project['until']>=turn


def observation(w,s,obs):
    book=w['civic_network'];turn=obs['turn'];known=sites(w,s)
    own={k:deepcopy(q) for k,q in sorted(book['charters'].items()) if q['seat']==s}
    choices=[];schools=[];relief=[]
    net=w['generations'][s]['era']=='networked'
    if net and len(own)<RULES['local_capacity']:
        choices=[k+'@'+x for k in sorted(known) if k not in own for x in ('provisions_club','reading_room')]
    for key,p in own.items():
        if key not in known or not operational(p,turn):continue
        site=known[key]
        if p['kind']=='reading_room' and site.get('meals_served',0):
            schools.extend(key+'@'+a for a in sorted(archives(w,s)) if key+'@'+a not in book['lessons'])
        if p['kind']=='provisions_club':
            relief.append(key)
    obs['targets'].update(charter_network_site=choices,maintain_network_site=sorted(set(own)&set(known)),
                          teach_local_archive=schools,deposit_local_relief=relief)
    obs['civic_network']={'charters':own,'rules':deepcopy(RULES),'prerequisite_era':'networked',
        'lessons':{k:deepcopy(q) for k,q in book['lessons'].items() if q['seat']==s},
        'recent_transfers':[deepcopy(q) for q in book['transfers'] if q['seat']==s][-5:]}
    return obs


def advance(w,out,active,obs,i,ev):
    now=i+1;book=out['civic_network']
    towns={q['id']:q for q in out['settlements']}
    for site,p in sorted(book['charters'].items()):
        if p['active'] and (p['until']<now or site not in sites(out,p['seat'])):
            p['active']=False
            if site in towns:towns[site]['network_service']='lapsed'
            ev('network_service_lapsed',p['seat'],'Local service lapsed; past records remain.',
               where=p['tile'],institution=site,deltas={})
    for s,a in sorted(active.items()):
        kind,target=a['order'],a['target']
        if kind not in ORDERS:continue
        req,wood=COSTS[kind];seat=out['seats'][s];home=sites(out,s)
        def fail(reason):
            ev('network_service_deferred',s,reason,order=kind,private_to=[s],deltas={})
        if target not in obs[s]['targets'][kind]:
            fail('Not available from the committed local observation.');continue
        key=target.split('@')[0];h=home.get(key)
        if not h or a['effort']<req or seat['timber']<wood:
            fail('Missing local control, assigned effort, or timber.');continue
        if kind=='charter_network_site':
            p={'id':key,'seat':s,'tile':h['tile'],'kind':target.split('@')[1],
               'founded_turn':now,'active':True,'until':now+RULES['service_turns']}
            book['charters'][key]=p;seat['timber']-=wood
            towns[key].update(network_service='active',network_kind=p['kind'])
            ev('network_service_chartered',s,'Opened a paid service in an inhabited local town.',
               where=p['tile'],institution=key,service=p['kind'],maintained_until=p['until'],deltas={'timber':-wood})
        elif kind=='maintain_network_site':
            p=book['charters'][key];seat['timber']-=wood;old=p['active']
            p.update(active=True,until=now+RULES['service_turns']);towns[key]['network_service']='active'
            ev('network_service_maintained',s,'Paid for this local institutional service.',
               where=h['tile'],institution=key,resumed=not old,maintained_until=p['until'],deltas={'timber':-wood})
        elif not operational(book['charters'][key],now):
            fail('The local charter has lapsed.');continue
        elif kind=='teach_local_archive':
            archive=target.split('@')[1]
            source=archives(out,s)[archive];count=min(RULES['local_capacity'],h['meals_served'])
            if count<=0:
                fail('No recorded served residents available for a lesson.');continue
            n=RULES['education_grant'];out['culture']['local'][s]['education_points']+=n
            book['lessons'][target]={'seat':s,'site':key,'archive':archive,'source':deepcopy(source),
                'turn':now,'attendees':count,'education_points':n}
            ev('network_archive_taught',s,'Residents learned from the recorded archive edition.',
               where=h['tile'],institution=key,archive=archive,attendees=count,education_delta=n,private_to=[s],deltas={})
        else:
            n=RULES['public_food_deposit'];reserve=out['civic']['reserves'][s]
            from civic import RULES as civic_rules
            if seat['food']<n or reserve['food']+n>civic_rules['reserve_capacity']:
                fail('Private stock or public reserve room cannot cover the full transfer.');continue
            seat['food']-=n;reserve['food']+=n
            book['transfers'].append({'site':key,'seat':s,'turn':now,'amount':n})
            ev('public_contribution',s,'Provisions Club transferred existing food to the public reserve.',
               where=h['tile'],institution=key,private_food_delta=-n,public_food_delta=n,deltas={'food':-n,'public_food':n})
