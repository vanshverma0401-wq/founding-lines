"""Authored paid-timber freight with real multimodal delivery and recipe conversion."""
from host_policy import studio_host_allowed
import argparse
from copy import deepcopy
import json
from pathlib import Path
import socket

import engine
from orders import interpret
from transport import WORKSHOP_POST, WORKSHOP_ACCEPT, WORKSHOP_DECLINE, WORKSHOP_RECALL
from waterways_release_fixture import RIVER, ROAD, SHIPMENT


BASE={
    1:{'a':('expand','t-10-06',2),'c':('expand','t-09-04',2)},
    2:{'a':('expand','t-10-05',2),'b':('build_port','t-13-03@t-12-03',3),'c':('expand','t-10-04',2)},
    3:{'a':('build_port','t-10-05@t-11-05',3),'b':('work_port','port-t-13-03',2),'c':('build_port','t-10-04@t-11-04',3)},
    4:{'a':('work_port','port-t-10-05',2),'b':('work_port','port-t-13-03',2),'c':('work_port','port-t-10-04',2)},
    5:{'a':('work_port','port-t-10-05',2),'b':('scout','t-12-04',1),'c':('work_port','port-t-10-04',2)},
    6:{'a':('scout','t-10-05',1),'c':('expand','t-10-03',2)},
    7:{'c':('build_port','t-10-03@t-11-03',3)},
    8:{'c':('work_port','port-t-10-03',2)},
    9:{'c':('work_port','port-t-10-03',2)},
    10:{'c':('build_road',ROAD,2),'b':('set_customs','customs-25',0)},
    11:{'c':('work_road',ROAD,2)},
    12:{'a':(WORKSHOP_POST,'port-t-10-05@port-t-13-03',0),'c':('work_road',ROAD,2)},
    13:{'a':('scout','t-10-05',1),'b':('scout','t-12-04',1)},
    14:{'b':(WORKSHOP_ACCEPT,SHIPMENT,0)},
    15:{'c':('maintain_road',ROAD,1)},
    18:{'c':('maintain_road',ROAD,1)},
    21:{'c':('maintain_road',ROAD,1)},
}
ARMS=('held','clear','decline','uncharted')
RECALL_ARMS=('recall-buyer','recall-joint','recall-wait')
# Edge arms (tests only; not part of the Studio receipt in main):
#   lapse        the buyer never answers, so the offer expires with nothing reserved
#   race-recall  the final port leg is closed at round 23; the buyer recalls in round 24,
#                the same round the reopened leg would deliver
#   race-wait    the same closure, but the buyer waits and the cargo arrives in round 24
#   season       no closures, 30 rounds; both partners scout before each answer. Offer 1
#                (round 14) is accepted in winter (round 16, river closed); offer 2
#                (round 17) is accepted in autumn (round 19) and travels on autumn legs
#   short        the seller stops cutting wood from round 6 and spends its stock on irrigation
#                (round 7) and an expansion (round 11), so it holds no timber when b accepts
#   stocked      the same spending, but the seller cuts wood again from round 12
EDGE_ARMS=('lapse','race-recall','race-wait','season','short','stocked')
WINTER_OFFER,AUTUMN_OFFER='freight-014-a','freight-017-a'
FINAL_LEG='port:port-t-13-03:t-12-03@t-13-03'


def config(arm):
    ports=['t-10-05','t-10-04','t-10-03','t-13-03']
    r=engine.scenario_state(engine.load_config())
    r.update(title='Workshop Cartage • Paid Materials and Tools',seed=793124,turns=27,extended=True,
             civic=True,society=True,market=True,revenue=True,affordance_profile=3,drought_turns=[],
             founding_positions={'a':'t-10-07','b':'t-13-03','c':'t-08-04','d':'t-17-10'},
             terrain_overrides={k:'plains' for k in [*ports,'t-10-07','t-10-06','t-08-04','t-09-04','t-17-10','t-12-04']},
             transport={'sea_tiles':['t-11-03','t-12-03'],'river_reaches':[{'from':'t-11-05','to':'t-11-04'}],
                        'public_water_tiles':['t-11-03','t-12-03','t-11-04','t-11-05'],
                        'public_port_sites':ports,'workshop_freight':True,
                        'disruptions':[{'turn':16,'edge':RIVER}] if arm not in ('clear','season') else []})
    if arm in ('race-recall','race-wait'):r['transport']['disruptions']=[{'turn':23,'edge':FINAL_LEG}]
    if arm in RECALL_ARMS+('race-recall','race-wait'):r['transport']['workshop_recall']=True
    r['founding']['timber']=5
    if arm=='season':r['turns']=30
    return engine.prepare(r)


