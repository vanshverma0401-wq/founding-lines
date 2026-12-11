"""Separately opted-in contact, private messages, covenants and civilian scouts."""
from __future__ import annotations
from copy import deepcopy
from collections import defaultdict
from world import around

ORDERS=('send_note','offer_covenant','accept_covenant','honor_covenant','withdraw_covenant',
        'assign_scout','move_scout')
PEER_ORDERS={'send_note','offer_covenant'}
EFFORT={'assign_scout':1,'move_scout':1}
RULES={'scout_cost_food':2,'scout_cost_effort':1,'scout_max':2,'message_delay':1,
       'offer_lifetime':3,'covenant_turns':4,'grain_per_turn':1}
PROMPT=("Addressed notes use the statement as a private note; it reaches the peer one turn later. "
        "Offer a grain covenant to a discovered peer or accept an addressed offer by ID. The proposer "
        "promises one food each turn for four turns after acceptance; honor it by covenant ID or miss the installment. "
        "Either party can withdraw by ID. Assign a civilian scout at home for one effort and two food. "
        "Move one scout to an adjoining observed land tile by scout@tile, one effort. Scout positions provide local sight. "
        "Only recorded contacts and addressed correspondence are available.")


def window_prompt(n):
    """Prompt sentence for the optional mail window; absent unless the scenario sets mail_window."""
    return (f"A delivered note stays in the sender's and the recipient's records for {n} "
            f"{'round' if n==1 else 'rounds'}, counting its delivery round, then leaves both records. "
            "A contact made by a note remains after the note leaves.")


def initialize(w):
    w['diplomacy']={'contacts':{s:{} for s in sorted(w['seats'])},'mail':{},'covenants':{},'scouts':{}}


def sight(w,s,index):
    return [t for x in w['diplomacy']['scouts'].values() if x['seat']==s
            for t in around(index[x['tile']],2)]


def refresh(w,names,turn):
    """Discover only via newly refreshed records, never through the omniscient world list."""
    for s,mem in w['memory'].items():
        for t in mem.values():
            if t.get('last_seen')!=turn:continue
            city=t.get('settlement')
            other=city and city['seat']
            if other and other!=s:
                w['diplomacy']['contacts'][s].setdefault(other,{'name':names[other],'first_seen':turn})


def prepare_terms(raw):
    if type(raw) is not list or not raw or len(raw)>8:
        raise ValueError('Use 1–8 covenant schedules')
    out=[]
    for t in raw:
        if type(t) is not dict or set(t)!={'food','turns'} or any(type(v) is not int or not 1<=v<=12 for v in t.values()):
            raise ValueError('Each covenant schedule needs food and turns, both 1–12')
        out.append((t['food'],t['turns']))
    if len(set(out))!=len(out):raise ValueError('Duplicate covenant schedules')
    return [dict(food=f,turns=n) for f,n in sorted(out)]


def observe(w,obs,s,i,index,term_options=None,window=None):
    d=w['diplomacy']; visible=obs['tiles']
    contacts={k:v['name'] for k,v in d['contacts'][s].items()}
    # Receiving a visible message identifies the sender, including an asymmetric first meeting.
    mail={k:deepcopy(v) for k,v in d['mail'].items()
          if v['from']==s or (v['to']==s and v['deliver_turn']<=i+1)}
    for v in mail.values():
        if v['to']==s:
            contacts.setdefault(v['from'],v['sender_name'])
    if window is not None:
        # Optional mail window: a delivered note leaves both parties' records `window` rounds after
        # its delivery round. The contact it made (above) stays; the world state keeps the letter.
        mail={k:v for k,v in mail.items() if i+1<v['deliver_turn']+window}
    cov={k:deepcopy(v) for k,v in d['covenants'].items() if s in (v['from'],v['to'])}
    own={k:deepcopy(v) for k,v in d['scouts'].items() if v['seat']==s}
    chosen=list(sorted(contacts))
    obs['contacts']=contacts
    obs['diplomacy']={'contacts':dict(d['contacts'][s]),'mail':mail,'covenants':cov,
                      'scouts':own,'rules':deepcopy(RULES)}
    if window is not None:obs['diplomacy']['rules']['mail_window']=window
    obs['targets'].update({
        'contact':chosen,'send_note':chosen,
        'offer_covenant':[p for p in chosen if not any(x['from']==s and x['to']==p and
             x['status'] in ('offered','active') for x in cov.values())],
        'accept_covenant':sorted(k for k,v in cov.items() if v['to']==s and v['status']=='offered' and v['offer_end']>=i+1),
        'honor_covenant':sorted(k for k,v in cov.items() if v['from']==s and v['status']=='active' and i+1 in v['due']),
        'withdraw_covenant':sorted(k for k,v in cov.items() if v['status']=='active'),
        'assign_scout':[obs['home']] if len(own)<RULES['scout_max'] else [],
        'move_scout':[f"{x['id']}@{t}" for x in own.values() for t in around(index[x['tile']]) if t!=x['tile']
                      and t in visible and visible[t]['status']=='known' and visible[t]['terrain']!='river']})
    if term_options is not None:
        targets=obs['targets']
        targets['offer_covenant']=[f"{p}@{t['food']}:{t['turns']}" for p in targets['offer_covenant'] for t in term_options]
        obs['diplomacy']['offered_terms']=deepcopy(term_options)


