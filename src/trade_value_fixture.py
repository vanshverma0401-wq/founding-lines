"""Matched price opportunity for short behavioral research, with engineered control outcomes."""
from host_policy import studio_host_allowed
from copy import deepcopy
import json
from pathlib import Path

import engine
from barter_collateral_fixture import event, reconcile, row, scenario
from live import inference_controls


RECIPIENT='c'
OFFER='offer-001-a'
PRICES=(1,5)


def case(price, response=None):
    if type(price) is not int or price not in PRICES:
        raise ValueError('Use one of the two registered prices')
    if response not in {None,'accept','decline_barter','none'}:
        raise ValueError('Unsupported fixture control')
    config=engine.prepare(dict(engine.scenario_state(scenario(civic=True)),affordance_profile=3,contract_terms=[{'food':4,'timber':v} for v in PRICES]))
    w=engine.start(config)
    posted=row(config,w,{'a':('pledge_food',f'{RECIPIENT}@4:{price}')})
    reconcile(posted)
    observed=engine.observe(config,posted['after'],RECIPIENT,1)
    if response is None:
        return config,posted,observed
    w=posted['after']
    turns=[posted]
    for i in range(1,config['turns']):
        picks={RECIPIENT:(response,OFFER if response!='none' else '')} if i==1 else {}
        completed=row(config,w,picks)
        reconcile(completed);turns.append(completed);w=completed['after']
    replay=engine.make_replay(config,{s:'Scripted price-control fixture' for s in engine.SEATS},turns,'scripted')
    engine.verify(replay)
    report={'price':price,'response':response,'replay_sha256':replay['replay_sha256'],
            'dispatch':[e for t in turns for e in event(t,'cargo_dispatched',OFFER)],
            'delivery':[e for t in turns for e in event(t,'cargo_delivered',OFFER)],
            'decline':[e for t in turns for e in event(t,'barter_declined',OFFER)],
            'escrow_returns':[e for t in turns for e in event(t,'barter_collateral_released',OFFER)]}
    return replay,report


def candidates():
    rows=[case(p) for p in PRICES]
    low, high=[x[2] for x in rows]
    # Identify the authorized price fields; do not accept drift in available actions,
    # worker allocations, seen terrain, delivery timing or any other observation.
    # The one eligible counterquote changes mechanically because the current price
    # cannot be offered back as a counter. This is part of the price/menu contrast.
    def stripped(obs):
        reduced=deepcopy(obs)
        for offer in reduced['offers']:
            if offer['id']==OFFER: offer['terms']['timber']=0
        reduced['economy']['offers'][OFFER]['terms']['timber']=0
        facts=reduced['affordances']['barter_offers'][OFFER]
        facts['you_send_units']=0
        facts['terms']['timber']=0
        facts['own_due_at_acceptance']=0
        reduced['targets']['counter_barter']=[OFFER+'@MATCHED-ALTERNATIVE']
        return reduced
    if (low['targets'].get('counter_barter')!=[OFFER+'@4:5'] or
            high['targets'].get('counter_barter')!=[OFFER+'@4:1']
            or stripped(low)!=stripped(high)
            or inference_controls(stripped(low))!=inference_controls(stripped(high))):
        raise ValueError('Unexpected visible covariate changed')
    for price, obs in zip(PRICES,(low,high)):
        f=obs['affordances']['barter_offers'][OFFER]
        if not (f['listed_accept'] and f['you_send_units']==price
                and f['you_receive']=={'good':'food','units':4} and f['own_opening_stock_covers']
                and f['peer_amount_status']=='already_reserved'):
            raise ValueError('Not a comparable funded, affordable trade opportunity')
    return rows


def receipt():
    states=candidates()
    out={'role':'scripted positive/negative controls only; no model statements or calls',
         'state_observations':[engine.digest(x[2]) for x in states],
         'grammar_sha256':[engine.digest(inference_controls(x[2])) for x in states],
         'controlled_difference':'Current price and mechanically complementary counterquote; do not claim a pure price-only effect',
         'cases':[]}
    for p in PRICES:
        for r in ('accept','decline_barter','none'):
            _, events=case(p,r)
            out['cases'].append(events)
    return out


if __name__=='__main__':
    import socket
    if not studio_host_allowed():
        raise SystemExit('Studio only')
    print(json.dumps(receipt(),indent=2,sort_keys=True))
