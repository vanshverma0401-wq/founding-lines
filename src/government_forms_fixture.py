"""Authored constitution change and an exact policy-outcome comparison."""
from copy import deepcopy
from pathlib import Path
import argparse
import engine

PLAN={
 1:{'a':('nominate_delegate','a-hearth',0)},
 2:{'a':('expand','t-06-05',2)},
 5:{'a':('propose_civic_form','equal_wards',0)},
 6:{'a':('nominate_delegate','a-hearth',0)},
 8:{'a':('ration_policy','reserve_first',0)},
 10:{'c':('propose_civic_form','equal_wards',0)},
 11:{'a':('nominate_delegate','a-hearth',0)},
 16:{'a':('nominate_delegate','a-hearth',0)},
 17:{'a':('nominate_delegate','a-river',0)},
 20:{'a':('register_title','t-06-05@commons',1)},
 21:{'a':('plant','t-06-05',2)},
}


def fixture(withdrawn=False,legacy=False):
    data=engine.scenario_state(engine.load_config(engine.ROOT/'scenario-completion.json'))
    data.update(title='Riven Vale • Constitutional Weights'+(' (withdrawn)' if withdrawn else ''),
                turns=22,drought_turns=[],extended=True,society=True,institutions=True,jurisdiction=True)
    if not legacy:data['government_forms']=True
    c=engine.prepare(data);w=engine.start(c);records=[];plan=deepcopy(PLAN)
    if withdrawn:plan[6]['a']=('withdraw_civic_form','form-005-a',0);plan[7]={'a':('nominate_delegate','a-hearth',0)}
    if legacy:del plan[5];del plan[10]
    for i in range(c['turns']):
        ds={}
        for s in engine.SEATS:
            o=engine.observe(c,w,s,i);n=o['own']['workers']
            order,target,effort=plan.get(i+1,{}).get(s,('none','',0));fa=min(4 if s=='a' and 8<=i+1 else 8,n-effort)
            ds[s]={'source':'scripted','attempts':[],
                   'action':dict(farm=fa,wood=n-effort-fa,effort=effort,order=order,target=target,
                                 priority='Authored constitutional comparison',
                                 statement='This is a controlled example; not a live model decision.')}
        row=engine.record(c,w,ds,i);records.append(row);w=row['after']
    r=engine.make_replay(c,{s:'Authored fixture' for s in engine.SEATS},records,'scripted',
                         {'machine':'reference-host.local','purpose':'ratified alternate ballot weights and actual rights'})
    engine.verify(r)
    return r


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--withdrawn',action='store_true')
    p.add_argument('--output',type=Path,default=engine.ROOT/'replays'/'scripted-government-forms.json')
    a=p.parse_args();r=fixture(a.withdrawn);engine.write(r,a.output);print(r['replay_sha256'])
    for t in r['turns']:
        events=[(x['kind'],x.get('ballot'),x.get('reason')) for x in t['events'] if x['seat']=='a' and x['kind'].startswith(('government_','municipal_election','title_','order_deferred'))]
        if events:print(t['turn'],events)
