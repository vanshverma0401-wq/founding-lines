"""Seat-private, non-prescriptive commerce and agriculture choice facts (opt-in profiles)."""
from copy import deepcopy

import contracts
import geography
import world

ORDERS=('decline_barter','decline_freight')
PROMPT=("Choice facts describe your opening stock and public route quote, not a guarantee of resolution. "
        "Counterparty stocks and nonpublic route knowledge are not disclosed. Listed targets remain available. "
        "Cargo in transit is not payment. An addressed offer may be accepted, declined, or left pending. "
        "Field ranges are conditional on weather, water and soil, not forecasts.")


PROMPT_V2=(PROMPT.replace("Listed targets remain available. ",
            "A listed field target is visible, not necessarily workable in this round. ")
           +" The field labour_window shows whether your entire workforce can supply the minimum. "
            "If workable, assign that many workers to effort; those workers cannot also farm or cut wood. "
            "If short, the field remains visible but this round cannot perform that order.")


CHOICE_REFERENCE=(
    "Field and commerce facts (not a recommendation): choose at most one special order, "
    "or order=none and target=empty. For manual field work put minimum_effort workers in "
    "effort, not farm. farm alone produces ordinary food, except one worker can work an "
    "active standing cycle when the special order is not plant, plant_cycle, tend, harvest "
    "or stop_cycle. Manual tending advances one stage per round; manual harvesting is a "
    "separate round. Trade uses the exact addressed offer ID and is optional. Own opening stock "
    "is not final stock: production and earlier actions can change it before charges. "
    "A published ETA is a route quote, not guaranteed delivery. Other seats' unlocked stock "
    "and unshared routes remain unknown. All other choices and full rules follow.\n"
)


def prepare(raw):
    if type(raw) is not int or raw not in (1,2,3):
        raise ValueError('Use affordance_profile version 1, 2 or 3')
    return raw


def public_freight_quote(c,obs,row):
    """Quote only a fully published path; never infer another seat's knowledge."""
    spec=c['transport']; local=obs['transport']
    ports=[local['ports'].get(row[x]) for x in ('origin','destination')]
    if any(not p or not p['open'] or p['tile'] not in spec['public_port_sites'] for p in ports):
        return None
    public=set(spec['public_water_tiles'])|{p['tile'] for p in ports}
    geom=[{**t,'terrain':'sea'} if t['id'] in spec['sea_tiles'] else t for t in c['tiles'] if t['id'] in public]
    with_ports=[{'id':p['id'],'land':p['tile'],'berths':[p['berth']],'open':True} for p in ports if p['berth'] in public]
    rivers=[p for p in spec['river_reaches'] if all(p[x] in public for x in ('from','to'))]
    network=geography.plan_routes(geom,roads=[],rivers=rivers,ports=with_ports)
    # Use the exact same round season selector as transport._shared_route.
    found=geography.quote(network,ports[0]['tile'],ports[1]['tile'],obs['season'].split()[0].lower(),
                          closed_edges=local['public_disruptions'])
    return {'rounds':found['duration_turns'],'modes':sorted({x['mode'] for x in found['steps']})} if found else None


