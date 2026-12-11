"""Identical-observation task-directed capability tests, separate from free play."""
from host_policy import studio_host_allowed
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import subprocess
from time import monotonic
import engine
from live import server,atomic,pins
from probes import probe

# (authored fixture suffix, turn, seat, expected success event)
CASES=[
 ('completion',1,'a','field_planted'),('completion',2,'a','field_tended'),
 ('completion',5,'a','field_harvested'),('completion',1,'c','group_recruited'),
 ('completion',3,'c','group_trained'),('completion',4,'c','group_moved'),
 ('completion',9,'c','group_guarding'),('completion',8,'a','ceasefire'),
 ('civic',2,'a','road_queued'),('civic',4,'a','road_completed'),
 ('civic',8,'a','road_maintained'),
 ('society',3,'a','distribution_policy'),('society',1,'b','study_started'),
 ('society',3,'b','study_completed'),('society',1,'c','scout_assigned'),
 ('society',4,'c','scout_moved'),('society',7,'c','note_sent'),
 ('society',8,'a','covenant_offered'),('society',9,'c','covenant_accepted'),
 ('society',10,'a','covenant_fulfilled'),('society',6,'d','colony_queued'),
 ('society',8,'d','colony_founded'),('advanced',1,'c','sanitation_built'),
 ('advanced',6,'a','soil_restored'),('advanced',3,'d','goods_crafted'),
 ('institutions',1,'a','council_funded'),('institutions',5,'a','council_program_delivered'),
 ('institutions',11,'d','occupation_completed'),('transport',5,'a','port_queued'),
 ('transport',7,'a','port_opened'),('transport',8,'a','freight_offered'),
 ('transport',9,'a','freight_dispatched'),('accords',8,'b','accord_ratified'),
 ('accords',9,'a','accord_contributed'),('accords',10,'c','accord_petitioned'),
 ('recovery',10,'c','civic_recovery_funded'),('recovery',11,'a','recovery_pact_confirmed'),
 ('culture-finance',1,'a','practice_archived'),('culture-finance',7,'c','practice_studied'),
 ('culture-finance',2,'b','credit_issued'),('culture-finance',3,'b','credit_repaid'),
 ('mobility',2,'a','tuition_granted'),('mobility',5,'a','apprenticeship_completed'),
 ('welfare',1,'a','garden_established'),('welfare',3,'a','garden_harvested'),
 ('jurisdiction',1,'a','delegate_nominated'),('jurisdiction',8,'a','title_appealed'),
 ('infrastructure',18,'a','service_installed'),('infrastructure',22,'a','service_repaired'),
]


LATE_CASES=[
 ('negotiated',7,'a','offer_posted'),('negotiated',8,'c','offer_posted'),
 ('covenant-terms',8,'a','covenant_offered'),('heritage',7,'c','interpretation_queued'),
 ('heritage',9,'c','interpretation_opened'),('migration',7,'a','migration_proposed'),
 ('migration',8,'c','migration_scheduled'),('arbitration',10,'c','arbitration_requested'),
 ('arbitration',11,'a','arbitration_consented'),('arbitration',12,'b','arbitration_settled'),
 ('habitat',4,'a','habitat_order_committed'),('earth',7,'b','revenue_policy_set'),
]


def compile_cases(directory,late=False):
    cache={};results=[]
    for suffix,n,actor,event in (LATE_CASES if late else CASES):
        base=directory/f'scripted-{suffix}.json'
        if suffix not in cache:
            value=json.loads(base.read_text());engine.verify(value)
            cache[suffix]=(value,engine.prepare(value['scenario']))
        r,c=cache[suffix];turn=r['turns'][n-1]
        # Some actions (e.g. accepting freight) book an event under the other party.
        relevant=next((rec for rec in turn['events'] if rec['kind']==event and rec['seat']==actor),None)
        if not relevant:continue
        action=turn['decisions'][actor]['action']
        if action['order']=='none':
            actor=next((k for k,d in turn['decisions'].items() if d['action']['order']!='none'),actor)
            action=turn['decisions'][actor]['action']
        if action['order']=='none':continue
        results.append((suffix,n,actor,event,r['replay_sha256'],turn,c,action))
    return results


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('fixtures',type=Path)
    cli.add_argument('output',type=Path)
    cli.add_argument('--limit',type=int)
    cli.add_argument('--late',action='store_true')
    cli.add_argument('--check',action='store_true')
    a=cli.parse_args()
    if not studio_host_allowed():cli.error('Use Mac Studio')
    cases=compile_cases(a.fixtures,a.late)
    if a.limit:cases=cases[:a.limit]
    if a.check:
        for x in cases:print(x[0],x[1],x[2],x[-1]['order'],x[3])
        print(len(cases),'cases')
        return
    refs=sorted(set((x[0],x[4]) for x in cases))
    evidence={'mode':'task-directed capability tests, no neutral-preference inference','fixtures':refs,
              'pin':pins(engine.ROOT/'scenario-completion.json',0),'records':[]}
    def objective(command,obs):
        order=command['order']
        # The task suggests an order class for a capability check, not the target,
        # resource allocation, strategy or wording. No blind replay repair.
        return 'Verify the currently available game capability: '+order+'. Read its legal targets and costs; choose your own target and labor.'
    for model in ('qwen2.5','llama3.2'):
        with server(model,engine.ROOT/'dist'/'coverage-probes') as url:
            for j,(suffix,n,actor,event,dig,turn,c,action) in enumerate(cases):
                started=monotonic()
                row=probe(url,model,turn,actor,c,objective(action,turn['observations'][actor]),
                          action['order'],event,9920+j*19,event_owner='a' if action['order']=='accept_freight' else actor)
                row['fixture']=suffix;row['fixture_sha256']=dig
                evidence['records'].append(row)
                atomic(evidence,a.output)
                print(model,suffix,n,actor,action['order'],'PASS' if row['pass'] else 'not demonstrated',
                      round(monotonic()-started,2),flush=True)
    evidence['summary']={m:dict(Counter('demonstrated' if x['pass'] else 'not_demonstrated' for x in evidence['records'] if x['model']==m))
                         for m in ('qwen2.5','llama3.2')}
    evidence['report_sha256']=engine.digest(evidence)
    atomic(evidence,a.output)

if __name__=='__main__':main()