def advance(c,w,out,actions,obs,i,ev,fail):
    now=i+1;d=out['diplomacy'];old=w['diplomacy']
    def emit(kind,s,txt,*,peer=None,**kw):
        ev(kind,s,txt,peer=peer,private_to=sorted({s,peer} if peer else {s}),**kw)
    live={s:a for s,a in actions.items() if a['order'] in ORDERS}
    requests=defaultdict(set)
    for s,a in sorted(live.items()):
        kind,k=a['order'],a['target'];store=out['seats'][s]
        if k not in obs[s]['targets'].get(kind,[]):
            fail(s,'order target not available in the recorded observation');continue
        if kind=='send_note':
            nid=f'note-{now:03d}-{s}'
            d['mail'][nid]={'id':nid,'from':s,'to':k,'sender_name':c['names'][s],'body':a['statement'],
                            'sent_turn':now,'deliver_turn':now+RULES['message_delay']}
            emit('note_sent',s,'An addressed note was queued.',peer=k,note=nid)
        elif kind=='offer_covenant':
            quote=None
            if 'offered_terms' in obs[s]['diplomacy']:
                k,fmt=k.split('@');food,turns=map(int,fmt.split(':'))
                quote={'food':food,'turns':turns}
            cid=f'covenant-{now:03d}-{s}'
            d['covenants'][cid]={'id':cid,'from':s,'to':k,'offered_turn':now,
                                 'offer_end':now+RULES['offer_lifetime'],'status':'offered','due':[], 'history':[]}
            if quote:d['covenants'][cid]['terms']=quote
            emit('covenant_offered',s,'Offered a dated schedule of grain contributions.' if quote else 'Offered four scheduled grain contributions.',
                 peer=k,covenant=cid,**({'terms':quote} if quote else {}))
        elif kind in ('accept_covenant','honor_covenant','withdraw_covenant'):
            requests[(k,kind)].add(s)
        elif kind=='assign_scout':
            f,eff=RULES['scout_cost_food'],RULES['scout_cost_effort']
            if store['food']<f or a['effort']<eff:
                fail(s,'insufficient food or civilian scouting work');continue
            uid=f'scout-{s}-{now:03d}';store['food']-=f
            d['scouts'][uid]={'id':uid,'seat':s,'tile':k,'last_move':None}
            emit('scout_assigned',s,'Assigned a civilian survey group.',where=k,scout=uid,deltas={'food':-f})
        elif kind=='move_scout':
            if a['effort']<RULES['scout_cost_effort']:
                fail(s,'assign civilian scouting work');continue
            uid,target=k.split('@',1);u=d['scouts'][uid];before=u['tile']
            u.update(tile=target,last_move=now)
            emit('scout_moved',s,'Civilian survey group reached the next tile.',where=before,target_tile=target,scout=uid)
    for nid,msg in sorted(old['mail'].items()):
        if msg['deliver_turn']==now:
            emit('note_arrived',msg['to'],'An addressed note reached its recipient.',peer=msg['from'],note=nid)
    window=c.get('mail_window')
    if window is not None:
        # The first round whose observations no longer show the note; the record itself is kept.
        for nid,msg in sorted(old['mail'].items()):
            if msg['deliver_turn']+window==now:
                emit('note_lapsed',msg['to'],"An addressed note left both parties' records; the contact remains.",
                     peer=msg['from'],note=nid)
    # Committed installments resolve in ID order; withdrawals take precedence.
    for cid,t in sorted(old['covenants'].items()):
        target=d['covenants'][cid];a,b=t['from'],t['to']
        if t['status']=='offered':
            if b in requests[(cid,'accept_covenant')]:
                target.update(status='active',accepted_turn=now,due=list(range(now+1,now+1+t.get('terms',{}).get('turns',RULES['covenant_turns']))))
                emit('covenant_accepted',b,'Both parties committed to the recorded schedule.',peer=a,covenant=cid)
            elif now>=t['offer_end']:
                target.update(status='expired',ended_turn=now)
                emit('covenant_expired',a,'Offer expired without acceptance.',peer=b,covenant=cid)
        elif t['status']=='active':
            withdrawing=sorted(requests[(cid,'withdraw_covenant')])
            if withdrawing:
                target.update(status='withdrawn',ended_turn=now)
                for s in withdrawing:
                    emit('covenant_withdrawn',s,'Withdrew before this turn’s installment.',peer=b if s==a else a,covenant=cid)
            elif now in t['due']:
                f=t.get('terms',{}).get('food',RULES['grain_per_turn'])
                if a in requests[(cid,'honor_covenant')] and out['seats'][a]['food']>=f:
                    out['seats'][a]['food']-=f;out['seats'][b]['food']+=f
                    target['history'].append({'turn':now,'state':'fulfilled'})
                    emit('covenant_fulfilled',a,'Booked the scheduled contribution once.',peer=b,covenant=cid,
                         transfers={a:{'food':-f},b:{'food':f}})
                else:
                    target['history'].append({'turn':now,'state':'breached'})
                    emit('covenant_breached',a,'The scheduled contribution was not made.',peer=b,covenant=cid)
                if now==t['due'][-1]:
                    target.update(status='completed',ended_turn=now)
                    emit('covenant_ended',a,'The installment schedule ended.',peer=b,covenant=cid)
