"""Opt-in fictional diplomacy, board rivalry and negotiated charter retirement."""
from __future__ import annotations
from copy import deepcopy
import peace_renewal

ORDERS=('propose_terms','counter_terms','accept_terms','refuse_terms','withdraw_terms',
        'honor_terms','declare_rivalry','propose_surrender')
QUOTES={'aid-1':{'kind':'aid','food':1,'turns':3},
        'aid-2':{'kind':'aid','food':2,'turns':3},
        'peace-3':{'kind':'peace','turns':3},'peace-6':{'kind':'peace','turns':6}}
OFFER_TURNS=3
PROMPT=("The private register lists known charters, current rivalry, and typed proposals. Declare a fictional "
        "board rivalry only with a known active charter; abstract contests require an active rivalry and "
        "must honor existing peace. Offer aid or peace; counter only the same kind by visible offer ID and "
        "a different quote. Aid is paid by the original proposer, including after a counter; choose honor_terms "
        "on due turns. A missed installment records a breach and ends that agreement. Negotiated peace "
        "ends rivalry and bars a new one through its final turn. A charter can offer to retire itself "
        "only to a known rival. Acceptance transfers board authority, not civilian people, food or private assets. "
        "Both seats can continue negotiations until a surrender is committed; an inactive charter has no model orders. "
        "Choose your own goal; peaceful investment and doing nothing remain available.")


def initialize(w):
    w['politics']={'charters':{s:{'seat':s,'controller':s,'status':'active'} for s in sorted(w['seats'])},
                   'relations':{},'terms':{}}
    return w


def is_active(w,s):
    return w.get('politics',{}).get('charters',{}).get(s,{}).get('status','active')=='active'


