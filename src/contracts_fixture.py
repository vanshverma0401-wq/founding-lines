"""Authored counters with two differently-sized contractual cargo pairs."""
import engine as e
from civic_fixture import SCHEDULE, EDGE
from contracts import DEFAULT_TERMS
from copy import deepcopy

def run():
    data=e.scenario_state(e.load_config())
    data.update(title='Working Lands • Negotiated Barter',extended=True,civic=True,turns=34,drought_turns=[3,12],
                route_disruptions=[{'turn':10,'edge':EDGE}],contract_terms=[dict(food=f,timber=t) for f,t in DEFAULT_TERMS])
    c=e.prepare(data);w=e.start(c);rs=[];sc=deepcopy(SCHEDULE)
    sc[7]['a']=('offer_food','c@2:1',0)
    sc[8]['c']=('offer_timber','a@6:3',0)
    sc[9]['a']=('accept','offer-008-c',0)
    sc[10]['a']=('offer_food','c@8:4',0)
    for i in range(c['turns']):
        ds={}
        for s in e.SEATS:
            o,k,eff=sc.get(i+1,{}).get(s,('none','',0));n=w['seats'][s]['workers'];farm=0 if s=='b' and i<4 else min(8,n-eff)
            ds[s]={'source':'scripted','attempts':[],'action':{'order':o,'target':k,'effort':eff,
                    'farm':farm,'wood':n-eff-farm,'priority':'Authored negotiations','statement':'Scripted testing only.'}}
        t=e.record(c,w,ds,i);w=t['after'];rs.append(t)
    r=e.make_replay(c,{s:'Authored fixture' for s in e.SEATS},rs,'scripted',
                   {'machine':'reference-host.local','purpose':'exact scoped counteroffer goods, closure refund and arrival'})
    e.verify(r);return r

if __name__=='__main__':
    r=run();e.write(r,e.ROOT/'replays'/'scripted-negotiated.json');print(r['replay_sha256'])
    for t in r['turns']:
        ev=[(v['kind'],v['seat'],v.get('terms'),v.get('reason')) for v in t['events'] if v['kind'] in
            ('offer_posted','cargo_dispatched','cargo_failed','cargo_delivered','order_deferred')]
        if ev:print(t['turn'],ev)
