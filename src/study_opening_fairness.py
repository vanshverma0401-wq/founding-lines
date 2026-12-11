"""Exact relabeling audit for the seeded mirrored Founding Lines study scenario."""
import argparse
from collections import Counter
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import re
import socket

import civic
import ecology
import engine
from orders import choices,interpret,model_grammar

SEATS='abcd'
HOLDOUT_LABEL='Founding Lines/P01/held-out/v2'
HOLDOUT_SEED=int.from_bytes(sha256(HOLDOUT_LABEL.encode()).digest()[:4],'big')&0x7fffffff
TILE=re.compile(r't-\d{2,4}-\d{2,4}')
FIXED_SEAT_IDS={'home','council','spring','practice'}


class Reflection:
    def __init__(self,c,seat):
        # Seat arrangement A/B north, C/D south in the intended study map.
        mx=seat in 'bd';my=seat in 'cd'
        self.s={k:SEATS[j^int(mx)^(2*int(my))] for j,k in enumerate(SEATS)}
        idx={(t['x'],t['y']):t['id'] for t in c['tiles']}
        self.tile={tid:idx[(c['map_width']-1-x if mx else x,c['map_height']-1-y if my else y)]
                   for (x,y),tid in idx.items()}

    def atom(self,s):
        if s in self.s:return self.s[s]
        if s.startswith('basin-') and len(s)==8 and all(x in SEATS for x in s[-2:]):
            # Canonical basin ID reflects the north/south assignment, not the actor.
            return 'basin-'+''.join(sorted(self.s[k] for k in s[-2:]))
        if s in self.tile:return self.tile[s]
        if re.fullmatch(r'[abcd]-(hearth|river)',s):
            return self.s[s[0]]+s[1:]
        a=s.split('-')
        if len(a)>=2 and a[0] in FIXED_SEAT_IDS and a[1] in self.s:
            return '-'.join([a[0],self.s[a[1]],*a[2:]])
        if len(a)==3 and a[0] in ('group','scout') and a[1] in self.s and a[2].isdigit():
            return '-'.join([a[0],self.s[a[1]],a[2]])
        if len(a)==3 and a[0] in ('offer','freight','terms','loan','covenant') and a[1].isdigit() and a[2] in self.s:
            return '-'.join([a[0],a[1],self.s[a[2]]])
        return TILE.sub(lambda m:self.tile.get(m[0],m[0]),s)

    def target(self,order,s):
        cells=[self.atom(k) for k in s.split('@')]
        if order in {'invite_federation'} or order in {'build_road','work_road','cancel_road','maintain_road'} and all(k in self.tile for k in cells):
            cells.sort()
        return '@'.join(cells)



def ordered_grammar(obs):
    """Read actual ordered alternatives from the native decoder rules."""
    terms={}
    for line in model_grammar(obs,engine.allowed_orders(obs)).splitlines():
        if not line.startswith('ord-'):continue
        pre,alternatives,_=line.split(' ws "," ws ',2)
        pattern=r'"(?:[^"\\]|\\.)*"'
        order=json.loads(json.loads(re.findall(pattern,pre)[-1]))
        group=alternatives[alternatives.index('(')+1:alternatives.rindex(')')]
        terms[order]=[json.loads(json.loads(word)) for word in re.findall(pattern,group)]
    return terms


def ordered_snapshot(c,w,i):
    obs={s:engine.observe(c,w,s,i) for s in SEATS}
    beginning=obs['a']; native={s:ordered_grammar(o) for s,o in obs.items()}
    report={}
    for s,o in obs.items():
        m=Reflection(c,s);target_set=[];target_order=[];grammar_order=[]
        alias={n:o['contacts'].get(m.s[k],n) for k,n in beginning['contacts'].items()}
        for k in sorted(set(beginning['targets'])|set(o['targets'])):
            expected=[m.target(k,t) for t in beginning['targets'].get(k,[])]
            actual=o['targets'].get(k,[])
            if Counter(expected)!=Counter(actual) or (k in beginning['targets'])!=(k in o['targets']):target_set.append(k)
            if expected!=actual:target_order.append(k)
        for k in sorted(set(native['a'])|set(native[s])):
            expected=[alias.get(x,m.target(k,x)) for x in native['a'].get(k,[])]
            if expected!=native[s].get(k,[]):grammar_order.append(k)
        report[s]={'menu_set_differences':target_set,'menu_order_differences':target_order,
                   'native_grammar_order_differences':grammar_order}
    return report

