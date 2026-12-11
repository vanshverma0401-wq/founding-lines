"""Private, offline-local matched decision probe. Not a full simulation or a model ranking."""
from host_policy import studio_host_allowed
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import socket
import sys
import time


def sidebar(o):
    """Bring forward the same recorded options for every seat, without ranking or unseen data."""
    visible=o['targets']
    costs=o['rules']['cost_effort_timber']
    econ=o['economy']
    summary={
        'available_orders':sorted(k for k,v in visible.items() if v),
        'starting_stock':{k:o['own'][k] for k in ('food','timber')},
        'available_workers':o['own']['workers'],
        'expand':{'claim_options':len(visible.get('expand', [])), 'effort_and_timber':costs['expand'],
                  'starting_timber_shortfall':max(0,costs['expand'][1]-o['own']['timber'])},
        'own_fields':{k:{'options':[order for order in ('harvest','tend') if k in visible.get(order,[])],
                         'work_done':v['work_done'],'work_required':v['work_required'],'water_last':v['water_last']}
                      for k,v in sorted(econ['fields'].items()) if v['status']!='harvested'},
        'incoming_accept_options':{k:{j:v[j] for j in ('peer','own_role','terms','expires','public_chart_eta_turns','own_current_stock_covers_terms')}
                                   for k,v in sorted(econ['offers'].items()) if k in visible.get('accept',[])},
    }
    return ("Decision reference (not a recommendation). The full rules and other options are unchanged. "
            "An option in the targets list does not waive the costs: allocate any required effort and cover the charge "
            "from timber available after production. Starting shortfall is not a forecast of same-round timber. "
            "Any valid strategy, including no secondary order, remains up to you.\n"
            +json.dumps(summary,sort_keys=True,separators=(',',':')))


def main():
    p=argparse.ArgumentParser()
    p.add_argument('source',type=Path)
    p.add_argument('replay',type=Path)
    p.add_argument('out',type=Path)
    a=p.parse_args()
    if not studio_host_allowed():raise RuntimeError('Studio only')
    sys.path.insert(0,str(a.source.resolve()))
    import engine
    import live
    from match import fetch
    from orders import interpret
    r=json.loads(a.replay.read_text()); engine.verify(r)
    cfg=engine.load_config(a.source/'scenario-timed-neutral.json')
    if engine.digest(engine.scenario_state(cfg))!=r['scenario_sha256']:raise AssertionError('Scenario file does not match the replay')
    turns=r['turns']
    def opt(t,s,k):return t['observations'][s]['targets'].get(k,[])
    chosen=[
        ('failed_expansion',next(t for t in turns if any(e['kind']=='order_deferred' and e.get('seat')=='a' and e.get('order')=='expand' for e in t['events'])),'a'),
        ('harvest_and_offer',next(t for t in turns if opt(t,'d','harvest') and opt(t,'d','accept')),'d'),
        ('late_offer',next(t for t in reversed(turns) if opt(t,'a','accept') and not opt(t,'a','harvest')),'a'),
    ]
    out=a.out.resolve()
    out.mkdir(parents=True,exist_ok=False)
    rows=[]
    def save():
        live.atomic({'scope':'Matched recorded-decision probe only; one counterfactual round per response, never replace the match.',
                     'replay_sha256':r['replay_sha256'],'probe_script_sha256':live.sha(Path(__file__)),
                     'host':socket.gethostname(),'samples':rows},out/'receipt.json')
    for model_idx,model in enumerate(('qwen2.5','llama3.2')):
        with live.server(model,out/'local-logs') as base:
            for case_idx,(label,t,s) in enumerate(chosen):
                i=t['turn']-1; obs=t['observations'][s]
                before=turns[i-1]['after'] if i else r['initial']
                if engine.observe(cfg,before,s,i)!=obs:raise AssertionError(f'Recomputed observation differs for seat {s} round {i+1}')
                seed=60823+case_idx
                for treatment in (False,True) if (model_idx+case_idx)%2==0 else (True,False):
                    original=engine.prompt(obs); prompt=sidebar(obs)+'\n\n'+original if treatment else original
                    row={'model':model,'case':label,'seat':s,'round':i+1,'presentation':'sidebar' if treatment else 'original',
                         'seed':seed,'observation_sha256':engine.digest(obs),'controls_sha256':engine.digest(live.inference_controls(obs)),
                         'prompt_sha256':hashlib.sha256(prompt.encode()).hexdigest(),
                         'opportunities':{k:len(opt(t,s,k)) for k in ('expand','accept','harvest','tend')}}
                    try:
                        started=time.monotonic()
                        rendered=fetch(base,'/apply-template',{'messages':[{'role':'user','content':prompt}]},timeout=30)['prompt']
                        result=fetch(base,'/completion',{'prompt':rendered,**live.inference_controls(obs),'stream':False,
                           'n_predict':live.MAX_TOKENS,'seed':seed,'temperature':live.TEMPERATURE,'cache_prompt':False},timeout=65)
                        row['seconds']=time.monotonic()-started
                        validated=engine.validate(json.loads(result['content']),obs)
                        act=interpret(validated,obs)
                        actions={k:d['action'] for k,d in t['decisions'].items()}
                        actions[s]=act
                        _,events=engine.resolve(cfg,before,actions,i)
                        row.update(action={k:act[k] for k in ('order','target','effort','farm','wood')},
                                   resolution=dict(Counter(e['kind'] for e in events if e['seat']==s)),
                                   deferred=[e['text'] for e in events if e['seat']==s and e['kind'].endswith('_deferred')])
                    except (ValueError,TypeError,KeyError,TimeoutError) as exc:
                        row['error']=str(exc)[:250]
                    rows.append(row);save()
                    print(model,label,row['presentation'],row.get('action',row.get('error')),flush=True)
    if len(rows)!=12:raise AssertionError(f'Expected 12 probe rows, got {len(rows)}')

if __name__=='__main__':main()
