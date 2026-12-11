"""Optional local shelter works for owned inhabited fictional towns."""
from copy import deepcopy
import politics

ORDERS=('fund_town_works','start_shelter_wing','work_shelter_wing','cancel_shelter_wing','repair_shelter_wing')
RULES={'budget_cap':12,'deposit_timber':4,'stages':2,'stage_timber':2,
       'stage_effort':2,'repair_timber':2,'repair_effort':2,'shelter_gain':2}
PROMPT=("Town shelter works use a separate budget for each inhabited colony. "
        "To fund a town, transfer four timber from your stocks. Start reserves that town's four timber. "
        "Two later work steps cost two allotted effort and consume two reserved timber each. "
        "Cancel returns only unused timber to that town, not your private stocks. "
        "A current shock can temporarily remove two shelter spaces; repair with two timber "
        "from that same town and two effort after the shock turn. No governor inherits another seat's budget.")


def prepare(c,raw):
    if (type(raw) is not dict or set(raw)-{'fault_turns'} or not c.get('colonies')):
        raise ValueError('town_services accepts only fault_turns and requires inhabited colony rules')
    turns=raw.get('fault_turns',[])
    if type(turns) is not list or any(type(n) is not int or not 1<=n<=c['turns'] for n in turns) or len(turns)!=len(set(turns)):
        raise ValueError('Town service fault_turns must be unique in-range turns')
    return {'fault_turns':sorted(turns)}


def initialize(w):
    w['town_services']={}
    return w


def _towns(w,s):
    return {k:t for k,t in sorted(w['settlement_development']['colonies'].items())
            if t['seat']==s and t['status']=='inhabited' and t['population']>0 and w['ownership'].get(t['tile'])==s}


def _empty(s):
    return {'seat':s,'cash':0,'project':None,'wing':None,'spent':0,'contributed':0,'history':[]}


def observation(c,w,s,obs):
    eligible=_towns(w,s) if politics.is_active(w,s) else {}
    data={k:deepcopy(w['town_services'].get(k,_empty(s))) for k in eligible}
    fault=obs['turn'] in c['town_services']['fault_turns']
    obs['town_services']={'towns':data,'rules':deepcopy(RULES),'fault_now':bool(fault and data)}
    obs['targets'].update({k:[] for k in ORDERS})
    for key,v in data.items():
        t=obs['targets'];p=v['project'];wing=v['wing']
        if v['cash']+(p['reserved'] if p else 0)+RULES['deposit_timber']<=RULES['budget_cap']:
            t['fund_town_works'].append(key)
        if not p and not wing:t['start_shelter_wing'].append(key)
        if p:
            t['work_shelter_wing'].append(key)
            t['cancel_shelter_wing'].append(key)
        if wing and wing['status']=='faulted' and not fault:
            t['repair_shelter_wing'].append(key)
    return obs


def _assert(v):
    reserve=(v['project'] or {}).get('reserved',0)
    assert v['contributed']==v['cash']+reserve+v['spent']+v.get('compact_out',0)
    assert min(v['cash'],reserve,v['spent'],v['contributed'])>=0
    assert v['cash']+reserve<=RULES['budget_cap']


def _housing(out,town,delta):
    s=town['seat']
    cohort=out['society'][s]['cohorts'][town['cohort']]
    stock=out['seats'][s]
    town['shelter']+=delta
    cohort['shelter']+=delta
    stock['shelter']+=delta
    stock['open_lodging']=max(0,stock['shelter']-stock['population']-stock.get('lodging_used',0))
    assert min(town['shelter'],cohort['shelter'],stock['shelter'])>=0


