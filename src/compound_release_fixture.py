"""Authored paired stress runs chaining water, freight, tariffs and household access."""
from argparse import ArgumentParser
from pathlib import Path

import engine as e
from economics_fixture import make_scenario

# Held-out integer seeds declared before simulation. Same authored orders within
# each exposure comparison, except the explicitly recorded early water-right choice.
SEEDS=(644102,918236)
CASES={
    'relief':{'priority':False,'closure':False,'tariff':False},
    'toll':{'priority':False,'closure':False,'tariff':True},
    'compound':{'priority':True,'closure':True,'tariff':True},
    'closure':{'priority':False,'closure':True,'tariff':True},
    'priority':{'priority':True,'closure':False,'tariff':True},
}
A='t-06-04';C='t-06-11';D='t-17-11'
# An east/west-local pair of payloads can reach this edge during the early leg.
CLOSED_EDGE='t-06-04@t-06-05'
OFFER='offer-004-c'
SETUP={
    1:{'a':('plant_cycle','t-07-04',2,7),'c':('plant_cycle','t-05-11',2,7),
       'b':('make_fuel','t-17-04',2,8),'d':('credit_fund','common-credit-pool',0,8)},
    2:{'c':('contribute_food',C,0,4)},
    3:{'c':('reserve_meals',C,0,8)},
    4:{'a':('granary','',3,8),'c':('offer_timber','a@6:3',0,5)},
    5:{'a':('accept',OFFER,0,8),'c':('establish_garden',C,2,5)},
    6:{'a':('begin_development','home-a@storeyard',2,8),'c':('credit_borrow','line-4',0,5),
       'b':('market_ask','fuel@2',0,8),'d':('market_bid','fuel@2',0,8)},
    7:{'a':('work_development','home-a',2,8),'c':('tend_garden',C,2,5),
       'b':('market_ask','fuel@5',0,8),'d':('market_bid','fuel@5',0,8)},
    8:{'a':('work_development','home-a',2,8),'c':('tend_garden',C,2,5),
       'b':('credit_borrow','line-4',0,8)},
    9:{'c':('build_sanitation',C,2,5),'d':('set_public_dues','dues-1',0,8)},
    10:{'c':('tend_garden',C,2,5)},
    11:{'c':('tend_garden',C,2,5),'b':('credit_repay','loan-008-b',0,8)},
    14:{'a':('maintain_development','home-a',1,8)},
    16:{'c':('contribute_food',C,0,3)},
}

def make(seed,case):
    setup=CASES[case]
    d=make_scenario(seed,interrupted=False)
    d.update(title='Held-out compound regional stress',turns=30,
             founding={'workers':12,'food':16,'timber':8,'capacity':24},
             extended=True,society=True,market=True,revenue=True,ecology=True,welfare=True,
             generations=True,vital_records=True,finance=True,
             drought_turns=[3,12,19,20,22],credit_freeze_turns=[6],
             terrain_overrides={e.tile_id(x,y):'plains' for x in (6,17) for y in range(5,11)},
             price_shocks=[{'turn':6,'min_price':5}],
             route_disruptions=[{'turn':6,'edge':CLOSED_EDGE}] if setup['closure'] else [])
    d['economic_play']['development_roles']=True
    return d