def observe(c,w,obs):
    """Use only the public scenario specification and this seat's filtered observation."""
    del w  # do not read the omniscient state to form governor facts
    s=obs['seat']; turn=obs['turn']; menu=obs['targets']; own=obs['own']
    version=c.get('affordance_profile',1)
    barter={}
    for row in obs['offers']:
        if row['kind'] not in ('offer_food','offer_timber') or row['expires']<turn:continue
        sends_food=(row['kind']=='offer_food')==(row['from']==s)
        food,timber=contracts.values(obs['rules'],row)
        sends,charge=('food',food) if sends_food else ('timber',timber)
        peer=row['to'] if row['from']==s else row['from']
        chart=obs.get('economy',{}).get('public_charters',{}).get(peer)
        barter[row['id']]={'direction':'inbound' if row['to']==s else 'outbound','peer':peer,
            'listed_accept':row['id'] in menu.get('accept',[]),'expires_round_inclusive':row['expires'],
            'terms':{'food':food,'timber':timber},'you_send':sends,'you_send_units':charge,
            'own_opening_stock':own[sends],'own_opening_stock_covers':own[sends]>=charge,
            'peer_stock':'unknown',
            'route_evidence':'public_chart' if chart else 'unknown_shared_route' if 'civic' in obs else 'instant_rule',
            'public_eta_rounds':chart['eta_turns'] if chart else 0 if 'civic' not in obs else None}
        if version==3:
            held=row.get('collateral')
            your_hold=held['amount'] if held and row['from']==s else 0
            due=charge-your_hold
            barter[row['id']].update(
                you_receive={'good':'timber' if sends_food else 'food','units':timber if sends_food else food},
                own_already_reserved=your_hold,own_due_at_acceptance=due,
                own_opening_shortfall=max(0,due-own[sends]),
                own_opening_stock_covers=own[sends]>=due,
                peer_amount_status=('already_reserved' if held and row['to']==s else 'unknown'),
                rounds_left_including_now=row['expires']-turn+1,
                acceptance_result='dispatch_if_eligible' if 'civic' in obs else 'exchange_if_eligible')
    freight={}
    for fid,row in obs.get('transport',{}).get('offers',{}).items():
        if row['expires']<turn or 'timber' in row:continue
        quoted=public_freight_quote(c,obs,row)
        sends=row['sender']==s
        freight[fid]={'direction':'outbound' if sends else 'inbound',
            'listed_accept':fid in menu.get('accept_freight',[]),'expires_round_inclusive':row['expires'],
            'food_from_sender':row['food'],'recipient_charge':0,
            'own_opening_stock_covers':own['food']>=row['food'] if sends else True,
            'sender_stock':'own_inventory' if sends else 'unknown','public_quote':quoted,
            'route_evidence':'published_water_connection' if quoted else 'unknown_shared_route'}
        if version==3:
            freight[fid].update(rounds_left_including_now=row['expires']-turn+1,
                                acceptance_result='dispatch_if_eligible',you_send_food=row['food'] if sends else 0,
                                you_receive_food=0 if sends else row['food'])
    pending={}
    for k,rows in (('barter',obs.get('civic',{}).get('cargo',{})),
                   ('freight',obs.get('transport',{}).get('freight',{}))):
        for fid,row in rows.items():
            if row['status'] not in ('traveling','held','pending'):continue
            pending[fid]={'channel':k,'status':row['status'],'eta_round_at_dispatch':row.get('eta_turn'),
                          'inventory_reserved_not_delivered':True}
    fields={}
    for fid,q in sorted(obs.get('fields',{}).items()):
        if q['seat']!=s or q['status']=='harvested':continue
        required=world.RULES['field_maturity']
        remaining=max(0,required-q['progress'])
        standing=bool(q.get('standing') and obs.get('economy',{}).get('fields',{}).get(fid,{}).get('standing_farm_workers'))
        manual=next((k for k in ('harvest','tend') if fid in menu.get(k,[])),None)
        eco=obs.get('ecology',{})
        fertility=eco.get('soil',{}).get(fid,{}).get('fertility')
        penalty=max(0,2-fertility) if fertility is not None else 0
        bonus=eco.get('rules',{}).get('irrigation_bonus',0)
        rules=world.RULES
        ranges={'ordinary':[max(0,rules['field_yield_normal']-penalty),rules['field_yield_normal']+2+bonus-penalty],
                'drought':[max(0,rules['field_yield_drought_dry']-penalty),rules['field_yield_drought_watered']+bonus-penalty]}
        fields[fid]={'tile':q['tile'],'status':q['status'],'remaining_tend_rounds':remaining,
            'manual_order_now':manual,'manual_effort':world.COSTS[manual][0] if manual else None,
            'standing_farm_commitment':standing,
            'earliest_manual_harvest_round':turn+remaining,
            'earliest_standing_harvest_round':turn+max(0,remaining-1) if standing else None,
            'harvest_deadline_round':None,'last_observed_water':q.get('water'),
            'conditional_yield':ranges,'yield_basis':'current soil; shared draws and future weather are not promised'}
        if version>=2 and manual:
            effort=world.COSTS[manual][0]
            fields[fid]['labour_window']={'available_workers':own['workers'],
                'minimum_effort':effort,'workable_if_allocated':own['workers']>=effort}
        if version==3:
            fields[fid].update(work_done=q['progress'],work_required=required,
                food_credit_phase='before_trade_and_meals',
                standing_work_this_round=('one_farm_worker_with_compatible_order' if standing else None))
            # The earliest mathematical completion is not executable if the
            # seat cannot even perform the first manual action now. Do not
            # forecast when its workforce will recover.
            if manual and own['workers']<world.COSTS[manual][0]:
                fields[fid]['earliest_manual_harvest_round']=None
    if not obs.get('governor_inactive'):
        menu['decline_barter']=sorted(k for k,v in barter.items() if v['listed_accept'])
        menu['decline_freight']=sorted(k for k,v in freight.items() if v['listed_accept'])
    obs['affordances']={'version':version,'barter_offers':barter,'freight_offers':freight,
                       'pending_deliveries':pending,'own_fields':fields}
    return obs


def denial(obs,target,code,*,channel,order):
    if 'affordances' not in obs:return {}
    return {'reason_code':code,'private_to':[obs['seat']],
            'choice_id':target,'observed_listed':target in obs['targets'].get(order,[]),'channel':channel}


def barter_denial(obs,target,code):
    return denial(obs,target,code,channel='land_barter',order='accept')
