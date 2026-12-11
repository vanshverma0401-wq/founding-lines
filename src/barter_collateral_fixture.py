"""Same-start authored escrow alternatives, exact stock and replay evidence."""
from host_policy import studio_host_allowed
import argparse
import json
from pathlib import Path
import socket

import economics_fixture
import engine

def scenario(civic=False,closure=False):
    if civic:
        raw=economics_fixture.make_scenario(interrupted=False)
        raw.update(turns=22,drought_turns=[])
        if closure:raw['route_disruptions']=[{'turn':3,'edge':'t-06-04@t-06-05'}]
    else:
        raw=engine.scenario_state(engine.load_config())
        raw.update(extended=True,turns=10,drought_turns=[])
    raw['founding']['food']=4
    raw.update(affordance_profile=1,barter_collateral=1)
    return engine.prepare(raw)


def choose(w,s,order='none',target='',farm=0,effort=0):
    n=w['seats'][s]['workers']
    return {'source':'scripted','attempts':[],
       'action':{'order':order,'target':target,'farm':min(farm,n-effort),'wood':n-min(farm,n-effort)-effort,
                 'effort':effort,'priority':'Authored paid offer test','statement':'Engineering fixture, not model behavior.'}}


def row(c,w,order=None):
    d={s:choose(w,s,*(order or {}).get(s,())) for s in engine.SEATS}
    return engine.record(c,w,d,w['turn'])


def event(r,kind,oid=None):
    return [x for x in r['events'] if x['kind']==kind and (oid is None or (x.get('offer') or x.get('cargo'))==oid)]


def totals(w):
    found={k:sum(s[k] for s in w['seats'].values()) for k in ('food','timber')}
    for o in w['offers']:
        p=o.get('collateral')
        if p:found[p['good']]+=p['amount']
    for x in w.get('civic',{}).get('cargo',{}).values():
        if x['status']=='traveling':
            for k in found:found[k]+=x[k]
    return found


def reconcile(t):
    """Reconcile global stock changes including pending and in-transit escrow."""
    pending=totals(t['before'])
    for e in t['events']:
        k=e['kind']
        if k=='production':
            for g in pending:pending[g]+=e[g]
        if k=='meals':pending['food']-=e['food']
        if k=='overflow':pending['food']-=e['food_lost']
        if k=='spoilage':pending['food']-=e['food_lost']
    if pending!=totals(t['after']):
        raise AssertionError(f'Global stock failed in round {t["turn"]}: {pending} != {totals(t["after"])}')


def run(case):
    if case not in {'accept','decline','wait','disrupted','unfunded'}:raise ValueError('Unknown contrast')
    c=scenario(civic=True,closure=case=='disrupted')
    w=engine.start(c);rows=[];flow=[]
    actions={0:{'a':('offer_food' if case=='unfunded' else 'pledge_food','c@4:2')}}
    if case!='wait':actions[1]={'c':('decline_barter' if case=='decline' else 'accept','offer-001-a')}
    interesting={'offer_posted','offer_expired','barter_collateral_reserved','barter_collateral_released',
                 'barter_declined','cargo_dispatched','cargo_delivered','cargo_failed','order_deferred'}
    for i in range(c['turns']):
        t=row(c,w,actions.get(i));reconcile(t);rows.append(t);w=t['after']
        flow.extend({'round':i+1,**e} for e in t['events'] if e['kind'] in interesting)
    r=engine.make_replay(c,{s:'Authored collateral fixture' for s in engine.SEATS},rows,'scripted')
    engine.verify(r)
    return r,{'replay_sha256':r['replay_sha256'],'initial_state_sha256':engine.digest(r['initial']),
              'scenario_sha256':r['scenario_sha256'],'stock_turns_reconciled':len(rows),'events':flow}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--receipt',type=Path);p.add_argument('--replay-dir',type=Path)
    args=p.parse_args()
    host=socket.gethostname()
    if not studio_host_allowed(host):raise SystemExit('Use Mac Studio')
    report={'host':host,'purpose':'Authored choices and exact restart/accounting evidence, not inferred model behavior','cases':{}}
    for case in ('accept','decline','wait','disrupted','unfunded'):
        r,meta=run(case);report['cases'][case]=meta
        if args.replay_dir:engine.write(r,args.replay_dir/f'{case}.json')
    text=json.dumps(report,sort_keys=True,indent=2)+'\n'
    if args.receipt:args.receipt.parent.mkdir(parents=True,exist_ok=True);args.receipt.write_text(text)
    else:print(text,end='')


if __name__=='__main__':main()