def run(arm):
    if arm not in ARMS+RECALL_ARMS+EDGE_ARMS:raise ValueError('Unknown fixture arm')
    c=config(arm);w=engine.start(c);rs=[];plan=deepcopy(BASE)
    if arm=='uncharted':del plan[13]['b']
    if arm=='decline':plan[14]['b']=(WORKSHOP_DECLINE,SHIPMENT,0)
    if arm in ('recall-buyer','recall-joint'):
        plan[17]={'b':(WORKSHOP_RECALL,SHIPMENT,0)}
        if arm=='recall-joint':plan[17]['a']=(WORKSHOP_RECALL,SHIPMENT,0)
    if arm=='lapse':del plan[14]['b']
    if arm=='race-recall':plan[24]={'b':(WORKSHOP_RECALL,SHIPMENT,0)}
    if arm in ('short','stocked'):
        plan.setdefault(7,{})['a']=('irrigation','',3);plan.setdefault(11,{})['a']=('expand','t-09-05',2)
    if arm=='season':
        post=(WORKSHOP_POST,'port-t-10-05@port-t-13-03',0);look={'a':('scout','t-10-05',1),'b':('scout','t-12-04',1)}
        del plan[12]['a'];plan[14]={'a':post};plan[15].update(look);plan[16]={'b':(WORKSHOP_ACCEPT,WINTER_OFFER,0)}
        plan[17]={'a':post};plan[18].update(look);plan[19]={'b':(WORKSHOP_ACCEPT,AUTUMN_OFFER,0)}
    for i in range(c['turns']):
        now=i+1;ds={}
        for s in engine.SEATS:
            o=engine.observe(c,w,s,i);n=o['own']['workers']
            order,target,eff=plan.get(now,{}).get(s,('none','',0))
            if s=='b' and now in (24,25,26):
                # Choose the real recipe only if it is actually available in the
                # opening snapshot. No injected stock or invalid actions.
                desired='make_tools' if now==26 else 'make_fuel'
                if o['targets'].get(desired) and ((arm=='clear' and now in (24,26)) or now in (25,26)):
                    order,target,eff=desired,o['home'],3 if now==26 else 2
            idle=s=='a' and ((arm=='short' and now>=6) or (arm=='stocked' and 6<=now<=11))
            wood=min(n-eff,0 if s=='b' or idle else 3)
            a=dict(order=order,target=target,effort=eff,wood=wood,farm=n-eff-wood,
                   priority='Authored workshop flow',statement='Not a model choice.')
            ds[s]={'source':'scripted','attempts':[],'action':engine.validate(interpret(a,o),o)}
        t=engine.record(c,w,ds,i);rs.append(t);w=t['after']
    r=engine.make_replay(c,{s:'Authored fixture' for s in engine.SEATS},rs,'scripted',
                             {'purpose':'physical paid timber, real accounting and existing workshop output'})
    engine.verify(r)
    for cut in (14,16,17,23,24) if arm in RECALL_ARMS+EDGE_ARMS else (14,16,23,24):
        prior=engine.resume(c,rs[:cut])
        if prior!=rs[cut]['before']:raise AssertionError(f'Resume before round {cut+1} differs from the recorded state')
        if engine.record(c,prior,rs[cut]['decisions'],cut)!=rs[cut]:raise AssertionError(f'Replaying round {cut+1} after resume differs')
    return r


def receipt(r):
    return {'replay_sha256':r['replay_sha256'],
            'evidence':[dict(e,round=t['turn']) for t in r['turns'] for e in t['events']
                if e['kind'].startswith(('freight_','workshop_','customs_assessed','goods_crafted','transport_deferred'))]}


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('out',type=Path);a=p.parse_args()
    if not studio_host_allowed():raise RuntimeError('Mac Studio only')
    a.out.mkdir(parents=True,exist_ok=False,mode=0o700)
    proof={}
    for arm in ARMS+RECALL_ARMS:
        r=run(arm);proof[arm]=receipt(r)
        engine.write(r,a.out/(arm+'.json'))
    engine.write(proof,a.out/'receipt.json')
    print(json.dumps(proof,sort_keys=True))


if __name__=='__main__':main()
