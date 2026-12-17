"""Controlled A02 spring permit and draw impact using two real plot ledgers."""
from copy import deepcopy
from pathlib import Path
import argparse
import engine

A='field-t-07-04'; C='field-t-07-05'
PLAN={
 1:{'a':('scout','t-06-06',1),'c':('expand','t-06-10',2)},
 2:{'a':('scout','t-06-09',1),'c':('expand','t-06-09',2)},
 3:{'a':('plant','t-07-04',2),'c':('expand','t-06-08',2)},
 4:{'a':('tend',A,2),'c':('expand','t-06-07',2)},
 5:{'a':('tend',A,2),'c':('expand','t-06-06',2)},
 6:{'a':('harvest',A,1),'c':('expand','t-07-06',2)},
 7:{'c':('expand','t-07-05',2)},
 8:{'a':('plant','t-07-04',2),'c':('plant','t-07-05',2)},
 9:{'a':('offer_water_access','c@spring-a',0),'c':('tend',C,2)},
 10:{'a':('tend',A,2),'c':('accept_water_access','water-009-a',0)},
 11:{'a':('tend',A,2),'c':('tend',C,2)},
 13:{'a':('harvest',A,1),'c':('harvest',C,1)},
 14:{'a':('plant','t-07-04',2),'c':('plant','t-07-05',2)},
 15:{'a':('tend',A,2),'c':('tend',C,2)},
 16:{'a':('tend',A,2),'c':('tend',C,2)},
 17:{'a':('harvest',A,1),'c':('harvest',C,1)},
 18:{'a':('restore_watershed','spring-a',2)},
 19:{'a':('plant','t-07-04',2)},
 20:{'a':('tend',A,2)},
 21:{'a':('tend',A,2)},
 22:{'a':('harvest',A,1)},
}


def fixture(without_consent=False, *, revoke_on=None, resume_at=()):
    data=engine.scenario_state(engine.load_config(engine.ROOT/'scenario-completion.json'))
    data.update(title='Riven Vale • Finite Spring Rights'+(' (no consent)' if without_consent else ''),
                turns=23,drought_turns=list(range(12,23)),extended=True,diplomacy=True,
                watershed_rights=True,terrain_overrides={'t-07-05':'plains'})
    c=engine.prepare(data); w=engine.start(c); records=[]
    if not c.get('watershed_rights'):raise RuntimeError('Watershed scenario flag did not survive validation')
    plan=deepcopy(PLAN)
    if without_consent:plan[10].pop('c')
    if revoke_on is not None:
        if revoke_on not in (12,13):raise ValueError('Choose a documented revocation round')
        plan.setdefault(revoke_on,{})['a']=('revoke_water_access','water-009-a',0)
    for i in range(c['turns']):
        if i in resume_at:w=engine.resume(c,records)
        ds={}
        for s in engine.SEATS:
            ob=engine.observe(c,w,s,i); n=ob['own']['workers']
            order,target,effort=plan.get(i+1,{}).get(s,('none','',0))
            farm=min(n-effort,8)
            ds[s]={'source':'scripted','attempts':[],
                  'action':dict(order=order,target=target,effort=effort,farm=farm,wood=n-farm-effort,
                                priority='Authored spring-rights test',statement='Scripted test rather than model behavior.')}
        row=engine.record(c,w,ds,i);records.append(row);w=row['after']
    r=engine.make_replay(c,{s:'Authored fixture' for s in engine.SEATS},records,'scripted',
                         {'machine':'reference-host.local','purpose':'finite water, consent and downstream crop effects'})
    engine.verify(r)
    return r


if __name__=='__main__':
    arg=argparse.ArgumentParser();arg.add_argument('--without-consent',action='store_true')
    arg.add_argument('--output',type=Path,default=engine.ROOT/'replays'/'scripted-watershed-rights.json')
    a=arg.parse_args();r=fixture(a.without_consent);engine.write(r,a.output);print(r['replay_sha256'])
    for t in r['turns']:
        es=[(e['kind'],e['seat'],e.get('reason'),e.get('result'),e.get('food')) for e in t['events']
            if e['kind'].startswith(('watershed','spring_draw','water_access','field_harvest','order_deferred','field_deferred'))]
        if es:print(t['turn'],es)
