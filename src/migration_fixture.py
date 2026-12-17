"""Authored actual two-party resident relocation with no net population fabrication."""
import argparse
import engine as e

def fixture(cancel=False):
    sc=e.scenario_state(e.load_config(e.ROOT/'scenario-completion.json'))
    sc.update(title='Working Lands • Civilian Relocation'+(' (withdrawn)' if cancel else ''),
              turns=13,drought_turns=[],extended=True,society=True,generations=True,diplomacy=True,
              institutions=True,migration=True,culture=True,heritage=True)
    c=e.prepare(sc);w=e.start(c);ts=[]
    plan={1:{'a':('scout','t-06-06',1),'c':('council_fund','council-c',0)},
          2:{'a':('scout','t-06-09',1),'c':('council_propose','council-c@open_access',0)},
          7:{'a':('propose_migration','@c',1),'c':('council_enact','council-c-002',2)},
          8:{'c':('accept_migration','@c-hearth',0)}}
    if cancel:plan[8]['a']=('cancel_migration','',0)
    for i in range(c['turns']):
        ds={}
        for s in e.SEATS:
            o,k,ef=plan.get(i+1,{}).get(s,('none','',0))
            if o.endswith('_migration'):
                visible=e.observe(c,w,s,i)
                options=[v for v in visible['targets'][o] if v.endswith(k)]
                if options:k=options[0]
            n=w['seats'][s]['workers'];fa=min(0 if s=='c' and i<3 else 8,n-ef)
            ds[s]={'source':'scripted','attempts':[],'action':dict(order=o,target=k,effort=ef,
                   farm=fa,wood=n-ef-fa,priority='Authored civic relocation',statement='Authored scenario exercise.')}
        t=e.record(c,w,ds,i);w=t['after'];ts.append(t)
    r=e.make_replay(c,{s:'Authored fixture' for s in e.SEATS},ts,'scripted',
                   {'machine':'reference-host.local','purpose':'recognizable resident identity, stable housing and explicit voluntary terms'})
    e.verify(r);return r
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--cancel',action='store_true');a=p.parse_args();r=fixture(a.cancel)
    e.write(r,e.ROOT/'replays'/('scripted-migration-cancelled.json' if a.cancel else 'scripted-migration.json'));print(r['replay_sha256'])
    for t in r['turns']:
        ev=[(x['kind'],x['seat'],x.get('text')) for x in t['events'] if x['kind'].startswith('migration')]
        if ev:print(t['turn'],ev)
