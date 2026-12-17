"""Authored equal-meal exercise with different fictional variety access."""
import engine as e
PLAN={
 1:{'a':('establish_garden','t-06-04',2),'b':('establish_garden','t-17-04',2),'c':('build_sanitation','t-06-11',2)},
 2:{'a':('tend_garden','t-06-04',2),'b':('tend_garden','t-17-04',2)},
 3:{'a':('tend_garden','t-06-04',2),'b':('tend_garden','t-17-04',2)},
 4:{'a':('tend_garden','t-06-04',2),'b':('variety_policy','hold',0)},
 5:{'a':('tend_garden','t-06-04',2),'b':('tend_garden','t-17-04',2)},
 6:{'b':('tend_garden','t-17-04',2)},
}
def fixture():
    data=e.scenario_state(e.load_config(e.ROOT/'scenario-completion.json'))
    data.update(title='Working Lands • Variety Garden',turns=11,drought_turns=[6],
                extended=True,society=True,ecology=True,welfare=True)
    c=e.prepare(data);w=e.start(c);ts=[]
    for i in range(c['turns']):
        ds={}
        for s in e.SEATS:
            order,target,effort=PLAN.get(i+1,{}).get(s,('none','',0));n=w['seats'][s]['workers'];farm=min(8,n-effort)
            ds[s]={'source':'scripted','attempts':[],'action':dict(order=order,target=target,farm=farm,
                wood=n-effort-farm,effort=effort,priority='Authored household check',statement='Fictional service index only.')}
        t=e.record(c,w,ds,i);w=t['after'];ts.append(t)
    r=e.make_replay(c,{s:'Authored fixture' for s in e.SEATS},ts,'scripted',
                   {'machine':'reference-host.local','purpose':'separate variety stock vs food, access and sanitation proxy'})
    e.verify(r);return r
if __name__=='__main__':
    r=fixture();e.write(r,e.ROOT/'replays'/'scripted-welfare.json');print(r['replay_sha256'])
    for t in r['turns']:
        es=[(x['kind'],x['seat']) for x in t['events'] if x['kind'] in ('garden_established','garden_tended','garden_harvested','variety_distributed','variety_spoiled')]
        if es:print(t['turn'],es)
