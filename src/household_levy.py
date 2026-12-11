"""Opt-in household levy: a town taxes each household's savings above a protected floor.

Household savings are the mobility accounts (mobility.py). On fixed collection rounds the town
takes a whole-credit share of each household's savings above the protected floor and pays it into
the same town treasury that funds tuition grants and wages, so the town's credit pot is unchanged.
A household at or below the floor pays nothing. A town sets its rate with set_household_levy; the
new rate applies from the next collection after the round it is ordered. The levy is a levy on
savings held, on a fixed calendar: a round with no production does not pause it, and wages lost in
that round only lower the savings it is assessed on.
"""
from __future__ import annotations

from copy import deepcopy

from mobility import band

ORDERS=('set_household_levy',)
RATES=(0,25,50)
RULES={
    'rate_choices':list(RATES),'unit':'percent of savings above the protected floor',
    'protected_savings':2,'every_turns':4,'first_turn':3,
    'base':'Each household is assessed on its savings above the protected floor at collection, after that round\'s wages and household orders.',
    'rounding':'Whole credits, rounded down, for each household.',
    'policy_effect':'A new rate applies from the next collection after the round it is ordered.',
    'interruption':'Collected on schedule. A round with no production does not pause it; lost wages lower the savings assessed.',
    'destination':'Paid into the town treasury that funds tuition grants and wages.',
}
PROMPT=(
    'Household levy: your town may set a levy of 0, 25 or 50 percent on each household\'s savings above a '
    'protected floor of two credits. It is collected every fourth round from round 3, rounded down for each '
    'household, into the town treasury that pays tuition grants and wages. A household at or below the floor '
    'pays nothing. A new rate applies from the next collection after the round you order it.'
)


def initialize(w):
    if 'household_levy' in w:raise ValueError('Household levy already initialized')
    if 'mobility' not in w:raise ValueError('Household levy requires household savings')
    w['household_levy']={s:{'rate':0,'pending':None,'collected':0,'last_collection_turn':0}
                         for s in sorted(w['mobility'])}
    return w


def is_collection(turn):
    return turn>=RULES['first_turn'] and (turn-RULES['first_turn'])%RULES['every_turns']==0


def next_collection(turn):
    """First collection round strictly after this round."""
    first,every=RULES['first_turn'],RULES['every_turns']
    if turn<first:return first
    return turn+every-(turn-first)%every


def _target(rate):
    return f'levy-{rate}'


def _scheduled(local):
    return local['pending']['rate'] if local['pending'] else local['rate']


def observation(w,s,obs):
    local=w['household_levy'][s];today=obs['turn']
    upcoming=today if is_collection(today) else next_collection(today)
    pending=local['pending']
    obs['household_levy']={**deepcopy(local),'rules':deepcopy(RULES),
                           'next_collection_turn':upcoming,
                           'rate_at_next_collection':pending['rate'] if pending and pending['effective_turn']<=upcoming else local['rate'],
                           'new_rate_applies_from':next_collection(today)}
    obs['targets']['set_household_levy']=[_target(r) for r in RATES if r!=_scheduled(local)]
    return obs


def advance(w,out,active,obs,i,ev):
    """Collect on schedule from this round's settled savings, then record new rate orders."""
    now=i+1
    for s,local in (sorted(out['household_levy'].items()) if is_collection(now) else ()):
        pending=local['pending']
        if pending and pending['effective_turn']<=now:
            prior=local['rate'];local['rate']=pending['rate'];local['pending']=None
            ev('household_levy_active',s,'The town household levy rate ordered earlier now applies.',
               rate_before=prior,rate_after=local['rate'],private_to=[s],deltas={})
        rate=local['rate']
        if not rate:continue
        book=out['mobility'][s];floor=RULES['protected_savings']
        for k,acct in sorted(book['accounts'].items()):
            held=acct['savings'];base=max(0,held-floor);due=base*rate//100
            acct['savings']-=due;book['treasury']+=due;local['collected']+=due
            ev('household_levy_collected',s,f'Assessed the household levy at {rate} percent above the protected floor.',
               cohort=k,rate=rate,savings_before=held,protected_savings=floor,assessed_base=base,
               collected=due,savings_delta=-due,treasury_delta=due,band_before=band(held),
               band_after=band(acct['savings']),private_to=[s],deltas={'savings':-due,'town_treasury':due})
        local['last_collection_turn']=now
    for s,a in sorted(active.items()):
        if a['order'] not in ORDERS:continue
        local=out['household_levy'][s];target=a['target']
        if target not in obs[s]['targets'].get('set_household_levy',[]):
            ev('household_levy_deferred',s,'Household levy: rate is not listed in the recorded observation.',
               order=a['order'],reason='rate is not listed in the recorded observation',private_to=[s],deltas={})
            continue
        rate=int(target.rsplit('-',1)[1]);prior=_scheduled(local)
        local['pending']={'rate':rate,'ordered_turn':now,'effective_turn':next_collection(now)}
        ev('household_levy_set',s,'The town scheduled a household levy rate from its next collection.',
           rate_before=prior,rate=rate,effective_turn=next_collection(now),private_to=[s],deltas={})
