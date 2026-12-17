"""Authored full geography-gated third-party dispute resolution scenario."""
import engine as e
PLAN={
 1:{'a':('scout','t-08-04',1),'c':('scout','t-08-11',1)},
 2:{'a':('scout','t-10-04',1),'c':('scout','t-10-11',1)},
 3:{'a':('scout','t-13-04',1),'c':('scout','t-13-11',1)},
 4:{'a':('scout','t-16-04',1),'c':('scout','t-16-11',1)},
 5:{'a':('scout','t-06-06',1),'c':('scout','t-16-08',1)},
 6:{'a':('scout','t-06-09',1),'c':('scout','t-16-05',1)},
 7:{'a':('offer_covenant','c@6:2',0)},
 8:{'c':('accept_covenant','covenant-007-a',0)},
 10:{'c':('request_arbitration','covenant-007-a@9@b',0)},
 11:{'a':('consent_arbitration','arbitration-010-c',0),'c':('consent_arbitration','arbitration-010-c',0)},
 12:{'b':('decide_arbitration','arbitration-010-c@4',0),'d':('decide_arbitration','arbitration-010-c@4',0)},
}
def fixture():
    raw=e.scenario_state(e.load_config());raw.update(title='Working Lands • Consented Review',extended=True,diplomacy=True,
                  turns=14,drought_turns=[],covenant_terms=[dict(food=6,turns=2)],arbitration={})
    c=e.prepare(raw);w=e.start(c);ts=[]
    for i in range(c['turns']):
        ds={}
        for s in e.SEATS:
            k,t,eff=PLAN.get(i+1,{}).get(s,('none','',0));n=w['seats'][s]['workers']
            ds[s]={'source':'scripted','attempts':[],'action':dict(order=k,target=t,effort=eff,
                 farm=n-eff-2,wood=2,priority='Authored civic review',statement='Fictional procedure exercise.')}
        t=e.record(c,w,ds,i);w=t['after'];ts.append(t)
    r=e.make_replay(c,{s:'Authored fixture' for s in e.SEATS},ts,'scripted',
                   {'machine':'reference-host.local','purpose':'private negotiation, actual breach and independently authorized settlement'})
    e.verify(r);return r
if __name__=='__main__':
    r=fixture();e.write(r,e.ROOT/'replays'/'scripted-arbitration.json');print(r['replay_sha256'])
    for t in r['turns']:
        rows=[(x['kind'],x['seat'],x.get('reason')) for x in t['events'] if x['kind'].startswith(('covenant','arbitration','order'))]
        if rows:print(t['turn'],rows)