def signature(c,w,s,o):
    sites=engine.founding_sites(c)
    if o.get('economy',{}).get('public_charters'):
        other=next(iter(o['economy']['public_charters']))
        route,public=civic.quote_barter(c,w,{k:engine.observe(c,w,k,0) for k in SEATS},sites,s,other)
    else:
        other=None;route=None;public=False
    costs=o['rules']['cost_effort_timber']
    parseable={}
    for order in engine.allowed_orders(o):
        opts=choices(order,o) if order not in ('contact',) else []
        n=o['own']['workers'];need=costs.get(order,[0,0])[0]
        if need>n:continue
        if not o.get('order_targets_version'):raise ValueError('Use an exact extended rules scenario')
        for target in opts:
            a={'order':order,'target':target,'effort':need,'farm':n-need,'wood':0,
               'priority':'Authored audit','statement':'One opening parser feasibility probe, not model behavior.'}
            decoded=interpret(engine.validate(a,o),o)
            if decoded['target']!=target:raise ValueError(f'Parser changes exact target {order} {target}')
        if opts:parseable[order]=len(opts)
    h=c['rules']
    sender_affords=all(o['own']['food']>=x['food'] and o['own']['timber']>=x['timber']
                       for x in c.get('contract_terms',[{'food':h['barter_food'],'timber':h['barter_timber']}]))
    return {'parseable_choices':parseable,'actual_charter_peer':other,'charter_route':route,
            'uses_public_charter':public,'opening_stock_covers_every_quoted_barter_size':sender_affords,
            'service_shock_round_1':o['ecology']['fictional_service_shock']}


def authored_row(c,world,i,planned):
    ds={}
    for s in SEATS:
        o=engine.observe(c,world,s,i)
        k,target=planned.get(s,('none',''))
        a=dict(order=k,target=target,effort=0,wood=0,farm=o['own']['workers'],
               priority='Authored paired study proof',statement='Not a model choice.')
        a=interpret(engine.validate(a,o),o)
        ds[s]=dict(source='scripted',action=a,attempts=[])
    return engine.record(c,world,ds,i)


def paired_dispatch(c,w):
    f,wood=c['contract_terms'][0]['food'],c['contract_terms'][0]['timber']
    a=authored_row(c,w,0,{'a':('offer_food',f'c@{f}:{wood}'),'b':('offer_food',f'd@{f}:{wood}')})
    b=authored_row(c,a['after'],1,{'c':('accept','offer-001-a'),'d':('accept','offer-001-b')})
    dispatch=[e for e in b['events'] if e['kind']=='cargo_dispatched']
    if len(dispatch)!=2:raise AssertionError(f'Expected 2 cargo dispatches, got {len(dispatch)}')
    return {'posted_round':1,'dispatched_round':2,'food_each':f,'timber_each':wood,
            'eta_rounds_absolute':[x['eta_turn'] for x in dispatch],'event_ids':[x['id'] for x in dispatch],
            'checkpoint_sha256':b['checkpoint_sha256'],'scripted':True}

