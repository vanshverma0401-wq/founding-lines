"""Combined authored civic continuity fixture. All commands are fictional/scripted."""
from __future__ import annotations
import argparse
from copy import deepcopy
from pathlib import Path
import engine
import politics

PLAN={
 1:{'a':('scout','t-08-04',1),'c':('recruit','t-06-11',3)},
 2:{'a':('scout','t-10-04',1),'c':('train','group-c-001',2)},
 3:{'a':('scout','t-13-04',1),'c':('train','group-c-001',2)},
 4:{'a':('scout','t-16-04',1),'c':('move','group-c-001@t-06-10',1)},
 5:{'a':('scout','t-06-06',1),'c':('move','group-c-001@t-06-09',1)},
 6:{'a':('scout','t-06-09',1),'c':('scout','t-06-09',1)},
 7:{'a':('propose_accord','b@c',0),'c':('scout','t-06-06',1)},
 8:{'a':('expand','t-06-05',2),'b':('ratify_accord','accord-007-abc',0),'c':('ratify_accord','accord-007-abc',0)},
 9:{s:('pooled_contribution','accord-007-abc',0) for s in 'abc'},
 10:{'a':('expand','t-06-06',2),'c':('move','group-c-001@t-06-08',1)},
 11:{'a':('assign_delegation','t-06-06',1),'b':('pooled_contribution','accord-007-abc',0),'c':('move','group-c-001@t-06-07',1)},
 12:{'a':('petition_review','accord-007-abc',0),'c':('declare_rivalry','a',0)},
 13:{'a':('expand','t-06-07',2),'b':('review_petition','petition-012-a',0),
     'c':('contest','group-c-001@t-06-06',3),'d':('review_petition','petition-012-a',0)},
 14:{'a':('propose_terms','c@peace-3',0),'c':('fund_recovery','t-06-06',2)},
 15:{'a':('confirm_recovery_pact','c',0),'c':('accept_terms','terms-014-a',0)},
 16:{'c':('confirm_recovery_pact','a',0)},
 17:{'c':('council_fund','council-c',0)},
 18:{'c':('council_propose','council-c@open_access',0)},
 19:{'a':('declare_rivalry','c',0),'b':('pooled_contribution','accord-007-abc',0),
     'c':('contest','group-c-001@t-06-07',3)},
 20:{'a':('propose_migration','@c',1)},
 21:{'c':('council_enact','council-c-018',2)},
 22:{'c':('accept_migration','@c-hearth',0)},
 24:{'a':('pooled_contribution','accord-007-abc',0)},
 27:{'c':('pooled_contribution','accord-007-abc',0)},
}


def fixture(variant='main'):
    if variant not in ('main','unratified','withdrawn'):
        raise ValueError('Unknown authored branch')
    sc=engine.scenario_state(engine.load_config(engine.ROOT/'scenario-completion.json'))
    sc.update(title='Riven Vale • Coalition and Civic Continuity'+(' · '+variant if variant!='main' else ''),
              turns=30,drought_turns=[12],extended=True,diplomacy=True,
              politics=True,accords=True,recovery=True,society=True,generations=True,
              institutions=True,migration=True,heritage=True,culture=True)
    c=engine.prepare(sc);w=engine.start(c);rows=[]
    plan=deepcopy(PLAN)
    if variant=='unratified':
        del plan[8]['c']
    if variant=='withdrawn':
        plan[22]['a']=('cancel_migration','move-a-c-020',0)
    for i in range(c['turns']):
        ds={}
        for s in engine.SEATS:
            obs=engine.observe(c,w,s,i)
            order,target,effort=plan.get(i+1,{}).get(s,('none','',0))
            if not politics.is_active(w,s):
                ds[s]=politics.inactive_decision(obs);continue
            if order in ('propose_migration','accept_migration'):
                keys=[x for x in obs['targets'][order] if x.endswith(target)]
                if keys:target=keys[0]
            n=obs['own']['workers']; farm=min(n-effort,max(8,n*3//4))
            if i+1 in c['drought_turns']:farm=n-effort
            if (s=='b' and 16<=i+1<=19) or (s=='c' and 17<=i+1<=20):farm=0
            ds[s]={'source':'scripted','attempts':[],
                   'action':dict(order=order,target=target,effort=effort,farm=farm,wood=n-farm-effort,
                                 priority='Authored civic evidence',
                                 statement='Authored test; this is not a model choice.')}
        entry=engine.record(c,w,ds,i);rows.append(entry);w=entry['after']
    r=engine.make_replay(c,{s:'Authored fixture' for s in engine.SEATS},rows,'scripted',
                         {'machine':'reference-host.local','purpose':'combined fictional civic and coalition evidence'})
    engine.verify(r)
    return r


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--variant',default='main',choices=('main','unratified','withdrawn'))
    p.add_argument('--output',type=Path,default=engine.ROOT/'replays'/'scripted-coalition-release.json')
    a=p.parse_args();r=fixture(a.variant);engine.write(r,a.output);print(r['replay_sha256'])
    for t in r['turns']:
        key=[(x['seat'],x['kind'],x.get('reason')) for x in t['events'] if x['kind'].startswith((
             'accord','civic','civilian','recovery','migration','council','negotiated','board','order_deferred','politics_','contested'))]
        if key:print(t['turn'],key)


if __name__=='__main__':main()
