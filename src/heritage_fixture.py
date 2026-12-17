"""Authored invented languages and working interpretation through a private archive."""
import engine as e
PLAN={1:{'a':('archive_practice','practice-a-hearth',2),'c':('commission_art','c-hearth',2)},
      2:{'a':('scout','t-06-06',1),'c':('schedule_gathering','work-c-hearth',1)},
      3:{'a':('scout','t-06-09',1)},
      4:{'a':('share_practice','practice-a-hearth@c',1)},
      7:{'c':('start_interpretation','practice-x-a-c-004',2)},
      8:{'c':('work_interpretation','practice-x-a-c-004',2)},
      9:{'c':('work_interpretation','practice-x-a-c-004',2)},
      10:{'c':('read_interpretation','practice-a-hearth',1)},
      12:{'c':('retire_gathering','work-c-hearth',0)}}
def fixture():
    data=e.scenario_state(e.load_config(e.ROOT/'scenario-completion.json'))
    data.update(title='Working Lands • Voices and Memory',turns=14,drought_turns=[],
                extended=True,society=True,diplomacy=True,culture=True,heritage=True)
    c=e.prepare(data);w=e.start(c);ts=[]
    for i in range(c['turns']):
        ds={}
        for s in e.SEATS:
            order,target,effort=PLAN.get(i+1,{}).get(s,('none','',0));n=w['seats'][s]['workers'];farm=min(8,n-effort)
            ds[s]={'source':'scripted','attempts':[],'action':dict(order=order,target=target,effort=effort,
                farm=farm,wood=n-effort-farm,priority='Authored creative exercise',statement='Invented voices, never a real-world culture model.')}
        t=e.record(c,w,ds,i);w=t['after'];ts.append(t)
    r=e.make_replay(c,{s:'Authored fixture' for s in e.SEATS},ts,'scripted',
                   {'machine':'reference-host.local','purpose':'cultural continuity, actual interpreter work and recorded voluntary attendance'})
    e.verify(r);return r
if __name__=='__main__':
    r=fixture();e.write(r,e.ROOT/'replays'/'scripted-heritage.json');print(r['replay_sha256'])
    for t in r['turns']:
        es=[(x['kind'],x['seat'],x.get('reason')) for x in t['events'] if x['kind'].startswith(('art','heritage','ceremonial','interpretation','practice'))]
        if es:print(t['turn'],es)