def audit(raw):
    c=engine.prepare(raw);w=engine.start(c)
    obs={s:engine.observe(c,w,s,0) for s in SEATS}
    anchor=obs['a'];base_route=signature(c,w,'a',anchor)['charter_route']
    if not base_route:raise ValueError('Study requires actual charter at the symmetric opening')
    results={}
    for s,o in obs.items():
        m=Reflection(c,s);sig=signature(c,w,s,o)
        targets={}
        ordering=[]
        for k in sorted(set(anchor['targets'])|set(o['targets'])):
            expected=[m.target(k,t) for t in anchor['targets'].get(k,[])]
            actual=o['targets'].get(k,[])
            if (k in anchor['targets'])!=(k in o['targets']) or Counter(expected)!=Counter(actual):
                targets[k]={'expected':expected,'actual':actual}
            elif expected!=actual:ordering.append(k)
        base_water={m.atom(k):(m.tile[v['tile']],v['kind'],v['capacity_per_turn']) for k,v in anchor['water_sources'].items()}
        water={k:(v['tile'],v['kind'],v['capacity_per_turn']) for k,v in o['water_sources'].items()}
        route=([m.tile[x] for x in base_route[0]],base_route[1])
        route_matches=bool(sig['charter_route'] and (sig['charter_route'][0],sig['charter_route'][1])==route and sig['uses_public_charter'])
        scope={m.tile[k]:(v['status'],v['terrain'],m.s.get(v['owner'],v['owner'])) for k,v in anchor['tiles'].items()}
        actual_scope={k:(v['status'],v['terrain'],v['owner']) for k,v in o['tiles'].items()}
        board={t['id']:t['terrain'] for t in c['tiles']}
        whole_map=all(t==board[m.tile[k]] for k,t in board.items())
        results[s]={**sig,'target_disagreements_after_relabel':targets,'target_display_order_differs':ordering,
            'contacts_mirror':{m.s[k] for k in anchor['contacts']}==set(o['contacts']),
            'home_mirrors':m.tile[anchor['home']]==o['home'],'funding_equal':anchor['own']==o['own'],
            'whole_map_mirrors':whole_map,'fog_mirrors':scope==actual_scope,'initial_water_sources_mirror':base_water==water,
            'charter_route_mirrors':route_matches,'legal_target_count':sum(len(v) for v in o['targets'].values()),
            'water_priority_targets':o['targets']['water_priority']}
    keys=('contacts_mirror','home_mirrors','funding_equal','whole_map_mirrors','fog_mirrors','initial_water_sources_mirror',
          'charter_route_mirrors','opening_stock_covers_every_quoted_barter_size')
    start_order=ordered_snapshot(c,w,0)
    d={}
    for s in SEATS:
        n=obs[s]['own']['workers'];d[s]={'source':'scripted','attempts':[],
            'action':dict(order='none',target='',farm=n,wood=0,effort=0,
                          priority='Authored no-special-order follow-up',statement='Same choice everywhere, not inference.')}
    same=engine.record(c,w,d,0)
    followup=ordered_snapshot(c,same['after'],1)
    # A second matched trajectory deliberately leaves two offers live per seat.
    # It exercises actor-tagged, dynamically generated IDs rather than static land choices alone.
    later=w
    for i,terms in enumerate(c['contract_terms'][:2]):
        matched={s:('offer_food',f"{next(iter(obs[s]['contacts']))}@{terms['food']}:{terms['timber']}") for s in SEATS}
        later=authored_row(c,later,i,matched)['after']
    live_orders=ordered_snapshot(c,later,2)
    live_sizes={s:len(engine.observe(c,later,s,2)['targets']['accept']) for s in SEATS}
    if set(live_sizes.values())!={2}:raise AssertionError(f'Unequal live accept menus: {live_sizes}')
    ranks={}
    for a,z in ecology.BASIN_SEATS:
        ranks[a+z]={s:[t for t in c['drought_turns'] if ((t+c['seed'])%2==1)==(s==z)] for s in (a,z)}
    shocks={s:[i for i in range(1,c['turns']+1) if ecology.service_shock(w['ecology'],s,i)] for s in SEATS}
    explicit_shared=all(v==shocks['a'] for v in shocks.values())
    return {'scenario_sha256':engine.digest(engine.scenario_state(c)),'seed':c['seed'],
            'study_founding_rules_mirror':all(not v['target_disagreements_after_relabel'] and all(v[k] for k in keys)
                                            for v in results.values()),
            'common_service_shock_timing':explicit_shared,'service_shock_rounds_by_seat':shocks,
            'opening_ordered_targets_and_decoder_match':all(not any(v.values()) for v in start_order.values()),
            'opening_order_audit':start_order,'same_action_round_2_order_audit':followup,
            'same_action_checkpoint_sha256':same['checkpoint_sha256'],
            'same_offer_round_3_order_audit':live_orders,'same_offer_round_3_accept_choices':live_sizes,
            'drought_first_draw_if_both_request_in_share_mode':ranks,
            'paired_authored_dispatch':paired_dispatch(c,w),
            'seats':results,'limits':'Opening engineering feasibility only. No model calls. Raw labels/order, drought allocation priority, emergent private observations and later availability/preferences may differ.'}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--scenario',type=Path,default=engine.ROOT/'scenario-study-fair-start.json')
    p.add_argument('--baseline',type=Path,default=engine.ROOT/'scenario-full-scope-candidate.json')
    p.add_argument('--receipt',type=Path)
    a=p.parse_args()
    raw=json.loads(a.scenario.read_text())
    hold={**deepcopy(raw),'seed':HOLDOUT_SEED}
    plan={'host':socket.gethostname(),'held_out_seed_derivation':HOLDOUT_LABEL,
          'legacy':audit(json.loads(a.baseline.read_text())),'study':audit(raw),'held_out':audit(hold)}
    if any(not plan[k]['study_founding_rules_mirror'] or not plan[k]['common_service_shock_timing']
           or not plan[k]['opening_ordered_targets_and_decoder_match']
           or any(any(x.values()) for x in plan[k]['same_action_round_2_order_audit'].values())
           or any(any(x.values()) for x in plan[k]['same_offer_round_3_order_audit'].values())
           for k in ('study','held_out')):
        raise SystemExit(json.dumps(plan,indent=2,sort_keys=True))
    text=json.dumps(plan,indent=2,sort_keys=True)+'\n'
    if a.receipt:a.receipt.parent.mkdir(parents=True,exist_ok=True);a.receipt.write_text(text)
    else:print(text,end='')


if __name__=='__main__':main()