def advance(c,w,out,active,obs,i,ev):
    now=i+1
    fault=now in c['town_services']['fault_turns']
    register=out['town_services']
    def emit(kind,s,town,key,deltas,**details):
        ev(kind,s,kind.replace('_',' '),private_to=[s],where=town['tile'],settlement=key,deltas=deltas,**details)
    if fault:
        for key,row in sorted(register.items()):
            wing=row['wing']
            if wing and wing['status']=='online':
                at=out['settlement_development']['colonies'][key]
                _housing(out,at,-RULES['shelter_gain'])
                wing.update(status='faulted',faulted_turn=now)
                emit('town_shelter_faulted',row['seat'],at,key,{'shelter':-RULES['shelter_gain']})
    for s,a in sorted(active.items()):
        order,key=a['order'],a['target']
        if order not in ORDERS:continue
        def fail(why):
            ev('town_works_deferred',s,'Town works could not proceed.',private_to=[s],order=order,reason=why,deltas={})
        if key not in obs[s]['targets'].get(order,[]):
            fail('The target was not available to this town authority.');continue
        town=_towns(out,s).get(key)
        if not town or not politics.is_active(out,s):
            fail('Inhabited town or current authority is no longer available.');continue
        v=register.get(key,_empty(s));p=v['project'];wing=v['wing']
        if v['seat']!=s:raise ValueError('A separated town budget cannot transfer to another seat')
        stock=out['seats'][s]
        price=RULES['stage_timber'];stages=RULES['stages'];gain=RULES['shelter_gain']
        if order=='fund_town_works':
            qty=RULES['deposit_timber']
            if stock['timber']<qty or v['cash']+(p['reserved'] if p else 0)+qty>RULES['budget_cap']:
                fail('Private timber or that specific town budget capacity is insufficient.');continue
            stock['timber']-=qty;v['cash']+=qty;v['contributed']+=qty
            emit('town_works_funded',s,town,key,{'timber':-qty,'town_budget':qty})
        elif order=='start_shelter_wing':
            qty=price*stages
            if p or wing or v['cash']<qty:
                fail('This town lacks an open docket or timber in its own budget.');continue
            v['cash']-=qty
            v['project']={'started':now,'progress':0,'reserved':qty,'consumed':0}
            emit('town_shelter_reserved',s,town,key,{'town_budget':-qty,'shelter_escrow':qty})
        elif order=='work_shelter_wing':
            if not p or p['started']>=now or a['effort']<RULES['stage_effort'] or p['reserved']<price:
                fail('The booked wing lacks allotted labor or a remaining funded work step.');continue
            p['reserved']-=price;p['progress']+=1;p['consumed']+=price;v['spent']+=price
            emit('town_shelter_worked',s,town,key,{'shelter_escrow':-price,'town_spent':price},stage=p['progress'])
            if p['progress']==stages:
                _housing(out,town,gain)
                v['wing']={'opened':now,'status':'online'}
                v['history'].append({**p,'status':'built','closed':now});v['project']=None
                emit('town_shelter_opened',s,town,key,{'shelter':gain})
        elif order=='cancel_shelter_wing':
            if not p:
                fail('No live town construction reservation remains.');continue
            returned=p['reserved'];v['cash']+=returned;v['project']=None
            v['history'].append({**p,'reserved':0,'returned':returned,'status':'cancelled','closed':now})
            emit('town_shelter_cancelled',s,town,key,{'shelter_escrow':-returned,'town_budget':returned},sunk=p['consumed'])
        else:
            qty=RULES['repair_timber']
            if not wing or wing['status']!='faulted' or fault or v['cash']<qty or a['effort']<RULES['repair_effort']:
                fail('This wing needs a later repair turn, that town’s timber and allotted effort.');continue
            v['cash']-=qty;v['spent']+=qty;wing.update(status='online',repaired_turn=now)
            _housing(out,town,gain)
            emit('town_shelter_repaired',s,town,key,{'town_budget':-qty,'town_spent':qty,'shelter':gain})
        register[key]=v
        _assert(v)


def credit_customs(out,s,key,quantity):
    """Link settled fiscal proceeds to a local budget without private stock credit."""
    if type(quantity) is not int or quantity<1 or key not in _towns(out,s):
        raise ValueError('Customs credit needs an eligible named town and collected timber')
    register=out['town_services']
    row=register.get(key,_empty(s))
    if row['seat']!=s:raise ValueError('Customs cannot fund another seat’s local budget')
    reserve=(row['project'] or {}).get('reserved',0)
    n=min(quantity,RULES['budget_cap']-row['cash']-reserve)
    if n:
        row['cash']+=n;row['contributed']+=n;register[key]=row
    _assert(row)
    return n


def grant_between_towns(out,s,source,recipient,target,qty):
    """Conserved local budget transfer; both permissions are an outer requirement."""
    if s==recipient or type(qty) is not int or qty<1 or source not in _towns(out,s) or target not in _towns(out,recipient):
        return 0
    registry=out['town_services']
    debit=registry.get(source,_empty(s));credit=registry.get(target,_empty(recipient))
    if debit['seat']!=s or credit['seat']!=recipient:raise ValueError('Wrong charter owns this separated budget')
    reserved=(credit['project'] or {}).get('reserved',0)
    if debit['cash']<qty or credit['cash']+reserved+qty>RULES['budget_cap']:
        return 0
    debit['cash']-=qty;debit['compact_out']=debit.get('compact_out',0)+qty
    credit['cash']+=qty;credit['contributed']+=qty
    _assert(debit);_assert(credit)
    registry[source]=debit;registry[target]=credit
    return qty
