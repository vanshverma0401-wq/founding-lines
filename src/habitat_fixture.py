"""Authored trace: counted forest draw, declining habitat, paid regrowth."""
import engine as e

def fixture():
    base=e.scenario_state(e.load_config(e.ROOT/'scenario-completion.json'))
    raw=e.prepare(base);home=e.HOMES['a'];idx=e.byid(raw)
    grove='t-05-05'
    changes={k:'plains' for k in e.near(*home,3) if idx[k]['terrain']=='forest' and k!=grove}
    changes[grove]='forest'
    base.update(title='Working Lands • Wildwood Habitats',turns=11,drought_turns=[],
                terrain_overrides=changes,extended=True,resources=True,habitat=True)
    c=e.prepare(base);w=e.start(c);rs=[]
    plan={1:('expand','t-06-05',2),2:('expand',grove,2),4:('restore_habitat',grove,2),
          5:('protect_habitat',grove,1)}
    for i in range(c['turns']):
        ds={}
        for s in e.SEATS:
            kind,target,effort=plan.get(i+1,('none','',0)) if s=='a' else ('none','',0)
            n=w['seats'][s]['workers'];wood=min(7,n-effort) if s=='a' else 4
            ds[s]={'source':'scripted','attempts':[],'action':dict(order=kind,target=target,effort=effort,
               farm=n-effort-wood,wood=wood,priority='Authored land stewardship',statement='Fictional habitat exercise.')}
        t=e.record(c,w,ds,i);w=t['after'];rs.append(t)
    r=e.make_replay(c,{s:'Authored fixture' for s in e.SEATS},rs,'scripted',
                   {'machine':'reference-host.local','purpose':'paid habitat repair and finite forest inventory'})
    e.verify(r);return r

if __name__=='__main__':
    r=fixture();e.write(r,e.ROOT/'replays'/'scripted-habitat.json');print(r['replay_sha256'])
    for t in r['turns']:
        print(t['turn'], t['after']['habitat']['t-05-05'],t['after']['resources']['groves']['t-05-05'])
