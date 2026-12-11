"""Detached two-seed fixture: crop receipts, meals and post-consent housing diverge."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import engine as e
import household_stress_fixture as h


def require(ok,why):
    if not ok:raise ValueError(why)


def event(t,kind,seat):
    rows=[x for x in t['events'] if x['kind']==kind and x['seat']==seat]
    require(len(rows)==1,f'missing or duplicate {kind} in T{t["turn"]}:{seat}')
    return rows[0]


def run(seed,crop):
    raw=h.config(seed,'shock')
    raw.update(economic_play={})
    cfg=e.prepare(raw); w=e.start(cfg); turns=[]
    for i in range(cfg['turns']):
        n=i+1;ds={}
        for s in e.SEATS:
            order,target,effort=h.PLAN.get(n,{}).get(s,('none','',0))
            if s=='c' and n==5:order,target=('plant_cycle','t-07-11') if crop else ('none','')
            workers=w['seats'][s]['workers'];effort=min(effort,workers)
            desired=({1:0,2:0,3:8,4:8,5:8,6:5,7:3,8:4,9:6}.get(n,8) if s=='c' else 8)
            farm=min(desired,workers-effort)
            ds[s]={'source':'scripted','attempts':[],'action':dict(order=order,target=target,effort=effort,
                farm=farm,wood=workers-effort-farm,priority='Authored crop welfare comparison',
                statement='Matched scripted calibration; no inference call.')}
        t=e.record(cfg,w,ds,i);turns.append(t);w=t['after']
    r=e.make_replay(cfg,{s:'Authored only' for s in e.SEATS},turns,'scripted')
    require(e.verify(r),'Logical replay or deterministic tree mismatch')
    return r


def check_people(r):
    for t in r['turns']:
        a,b=t['after'],t['before'];seen=set()
        pop,workers,shelter=Counter(),Counter(),Counter()
        for x in t['events']:
            v=x.get('deltas',{})
            pop[x['seat']]+=v.get('population',0)
            workers[x['seat']]+=v.get('workers',0)
            shelter[x['seat']]+=v.get('shelter',0)
        for s in e.SEATS:
            v,u=a['seats'][s],b['seats'][s]
            resident_ids=set(a['generations'][s]['residents'])
            require(len(resident_ids)==v['population']==sum(g['population'] for g in a['society'][s]['cohorts'].values()),'Census mismatch')
            require(not resident_ids&seen,'Duplicated person')
            seen|=resident_ids
            require((v['population']-u['population'],v['workers']-u['workers'],v['shelter']-u['shelter'])==
                  (pop[s],workers[s],shelter[s]),'Unbooked people, labor or housing')
            require(v['shelter']-v['population']-v['lodging_used']==v['open_lodging']>=0,'Shelter overbooked')


def audit(a,b):
    require(a['scenario_sha256']==b['scenario_sha256'] and a['turns'][:4]==b['turns'][:4],'Nonmatched scenario or prefix')
    l,r=a['turns'],b['turns']
    for s in e.SEATS:
        for x,y in zip(l,r):
            q=dict(x['decisions'][s]['action']);p=dict(y['decisions'][s]['action'])
            if s=='c' and x['turn']==5:
                require(q['order']=='none' and p['order']=='plant_cycle','Unexpected treatment')
                require(p['target'] in y['observations'][s]['targets']['plant_cycle'],'Unavailable crop')
            if x['turn']<=8:
                require({k:q[k] for k in ('farm','wood','effort')}=={k:p[k] for k in ('farm','wood','effort')},'Authored labor differed through outcome')
            if (x['turn'],s)!=(5,'c'):
                require((q['order'],q['target'])==(p['order'],p['target']),'Another main-order treatment changed')
    plant=event(r[4],'field_planted','c');tend=event(r[5],'field_tended','c');harvest=event(r[6],'field_harvested','c')
    require(plant['deltas']=={'timber':-1} and tend['standing'] and harvest['standing'] and harvest['deltas']=={'food':12},
            'Expected distinct crop investment, work and food receipt')
    for rows,want in ((l,['household_meals_unmet','private_arrival_stock']),
                      (r,['home_shelter_full','cohort_shelter_full'])):
        consent=rows[6];t=rows[7];state=t['after']
        require(h.REQUEST+'@c-hearth' in consent['observations']['c']['targets']['accept_migration'] and
                consent['after']['migration']['requests'][h.REQUEST]['status']=='scheduled','Both variants need real consent')
        require(t['harvest']==1,'Expected exactly one matched drought outcome')
        fail=event(t,'migration_failed','a')
        require(fail['failure_codes']==want and fail['private_to']==['a','c'] and fail['deltas']=={'timber':1},'Wrong failure cause, refund or audience')
        require(h.REQUEST not in t['observations']['b']['migration']['requests'] and h.MIGRANT not in state['generations']['c']['residents'],
                'Hidden request or a failed person arrived')
        require(state['migration']['requests'][h.REQUEST]['timber_escrow']==0,'Escrow left after failure')
    t7_food=[]
    for rows in (l,r):
        for frame in rows[6:8]:
            production=event(frame,'production','c')['food']
            meals=event(frame,'meals','c')['food']
            crop_food=sum(x.get('food',0) for x in frame['events'] if x['kind']=='field_harvested' and x['seat']=='c')
            end=frame['after']['seats']['c']['food']
            require(frame['before']['seats']['c']['food']+production+crop_food-meals==end,'T7/T8 crop/meal stock did not reconcile')
            if frame['turn']==7:t7_food.append({'direct':production,'plot':crop_food,'remaining_after_meals':end})
    require([event(t[7],'meals','c')['unfed'] for t in (l,r)]==[2,0],'Harvest did not remove meal failures')
    require(event(r[7],'vital_birth','c')['deltas']['population']==1,'Crop branch did not consume remaining habitation as recorded')
    finals=[]
    for rec in (a,b):
        check_people(rec)
        cfg=e.prepare(rec['scenario'])
        state=e.resume(cfg,json.loads(json.dumps(rec['turns'][:7])))
        require(state['migration']['requests'][h.REQUEST]['status']=='scheduled','Restore not during pending arrival')
        for old in rec['turns'][7:]:
            row=e.record(cfg,state,old['decisions'],old['turn']-1)
            require(row==old,'Mid-journey restore differs')
            state=row['after']
        finals.append(e.digest(state))
    return {'seed':b['scenario']['seed'],'scenario_sha256':b['scenario_sha256'],'shared_prefix_rounds':4,
            'continued_from_serialized_round':7,'turns_per_variant':len(r),'replay_sha256':[a['replay_sha256'],b['replay_sha256']],
            'terminal_sha256':finals,'harvest_food':12,'t7_c_reconciled_stock':t7_food,'t8_unfed':[2,0],'t8_arrival_food':[
                t[7]['after']['seats']['c']['food'] for t in (l,r)],
            't8_open_lodging':[t[7]['after']['seats']['c']['open_lodging'] for t in (l,r)],
            'outcome':'Crop removed food failure but did not guarantee arrival; one recorded birth used the remaining lodging in this branch.'}


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('output',type=Path)
    x=p.parse_args().output;x.mkdir(parents=True,exist_ok=True)
    reports=[]
    for seed in h.SEEDS:
        a,b=run(seed,False),run(seed,True);q=audit(a,b)
        q['recordings']={}
        for label,data in (('no-field',a),('crop',b)):
            f=x/f'crop-relief-{seed}-{label}.json';e.write(data,f)
            q['recordings'][label]={'file':f.name,'sha256':hashlib.sha256(f.read_bytes()).hexdigest()}
        reports.append(q)
    print(json.dumps({'scope':'Matched authored counterfactual, no model inference or generalization','runs':reports},indent=2))