def run(seed,case):
    exposure=CASES[case]
    c=e.prepare(make(seed,case)); w=e.start(c); rows=[]
    # The published charter's base leg durations, not engine future knowledge.
    from economics import route
    planned_eta=5+sum(route(c,'a','c')[1])
    if planned_eta!=19:
        raise ValueError('predeclared fixed shock date requires the equal 14-turn charter')
    for i in range(c['turns']):
        t=i+1;decisions={}
        for s in e.SEATS:
            order,target,effort,farm=SETUP.get(t,{}).get(s,('none','',0,5 if s=='c' else 8))
            if t==2 and s=='a' and exposure['priority']:
                order,target,effort='water_priority','basin-ac',0
            if t==12 and s=='c':
                if exposure['tariff']:
                    order,target,effort='set_customs','customs-50',0
                farm=7
            if s=='c' and t in (17,18):
                farm=0 if t==17 else 3
            if s=='c' and t in (19,20,22):
                farm=11
            if s=='c' and t>=23:
                farm=8
            workers=w['seats'][s]['workers'];effort=min(effort,workers)
            farm=min(farm,workers-effort)
            decisions[s]={'source':'scripted','attempts':[],'action':{
                'order':order,'target':target,'effort':effort,'farm':farm,'wood':workers-farm-effort,
                'priority':'Authored stress control','statement':'No model inference; authored equal-intent schedule.'}}
        row=e.record(c,w,decisions,i); rows.append(row); w=row['after']
    r=e.make_replay(c,{s:'Authored stress control' for s in e.SEATS},rows,'scripted',
        {'machine':'reference-host.local','purpose':'held-out combined river and delivery shocks',
        'case':case,'seed':seed,'exposures':dict(exposure),'published_eta':planned_eta})
    e.verify(r)
    return r


def summary(r):
    at=lambda t:r['turns'][t-1]
    def evs(t,kind,s):
        return [q for q in at(t)['events'] if q['kind']==kind and q['seat']==s]
    w=r['turns'][-1]['after']
    crop=lambda s:evs(3,'field_harvested',s)[0]['food']
    return {'replay':r['replay_sha256'],'seed':r['runtime']['seed'],'case':r['runtime']['case'],
            'crop_yield_a_c':[crop('a'),crop('c')],
            'freight_status':w['civic']['cargo'][OFFER]['status'],
            'arrival_unmet_c':evs(19,'meals','c')[0]['unfed'],
            'arrival_regional_treasury_c':at(19)['after']['revenue']['local']['c']['treasury']['food'],
            'arrival_public_used_c':evs(19,'meals','c')[0]['public_food'],
            'arrival_reserve_c':at(19)['after']['civic']['reserves']['c']['food'],
            'arrival_strain_c':at(19)['after']['ecology']['services']['c']['strain'],
            'arrival_household_strain_c':{k:q['strain'] for k,q in at(19)['after']['welfare']['c']['cohorts'].items()},
            'ending_births_c':w['vital_records']['c']['births'],
            'arrival_due_turn_c':w['civic']['cargo'][OFFER]['eta_turn'],
            'new_credit_opened_by_c_under_freeze':bool(at(6)['observations']['c']['targets']['credit_borrow']),
            'supported_household_variety_turn8_c':bool(evs(8,'variety_distributed','c')),
            'turn_20_workers_c':at(20)['after']['seats']['c']['workers'],
            'terminal_unfed_c':w['seats']['c']['unfed_total'],
            'terminal_population_c':w['seats']['c']['population'],
            'arrival_customs_count':sum(z['assessment'] in w['revenue']['assessments'] for z in evs(19,'customs_assessed','c')),
            'refused_low_price':sum(len(evs(t,'order_deferred',s)) for t in (6,) for s in ('b','d')),
            'ending_credit_b':w['finance']['loans'].get('loan-008-b',{}).get('status')}


if __name__=='__main__':
    import json
    p=ArgumentParser();p.add_argument('--output-dir',type=Path)
    p.add_argument('--seed',type=int,choices=SEEDS); p.add_argument('--case',choices=CASES)
    a=p.parse_args()
    out=[]
    for seed in (a.seed,) if a.seed else SEEDS:
        for key in (a.case,) if a.case else CASES:
            r=run(seed,key); out.append(summary(r))
            if a.output_dir:
                a.output_dir.mkdir(parents=True,exist_ok=True)
                e.write(r,a.output_dir/f'compound-{seed}-{key}.json')
    print(json.dumps(out,indent=2,sort_keys=True))
