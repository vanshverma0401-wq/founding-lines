"""Optional place-based work eligibility and finite public payroll."""
from copy import deepcopy

ORDERS=('staff_toolworks','end_toolworks_placement')
COSTS={'staff_toolworks':(1,1),'end_toolworks_placement':(0,0)}
RULES={'term':6,'premium':1,'max_payments':3}
PROMPT=("An active Toolworks in an inhabited outpost can employ a willing local working-age artisan. "
        "One effort and one timber enroll the existing household. Its savings receive one credit "
        "from the existing public livelihood treasury on a specialized goods receipt at that site only, "
        "up to three times per charter; no wage is paid without inventory output or remaining funds.")


HOME_PROMPT=("Under this scenario an active home Toolworks can hire a local named adult artisan too. "
             "The artisan's actual home and receiving household must qualify, including adequate meals. "
             "A relocation closes the old appointment; the skill follows the adult but wages already paid "
             "stay in the local household. A new job requires its own staffing order and qualifying output.")


ADVANCEMENT_ORDERS=('promote_toolworks',)
ADVANCEMENT_COST=(1,1)
ADVANCEMENT_BONUS=1
ADVANCEMENT_PROMPT=("A local graduate of completed resident mentorship can be promoted after a "
                    "paid Toolworks receipt. Use the listed workplace with one effort and one timber. "
                    "Promotion begins on a later turn and adds at most one credit from the same treasury "
                    "per qualifying receipt; there is no pay for missing output. The existing term and "
                    "payment count do not reset, and an affordable base wage takes priority.")


def initialize(w,*,portable=False,advancement=False):
    w['guild_placements']={}
    if portable:w['portable_guild_jobs']=True
    if advancement:w['guild_advancement']=True
    return w


def _eligible(w,s,site):
    station=w['development']['completed'].get(site)
    colony=w['settlement_development']['colonies'].get(site)
    home=w.get('portable_guild_jobs') and site==f'home-{s}'
    if not station or station['seat']!=s:
        return
    if not home and (not colony or colony['seat']!=s or colony['population']<=0):
        return
    if not (station['role']=='toolworks' and station['active'] and
            station['maintained_until']>=w['turn'] and w['ownership'].get(station['tile'])==s):
        return
    groups=w['society'][s]['cohorts']
    cohorts=groups if home else {colony['cohort']}
    candidates={k for k in cohorts if groups[k]['missing']<=(0 if home else 1)
                and groups[k]['worker_base']>=2 and k in w['mobility'][s]['accounts']}
    from generations import age_group
    return {q['id']:q['cohort'] for q in sorted(w['generations'][s]['residents'].values(),key=lambda p:p['id'])
            if q['place']==site and q['cohort'] in candidates and q['occupation']=='artisan'
            and age_group(q,w['turn'])=='adult'}


def close_departure(w,seat,site,person,turn,ev):
    if not w.get('portable_guild_jobs'):return
    placement=w['guild_placements'].get(site)
    if placement and placement['seat']==seat and placement['resident']==person and placement['status']=='active':
        placement.update(status='ended',end_turn=turn,end_reason='resident_relocated')
        ev('guild_placement_ended',seat,'The appointment closed when the named resident moved.',
           place=site,resident=person,reason='resident_relocated',private_to=[seat],deltas={})


def _promotion_eligible(w,s,p,now):
    if not p or p['seat']!=s or p['status']!='active' or p['until']<=now or p.get('promotion'):
        return False
    if not 0<p['payments']<RULES['max_payments']:
        return False
    person=w['generations'][s]['residents'].get(p['resident'])
    record=person.get('occupation_provenance',{}) if person else {}
    return (p['place']==f'home-{s}' and p['resident'] in (_eligible(w,s,p['place']) or {})
            and any(q['id']==record.get('id') and q['learner']==p['resident'] and q['place']==p['place']
                    and q['status']=='completed' and q['occupation']=='artisan'
                    for q in w['resident_mentorship'][s]['history']))


def observation(w,s,o):
    pending={k:deepcopy(v) for k,v in sorted(w['guild_placements'].items()) if v['seat']==s}
    now=o['turn'];candidates={}
    for site in sorted(w['development']['completed']):
        x=_eligible(w,s,site)
        if x and (site not in pending or pending[site]['status']!='active' or pending[site]['until']<now):
            candidates.update({site+'@'+p:k for p,k in x.items()})
    o['targets'].update(staff_toolworks=sorted(candidates),end_toolworks_placement=sorted(
        k for k,v in pending.items() if v['status']=='active' and v['until']>=now))
    o['guild_placements']={'placements':pending,'willing_local_households':candidates,'rules':deepcopy(RULES)}
    if w.get('portable_guild_jobs'):o['guild_placements']['home_jobs']=True
    if w.get('guild_advancement'):
        o['guild_placements']['advancement']={'cost':list(ADVANCEMENT_COST),'bonus':ADVANCEMENT_BONUS}
        o['targets']['promote_toolworks']=sorted(k for k,p in pending.items() if _promotion_eligible(w,s,p,now))
    return o


