"""Authored service chain built from ordinary civic and market decisions."""
import engine as e
ROAD='t-06-04@t-06-05'
COLONY='post-t-06-05'
PLAN=[('expand','t-06-05',2),('colonize',COLONY+'@a-hearth',3),
      ('work_colony',COLONY,2),('work_colony',COLONY,2),
      ('build_road',ROAD,2),('work_road',ROAD,2),('work_road',ROAD,2)]
PLAN+=([('make_fuel','t-06-04',2),('make_tools','t-06-04',3)]*4)
PLAN += [('make_fuel','t-06-04',2),('maintain_road',ROAD,1),
         ('install_hub','home-a',3),('install_mill',COLONY,2),('install_joinery',COLONY,2),
         ('maintain_road',ROAD,1),('repair_hub','hub-a',2),
         ('none','',0),('make_fuel','t-06-04',2),('none','',0),('maintain_road',ROAD,1)]
def fixture():
    data=e.scenario_state(e.load_config(e.ROOT/'scenario-completion.json'))
    data.update(title='Working Lands • Service Supply Cascade',turns=28,drought_turns=[],
                extended=True,society=True,civic=True,colonies=True,market=True,infrastructure={'shock_turns':[21]})
    c=e.prepare(data);w=e.start(c);ts=[]
    for i in range(c['turns']):
        ds={}
        for s in e.SEATS:
            order,target,effort=PLAN[i] if s=='a' and i<len(PLAN) else ('none','',0)
            n=w['seats'][s]['workers'];wood=min(4,n-effort)
            ds[s]={'source':'scripted','attempts':[],'action':dict(order=order,target=target,effort=effort,
                farm=n-wood-effort,wood=wood,priority='Authored civic service',statement='Fictional planning exercise.')}
        t=e.record(c,w,ds,i);w=t['after'];ts.append(t)
    r=e.make_replay(c,{s:'Authored fixture' for s in e.SEATS},ts,'scripted',
                   {'machine':'reference-host.local','purpose':'accountable production cascade and recovery'})
    e.verify(r);return r
if __name__=='__main__':
    r=fixture();e.write(r,e.ROOT/'replays'/'scripted-infrastructure.json');print(r['replay_sha256'])
    for t in r['turns']:
        es=[(x['kind'],x['seat'],x.get('reason')) for x in t['events'] if x['kind'].startswith(('service','mill','joinery','workshop','infrastructure','road_'))]
        if es:print(t['turn'],es)