def inactive_decision(obs):
    n=obs['own']['workers']; y=obs['harvest']+('irrigation' in obs['own']['projects'])
    farm=min(n,max(n//2,(n+y-1)//y)) if y else 0
    return {'source':'inactive','attempts':[],
            'action':{'order':'none','target':'','farm':farm,'wood':n-farm,'effort':0,
              'priority':'Civilian caretaker','statement':'No model was requested. Existing civilian accounts continue.'}}


def pair(a,b):
    return tuple(sorted((a,b)))


def relation(w,a,b):
    return w['politics']['relations'].get(':'.join(pair(a,b)),{})


def blocking(w,turn):
    return {pair(q['from'],q['to']) for q in w['politics']['terms'].values()
            if q['kind']=='peace' and q['status']=='active' and turn<=q['until']} | peace_renewal.covered(w['politics'],turn)


def rival(w,a,b):
    return relation(w,a,b).get('status')=='rivalry' and is_active(w,a) and is_active(w,b)


def observation(w,s,obs):
    p=w['politics'];now=obs['turn'];menus=obs['targets']
    known=set(obs['contacts'])
    active=sorted(k for k in known if is_active(w,k))
    local={k:deepcopy(v) for k,v in p['terms'].items() if s in (v['from'],v['to'])}
    relations={k:deepcopy(v) for k,v in p['relations'].items() if s in v['parties']}
    charter=deepcopy(p['charters'][s])
    obs['politics']={'charter':charter,'known_charters':{k:{'status':p['charters'][k]['status']}
                         for k in sorted(known)},'terms':local,'relations':relations,'quotes':deepcopy(QUOTES)}
    if not is_active(w,s):
        obs['governor_inactive']=True
        obs['targets']={k:[] for k in menus}
        return
    peace=blocking(w,now)
    protected=peace|{tuple(q['parties']) for q in obs['treaties']+obs.get('ceasefires',[])}
    open_for=[q for q in local.values() if q['status']=='offered' and q['expires']>=now]
    answered=[q for q in open_for if q['to']==s and q['from'] in active]
    waiting=sorted(q['id'] for q in open_for if q['from']==s)
    menus.update({
        'propose_terms':[f'{peer}@{quote}' for peer in active for quote,data in QUOTES.items()
                         if not any({q['from'],q['to']}=={s,peer} and q['kind']==data['kind'] for q in open_for)
                         and not (data['kind']=='peace' and pair(s,peer) in protected)],
        'counter_terms':[f"{q['id']}@{quote}" for q in answered for quote,data in QUOTES.items()
                         if q['kind']==data['kind'] and q['quote']!=quote],
        'accept_terms':sorted(q['id'] for q in answered),
        'refuse_terms':sorted(q['id'] for q in answered),
        'withdraw_terms':waiting+sorted(q['id'] for q in local.values() if q['status']=='active' and q['kind']=='aid'),
        'honor_terms':sorted(q['id'] for q in local.values() if q['status']=='active' and q['kind']=='aid'
                             and q['debtor']==s and now in q['due']),
        'declare_rivalry':[peer for peer in active if not rival(w,s,peer) and pair(s,peer) not in protected],
        'propose_surrender':[peer for peer in active if rival(w,s,peer) and pair(s,peer) not in protected
                             and not any(q['kind']=='surrender' and q['from']==s for q in open_for)],
    })
    for k in ('contact','offer_food','offer_timber','offer_treaty','peace','ceasefire','send_note','offer_covenant','declare_rivalry'):
        if k in menus:menus[k]=[x for x in menus[k] if x.split('@',1)[0] in active]
    eligible_old={q['id'] for q in obs['offers'] if q['from'] in active}
    menus['accept']=[x for x in menus.get('accept',[]) if x in eligible_old]
    menus['contest']=[x for x in menus.get('contest',[]) if (
        (peer:=obs['tiles'][x.rsplit('@',1)[-1]]['owner']) in active
        and pair(s,peer) not in protected and rival(w,s,peer))]


def _emit(ev,kind,seat,peer,text,**fields):
    ev(kind,seat,text,peer=peer,private_to=sorted({seat,peer}),**fields)


def _propose(p,s,peer,quote,now,ev,*,parent=None,surrender=False):
    oid=f'terms-{now:03d}-{s}'
    terms={'kind':'surrender'} if surrender else deepcopy(QUOTES[quote])
    q={'id':oid,'from':s,'to':peer,'quote':quote,'status':'offered','offered_turn':now,
       'expires':now+OFFER_TURNS,'history':[],**terms}
    if q['kind']=='aid':
        q['debtor']=parent['debtor'] if parent else s
        q['beneficiary']=peer if q['debtor']==s else s
    if parent:
        q['responds_to']=parent['id'];parent.update(status='countered',ended_turn=now,counter=oid)
    p['terms'][oid]=q
    _emit(ev,'terms_countered' if parent else 'terms_proposed',s,peer,
          'Sent an addressed amendment.' if parent else 'Sent an addressed charter proposal.',
          agreement=oid,quote=quote,responds_to=q.get('responds_to'))


def _cease_with(c,p,a,b,now,ev):
    k=':'.join(pair(a,b))
    old=p['relations'].get(k)
    if old and old['status']=='rivalry':
        old.update(status='ended',ended_turn=now)
        _emit(ev,'board_rivalry_ended',a,b,'Negotiated restraint ended this board rivalry.',deltas={})


def advance(c,w,out,actions,obs,i,ev,fail):
    """Run before claims so exactly this turn's accepted restraints take effect."""
    p=out['politics'];now=i+1;accepted=[];honored=set()
    def defer(s,reason):
        ev('politics_deferred',s,reason,order=actions[s]['order'],reason=reason,private_to=[s],deltas={})
    for q in p['terms'].values():
        if q['status']=='active' and q['kind']=='peace' and now>q['until']:
            q.update(status='completed',ended_turn=now)
            _emit(ev,'negotiated_peace_ended',q['from'],q['to'],'Dated restraint expired; neither charter is automatically hostile.',
                   agreement=q['id'])
    for s,a in sorted(actions.items()):
        kind,target=a['order'],a['target']
        if kind not in ORDERS:continue
        if not is_active(w,s) or target not in obs[s]['targets'].get(kind,[]):
            defer(s,'No such authorized target was available at decision time.');continue
        if kind=='propose_terms':
            peer,quote=target.split('@')
            if not is_active(out,peer):defer(s,'The other charter no longer governs.');continue
            _propose(p,s,peer,quote,now,ev)
        elif kind=='counter_terms':
            oid,quote=target.rsplit('@',1);q=p['terms'][oid]
            if q['status']!='offered':defer(s,'The earlier offer is no longer open.');continue
            _propose(p,s,q['from'],quote,now,ev,parent=q)
        elif kind=='propose_surrender':
            _propose(p,s,target,'surrender',now,ev,surrender=True)
        elif kind=='declare_rivalry':
            k=':'.join(pair(s,target))
            if rival(out,s,target):
                r=p['relations'][k]
                r['declared_by']=sorted(set(r['declared_by'])|{s})
                _emit(ev,'board_rivalry_acknowledged',s,target,'Both orders registered the same fictional board rivalry.')
                continue
            previous=p['relations'].get(k)
            past=deepcopy(previous.get('history',[])) if previous else []
            if previous:past.append({k:v for k,v in previous.items() if k!='history'})
            p['relations'][k]={'parties':list(pair(s,target)),'status':'rivalry','opened_turn':now,'declared_by':[s],'history':past}
            _emit(ev,'board_rivalry_declared',s,target,'Registered a fictional board rivalry without moving any pieces.')
        elif kind=='accept_terms':
            accepted.append((s,target))
        elif kind=='honor_terms':
            honored.add(target)
        else:
            q=p['terms'][target]
            if q['status'] not in ('offered','active'):defer(s,'The agreement is already closed.');continue
            q.update(status='refused' if kind=='refuse_terms' else 'withdrawn',ended_turn=now)
            peer=q['to'] if s==q['from'] else q['from']
            _emit(ev,'terms_refused' if kind=='refuse_terms' else 'terms_withdrawn',s,peer,
                  'Closed the addressed record without new commitments or transfer.',agreement=q['id'])
    # Simultaneous reciprocal or cascading surrenders cannot hand authority to
    # another charter retiring in the same round.
    proposed_retirees={p['terms'][oid]['from'] for _,oid in accepted
                      if p['terms'][oid]['kind']=='surrender' and p['terms'][oid]['status']=='offered'}
    negotiated_pairs=set()
    categories={'peace':0,'surrender':1,'aid':2}
    accepted.sort(key=lambda request:categories[p['terms'][request[1]]['kind']])
    for s,oid in accepted:
        q=p['terms'][oid];other=q['from']
        if q['status']!='offered' or not all(is_active(out,k) for k in (s,other)):
            defer(s,'The offer or one charter is no longer active.');continue
        if q['kind']=='surrender':
            if s in proposed_retirees or not rival(out,s,other):
                defer(s,'Surrender needs a surviving rival charter as recipient.');continue
            q.update(status='completed',accepted_turn=now,ended_turn=now)
            p['charters'][other].update(status='retired',controller=s,retired_turn=now,cause=oid)
            for k,ch in sorted(p['charters'].items()):
                if k!=other and ch['status']=='retired' and ch['controller']==other:
                    ch['controller']=s
                    _emit(ev,'charter_controller_succeeded',k,s,
                          'The surviving charter inherited board oversight without taking civilian assets.',
                          agreement=oid,prior_controller=other)
            _cease_with(c,p,s,other,now,ev)
            _emit(ev,'charter_surrendered',other,s,
                  'The charter retired by consent. The civilian population and its assets remain separate.',
                  agreement=oid,controller=s,retired=True)
        elif q['kind']=='peace':
            key=pair(s,other)
            if key in negotiated_pairs or key in blocking(out,now):
                defer(s,'A same-party restraint already covers the board.');continue
            q.update(status='active',accepted_turn=now,until=now+q['turns']-1)
            negotiated_pairs.add(key)
            _cease_with(c,p,s,other,now,ev)
            _emit(ev,'negotiated_peace_started',s,other,'Accepted a dated restraint on abstract board claims.',
                  agreement=oid,until=q['until'])
        else:
            duplicate=any(x['id']!=oid and x['kind']=='aid' and x['status']=='active' and
                          x['debtor']==q['debtor'] and x['beneficiary']==q['beneficiary'] for x in p['terms'].values())
            if duplicate:
                defer(s,'An aid obligation in that direction is already active.');continue
            q.update(status='active',accepted_turn=now,due=list(range(now+1,now+1+q['turns'])))
            _emit(ev,'terms_accepted',s,other,'A dated game aid obligation became binding.',
                  agreement=oid,due=q['due'],food=q['food'],debtor=q['debtor'])
    for q in list(p['terms'].values()):
        a,b=q['from'],q['to']
        if q['status'] in ('offered','active') and not all(is_active(out,k) for k in (a,b)):
            q.update(status='retired',ended_turn=now)
            _emit(ev,'terms_retired',a,b,'A charter retirement closed this open record.',agreement=q['id'])
        elif q['status']=='offered' and now>=q['expires']:
            q.update(status='expired',ended_turn=now)
            _emit(ev,'terms_expired',a,b,'The unaccepted proposal expired.',agreement=q['id'])
        elif q['status']=='active' and q['kind']=='aid' and now in q['due']:
            debtor,peer=q['debtor'],q['beneficiary'];qty=q['food']
            if q['id'] in honored and out['seats'][debtor]['food']>=qty:
                out['seats'][debtor]['food']-=qty;out['seats'][peer]['food']+=qty
                q['history'].append({'turn':now,'result':'fulfilled','food':qty})
                _emit(ev,'terms_duty_fulfilled',debtor,peer,'Paid one dated aid installment.',
                      agreement=q['id'],transfers={debtor:{'food':-qty},peer:{'food':qty}})
                if now==q['due'][-1]:q.update(status='completed',ended_turn=now)
            else:
                q['history'].append({'turn':now,'result':'breached','food':0})
                q.update(status='breached',ended_turn=now)
                _emit(ev,'terms_duty_breached',debtor,peer,'The due installment was not made; the aid agreement is closed.',
                      agreement=q['id'],required_food=qty)
