"""Authored true cross-basin port work, delayed civilian freight and arrival."""
import engine as e
CONFIG={'sea_tiles':['t-11-04','t-12-04'],
        'river_reaches':[{'from':'t-11-05','to':'t-11-06'}],
        'public_water_tiles':['t-11-04','t-12-04'],
        'public_port_sites':['t-10-04','t-13-04'],
        'disruptions':[{'turn':11,'edge':'sea:t-11-04@t-12-04'}]}
PLAN={
 1:{'a':('expand','t-07-04',2),'b':('expand','t-16-04',2)},
 2:{'a':('expand','t-08-04',2),'b':('expand','t-15-04',2)},
 3:{'a':('expand','t-09-04',2),'b':('expand','t-14-04',2)},
 4:{'a':('expand','t-10-04',2),'b':('expand','t-13-04',2)},
 5:{'a':('build_port','t-10-04@t-11-04',3),'b':('build_port','t-13-04@t-12-04',3)},
 6:{'a':('work_port','port-t-10-04',2),'b':('work_port','port-t-13-04',2)},
 7:{'a':('work_port','port-t-10-04',2),'b':('work_port','port-t-13-04',2)},
 8:{'a':('offer_freight','port-t-10-04@port-t-13-04',0)},
 9:{'b':('accept_freight','freight-008-a',0)},
}
def fixture():
    data=e.scenario_state(e.load_config(e.ROOT/'scenario-completion.json'))
    data.update(title='Working Lands • The Riven Crossing',turns=16,drought_turns=[],extended=True,transport=CONFIG)
    c=e.prepare(data);w=e.start(c);rs=[]
    for i in range(c['turns']):
        ds={}
        for s in e.SEATS:
            order,target,effort=PLAN.get(i+1,{}).get(s,('none','',0))
            n=w['seats'][s]['workers']
            ds[s]={'source':'scripted','attempts':[],'action':dict(order=order,target=target,effort=effort,
                farm=n-3-effort,wood=3,priority='Authored civilian freight',statement='Authored scenario decision.')}
        t=e.record(c,w,ds,i);w=t['after'];rs.append(t)
    r=e.make_replay(c,{s:'Authored fixture' for s in e.SEATS},rs,'scripted',
                   {'machine':'reference-host.local','purpose':'working ports, seasonal supply route, true cargo delay and single arrival'})
    e.verify(r)
    return r
if __name__=='__main__':
    r=fixture();e.write(r,e.ROOT/'replays'/'scripted-transport.json');print(r['replay_sha256'])
    for t in r['turns']:
        es=[(x['kind'],x['seat'],x.get('reason')) for x in t['events'] if x['kind'].startswith(('port','freight','transport'))]
        if es: print(t['turn'],es)
