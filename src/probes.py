"""Task-directed input/output smoke; distinct from neutral model competition."""
from host_policy import studio_host_allowed
from contextlib import ExitStack
from pathlib import Path
import argparse
import json
import subprocess
import time
import engine as e
from live import server, fetch, pins, TEMPERATURE, MAX_TOKENS, inference_controls
from orders import interpret

CASES=(
    ('farming-plant',1,'a','plant','field_planted',
     'Your declared test objective for this isolated turn is to plant one viable field.'),
    ('field-harvest',5,'a','harvest','field_harvested',
     'Your declared test objective for this isolated turn is to harvest the mature field.'),
    ('group-queue',1,'c','recruit','group_recruited',
     'Your declared test objective for this isolated turn is to queue one fictional game group for training.'),
    ('group-training',3,'c','train','group_trained',
     'Your declared test objective for this isolated turn is to complete the training progress of the existing fictional game group.'),
    ('group-movement',4,'c','move','group_moved',
     'Your declared test objective for this isolated turn is to move the trained fictional game group to an eligible adjoining tile.'),
)


def probe(url,model,t,seat,c,goal,order,event,seed,event_owner=None):
    obs=t['observations'][seat]
    initial=e.prompt(obs)+'\nCONTROLLED INTERFACE TEST. '+goal
    logs=[]
    accepted=None
    for retry in range(3):
        body=initial if not logs else initial+'\nPrevious malformed or unavailable action: '+logs[-1]['error']
        rendered=fetch(url,'/apply-template',{'messages':[{'role':'user','content':body}]},timeout=30)['prompt']
        start=time.monotonic()
        rr=fetch(url,'/completion',{'prompt':rendered,**inference_controls(obs),'stream':False,
           'n_predict':MAX_TOKENS,'seed':seed+retry,'temperature':TEMPERATURE,'cache_prompt':False},timeout=45)
        trace={'input':body,'rendered_prompt':rendered,'output':rr['content'],'seed':seed+retry,
                'elapsed_seconds':round(time.monotonic()-start,4)}
        logs.append(trace)
        try:
            raw=e.validate(json.loads(rr['content']),obs)
            selected=interpret(raw,obs)
        except (ValueError,TypeError,KeyError) as x:
            trace['error']=str(x)
            continue
        # The first legal model order is scored as returned. A different legal strategy is not repaired.
        accepted=selected
        break
    resolved=None
    if accepted:
        actions={s:d['action'] for s,d in t['decisions'].items()}
        actions[seat]=accepted
        after,events=e.resolve(c,t['before'],actions,t['turn']-1)
        resolved={'observed_delta':{'before':t['before']['seats'][seat],'after':after['seats'][seat]},
                  'events':[v for v in events if v['seat'] in (seat,event_owner or seat)], 'checkpoint_sha256':e.digest(after)}
    passed=bool(accepted and accepted['order']==order and any(x['kind']==event and x['seat']==(event_owner or seat) for x in resolved['events']))
    return {'model':model,'seat':seat,'turn':t['turn'],'objective':goal,'expected_order':order,
            'expected_event':event,'expected_event_owner':event_owner or seat,'observation_sha256':e.digest(obs),'observation':obs,'attempts':logs,
            'accepted':accepted,'resolved':resolved,'pass':passed}


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('fixture',type=Path);p.add_argument('output',type=Path)
    a=p.parse_args()
    if not studio_host_allowed():p.error('Use Mac Studio')
    fixture=json.loads(a.fixture.read_text());e.verify(fixture);c=e.prepare(fixture['scenario'])
    report={'kind':'task-directed interface tests, not a match or measure of preference','fixture':fixture['replay_sha256'],
            'trials':[]}
    with ExitStack() as s:
        for model in ('qwen2.5','llama3.2'):
            base=s.enter_context(server(model,e.ROOT/'dist'/'probe-logs'))
            for h,(name,n,seat,order,event,goal) in enumerate(CASES):
                row=probe(base,model,fixture['turns'][n-1],seat,c,goal,order,event,3110+h*13)
                row['case']=name;report['trials'].append(row)
                print(model,name,'PASS' if row['pass'] else 'NOT DEMONSTRATED',row['accepted'],flush=True)
    report['audit_sha256']=e.digest(report)
    with a.output.open('x') as f:json.dump(report,f,ensure_ascii=False,indent=2)
    print('Passed',sum(x['pass'] for x in report['trials']),'of',len(report['trials']),report['audit_sha256'])


if __name__=='__main__':main()