def advance(w,out,actions,obs,i,events,ev):
    """Run after actual goods receipts, before meals; never mint any credits or workers."""
    now=i+1; ledger=out['guild_placements']
    for k,p in sorted(ledger.items()):
        if p['status']!='active':continue
        current=_eligible(out,p['seat'],k)
        if p['until']<now or not current or p['resident'] not in current:
            p.update(status='ended',end_turn=now)
            ev('guild_placement_ended',p['seat'],'Local term or resident/station eligibility ended.',
               place=k,resident=p['resident'],private_to=[p['seat']],deltas={})
    for s,a in sorted(actions.items()):
        kind,target=a['order'],a['target']
        if kind not in ORDERS and not (out.get('guild_advancement') and kind in ADVANCEMENT_ORDERS):continue
        def fail(msg):
            ev('guild_placement_deferred',s,msg,order=kind,private_to=[s],deltas={})
        if target not in obs[s]['targets'].get(kind,[]):
            fail('No eligible placement was in the committed observation.');continue
        if kind=='promote_toolworks':
            placement=ledger.get(target)
            effort,timber=ADVANCEMENT_COST;stock=out['seats'][s]
            if (not _promotion_eligible(out,s,placement,now) or
                a['effort']<effort or stock['timber']<timber):
                fail('Promotion requires the same qualified resident, paid receipt, remaining term, and supplies.');continue
            stock['timber']-=timber
            q=out['generations'][s]['residents'][placement['resident']]['occupation_provenance']
            placement['promotion']={'turn':now,'effective_turn':now+1,'mentorship':q['id'],'cost_timber':timber}
            ev('guild_placement_promoted',s,'Paid for a later foreperson wage in the existing term.',
               place=target,resident=placement['resident'],mentorship=q['id'],effective_turn=now+1,
               private_to=[s],deltas={'timber':-timber})
            continue
        if kind=='end_toolworks_placement':
            p=ledger[target]
            if p['status']=='active':
                p.update(status='ended',end_turn=now)
                ev('guild_placement_ended',s,'The local contract was closed by choice.',
                   place=target,resident=p['resident'],private_to=[s],deltas={})
            continue
        place,pid=target.split('@',1); got=_eligible(out,s,place);seat=out['seats'][s]
        if not got or pid not in got or seat['timber']<1 or a['effort']<1:
            fail('Residency, willing capacity or committed supplies no longer qualify.');continue
        seat['timber']-=1
        ledger[place]={'seat':s,'place':place,'resident':pid,'cohort':got[pid],'status':'active',
                       'started':now,'until':now+RULES['term'],'payments':0,'last_pay_turn':None}
        ev('guild_placement_staffed',s,'A real local artisan took a finite term.',
           place=place,resident=pid,cohort=got[pid],private_to=[s],deltas={'timber':-1})
    for receipt in list(events):
        if receipt['kind']!='goods_crafted' or receipt.get('specialized_at') not in ledger:continue
        site=receipt['specialized_at']; p=ledger[site];s=p['seat']
        if (receipt['seat']!=s or p['status']!='active' or p['started']>=now or
            p['payments']>=RULES['max_payments'] or p['last_pay_turn']==now or receipt['outputs'].get('tools',0)<2):
            continue
        local=out['mobility'][s]; acct=local['accounts'][p['cohort']]
        n=RULES['premium']
        if local['treasury']<n:
            ev('guild_payroll_unfunded',s,'The named job produced tools but no public premium remained.',
               place=site,cohort=p['cohort'],private_to=[s],deltas={});continue
        bonus=0
        promotion=p.get('promotion')
        if promotion and promotion['effective_turn']<=now:
            bonus=min(ADVANCEMENT_BONUS,local['treasury']-n)
            n+=bonus
        local['treasury']-=n;acct['savings']+=n;acct['wages']+=n
        p['payments']+=1;p['last_pay_turn']=now
        ev('guild_payroll_paid',s,'Existing treasury paid a real local Toolworks receipt.',
           place=site,production_receipt=receipt['id'],resident=p['resident'],cohort=p['cohort'],
           savings_delta=n,treasury_delta=-n,private_to=[s],deltas={},
           **({'advancement_bonus':bonus} if out.get('guild_advancement') else {}))
