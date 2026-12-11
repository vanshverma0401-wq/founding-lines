"""Paired no-provider replay of overlapping freight, local exchange, dues and debt."""
from copy import deepcopy
import engine
from municipal_customs_fixture import EDGE, PLAN as CUSTOMS_PLAN

def build(*, shock=True, freeze=True, restore_at=(), extra=None):
    """extra: optional {turn: {seat: (order, target, effort)}} added on top of the base plan."""
    sc=engine.scenario_state(engine.load_config())
    sc.update(title='Riven Vale • Coexisting fiscal promises',turns=36,drought_turns=[],
              extended=True,society=True,colonies=True,civic=True,market=True,
              finance=True,revenue=True,affordance_profile=1,barter_collateral=1,
              town_services={},municipal_customs=1,route_disruptions=[{'turn':14,'edge':EDGE}],
              contract_terms=[{'food':4,'timber':8}])
    if shock:
        sc['price_shocks']=[{'turn':28,'min_price':6}]
    if freeze:sc['credit_freeze_turns']=[29]
    cfg=engine.prepare(sc)
    plan=deepcopy(CUSTOMS_PLAN)
    for turn, commands in {
        16:{'a':('pledge_food','c@4:8',0)},
        24:{'b':('set_public_dues','dues-2',0),'d':('make_fuel','t-17-11',2)},
        25:{'a':('credit_fund','common-credit-pool',0),'b':('credit_fund','common-credit-pool',0),'d':('credit_fund','common-credit-pool',0)},
        27:{'c':('market_bid','fuel@4',0)},
        28:{'b':('credit_borrow','line-4',0),'d':('credit_borrow','line-4',0)},
        29:{'c':('credit_borrow','line-4',0),'d':('market_ask','fuel@4',0)},
        30:{'d':('credit_repay','loan-028-d',0)},
        33:{'b':('credit_repay','loan-028-b',0)},
    }.items():
        plan.setdefault(turn,{}).update(commands)
    for turn, commands in (extra or {}).items():
        plan.setdefault(turn,{}).update(commands)
    rows=[];w=engine.start(cfg)
    for i in range(cfg['turns']):
        if i in restore_at:w=engine.resume(cfg,rows)
        ds={}
        for s in engine.SEATS:
            order,target,effort=plan.get(i+1,{}).get(s,('none','',0))
            workers=w['seats'][s]['workers'];wood=min(3,workers-effort)
            ds[s]={'source':'scripted','attempts':[],
                   'action':dict(order=order,target=target,effort=effort,farm=workers-wood-effort,wood=wood,
                      priority='Authored fiscal isolation fixture',statement='Not a model choice.')}
        row=engine.record(cfg,w,ds,i);rows.append(row);w=row['after']
    r=engine.make_replay(cfg,{s:'Authored fixture' for s in engine.SEATS},rows,'scripted')
    if not engine.verify(r): raise ValueError('Fiscal replay failed verification')
    return r

def token_inventory(w):
    return (sum(v['tokens'] for v in w['market']['workshops'].values())+
            sum(v['escrow_tokens'] for v in w['market']['book'].values())+
            w['market']['public_levy']+w['finance']['pool_tokens']+
            sum(v['treasury']['tokens'] for v in w['revenue']['local'].values()))
