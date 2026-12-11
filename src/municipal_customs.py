"""Optional earmark of settled fictional timber customs to an owned town."""
from copy import deepcopy
import politics
import revenue
import town_services

ORDERS=('set_town_customs','clear_town_customs')
PROMPT=("An owned, inhabited town may be named to receive newly collected timber customs. "
        "A designation or repeal starts next turn. Only settled cargo with actual paid timber customs "
        "can fill its town works budget, within remaining capacity. Rejected, traveling, failed and "
        "previously delivered cargo never pays this budget. Undesignated excess stays in general revenue.")


def prepare(c,raw):
    if type(raw) is not int or raw!=1 or not (c.get('revenue') and c.get('civic') and 'town_services' in c):
        raise ValueError('municipal_customs version 1 requires revenue, civic cargo and town services')
    return 1


def initialize(w):
    w['municipal_customs']={'policy':{s:{'town':None,'pending':None,'changed':None} for s in w['seats']},
                           'allocations':{}}


def _authority(w,s):
    return politics.is_active(w,s) and revenue._authority(w,s)


def _effective(policy,now):
    p=policy['pending']
    return p['town'] if p and p['turn']<=now else policy['town']


def observation(w,s,obs):
    state=w['municipal_customs'];policy=state['policy'][s]
    current=_effective(policy,obs['turn'])
    own=town_services._towns(w,s) if _authority(w,s) else {}
    obs['municipal_customs']={'policy':deepcopy(policy),'active_today':current,'allocations':{
         k:deepcopy(x) for k,x in sorted(state['allocations'].items()) if x['seat']==s}}
    obs['targets'].update(set_town_customs=[k for k in own if k!=current],
                          clear_town_customs=['no-earmark'] if _authority(w,s) and current else [])
    return obs


def advance(w,out,active,obs,i,ev):
    now=i+1
    state=out['municipal_customs']; policies=state['policy']; taken=state['allocations']
    for s,p in sorted(policies.items()):
        pending=p['pending']
        if pending and now>=pending['turn']:
            p.update(town=pending['town'],pending=None,changed=now)
    for key,paid in sorted(out['revenue']['assessments'].items()):
        if (key in taken or paid['turn']!=now or paid['kind']!='customs' or paid['asset']!='timber'
                or paid['system']!='civic' or paid['collected']<=0):
            continue
        s=paid['recipient'];target=policies[s]['town']
        own=town_services._towns(out,s) if _authority(out,s) else {}
        if target not in own:continue
        q=paid['collected'];general=out['revenue']['local'][s]['treasury']
        if general['timber']<q:raise ValueError('Paid customs not present in recipient general revenue')
        n=town_services.credit_customs(out,s,target,q)
        general['timber']-=n
        taken[key]={'seat':s,'town':target,'turn':now,'paid':q,'allocated':n}
        if n:
            ev('timber_customs_earmarked',s,'Transferred settled timber customs from general to town public works.',
               where=own[target]['tile'],settlement=target,assessment=key,private_to=[s],
               deltas={'public_timber':-n,'town_budget':n},retained_general=q-n)
    for s,a in sorted(active.items()):
        order,target=a['order'],a['target']
        if order not in ORDERS:continue
        own=town_services._towns(out,s) if _authority(out,s) else {}
        if (not _authority(out,s) or target not in obs[s]['targets'].get(order,())
                or order=='set_town_customs' and target not in own):
            ev('customs_earmark_deferred',s,'This earmark is unavailable to the current authority.',
               private_to=[s],deltas={});continue
        town=target if order=='set_town_customs' else None
        policies[s]['pending']={'town':town,'turn':now+1}
        ev('customs_earmark_scheduled',s,'Scheduled the timber earmark for the next committed turn.',
           town=town,effective_turn=now+1,private_to=[s],deltas={})
