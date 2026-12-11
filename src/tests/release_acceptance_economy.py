"""Detached audit of economic-openings authored cross-system fixture."""
from collections import Counter
import json
from pathlib import Path
import sys

from completion_contract_audit import check, check_inventory, digest, engine

fn=Path(sys.argv[1] if len(sys.argv)>1 else 'replays/scripted-economic-openings.json')
r=json.loads(fn.read_text())
check(r['mode']=='scripted' and r['complete'] and engine.verify(r), 'Not a complete authored economic fixture')
charts={frozenset(x['parties']):x['path'] for x in r['scenario']['economic_play']['public_land_charts']}
tiles={x['id']:x['terrain'] for x in r['tiles']}
config=engine.prepare(r['scenario'])
trades, crops = {}, []
kind_counts=Counter()

for t in r['turns']:
    n=t['turn']
    check_inventory(t, tuple(t['observations']), t['observations']['a']['rules'])
    for s, obs in t['observations'].items():
        for peer, chart in obs['economy']['public_charters'].items():
            recorded=charts[frozenset((s,peer))]
            path=chart['path']
            check(path in (recorded,recorded[::-1]) and path[0]==obs['home'], 'Route not anchored in founding chart and own home')
            check(chart['terrain']=={k:tiles[k] for k in path} and not({k for k in path if k not in obs['tiles']} & set(obs['own_tiles'])), 'Chart is not terrain-only')
            check(set(chart)=={'path','edge_turns','eta_turns','terrain','closed_now','known_from'}, 'Unexpected dynamic/private charter data')
        for offer in obs['offers']:
            check(s in (offer['from'],offer['to']), 'Offer leaked to outsider')
        for k,row in obs['civic']['cargo'].items():
            check(s in (row['seller'],row['buyer']), 'Cargo escrow/path leaked to outsider')

    for ev in t['events']:
        kind_counts[ev['kind']]+=1
        if ev['kind'] in ('field_tended','field_harvested') and ev.get('standing'):
            s=ev['seat']
            order=t['decisions'][s]['action']
            production=next(x for x in t['events'] if x['kind']=='production' and x['seat']==s)
            check(production['direct_farm_workers']+ev['farm_workers']==order['farm'] and ev['farm_workers'] == 1, 'Standing field double-counted its farm labor')
            if ev['kind']=='field_harvested':
                check(ev['deltas']=={'food':ev['food']}, 'Harvest credited different stock')
                if ev['dry_season']:
                    crops.append((n,s,ev['water'],ev['food']))
        if ev['kind'] not in {'cargo_dispatched','cargo_failed','cargo_delivered'}:
            continue
        x=t['after']['civic']['cargo'][ev['cargo']]
        acts=trades.setdefault(x['id'],[])
        if ev['kind']=='cargo_dispatched':
            offer=next(o for o in t['before']['offers'] if o['id']==x['id'])
            a,b=(t['observations'][s] for s in (x['seller'],x['buyer']))
            chart=a['economy']['public_charters'][x['buyer']]
            reverse=b['economy']['public_charters'][x['seller']]
            path=x['path']
            check(x['path_basis']=='public_land_chart' and chart['path']==path==reverse['path'][::-1], 'Route not known reciprocally in frozen observations')
            check(bool(set(path)-set(a['tiles'])) and bool(set(path)-set(b['tiles'])), 'Expected route with legitimate chart-only knowledge outside fog')
            check(chart['terrain']==reverse['terrain'] and chart['edge_turns']==x['edge_turns']==reverse['edge_turns'][::-1], 'Travel durations reflect different charter evidence')
            check(x['eta_turn']==n+sum(x['edge_turns']) and offer in t['observations'][offer['to']]['offers'], 'Arrival or directed offer not evidenced')
            check((x['food'],x['timber'])==(offer['terms']['food'],offer['terms']['timber']) and x['status']=='traveling' and x['settled_turn'] is None,'Incorrect signed escrow')
            check(t['decisions'][offer['to']]['action']['target']==x['id'] and x['id'] not in t['before']['civic']['cargo'], 'Absent or reused cargo acceptance')
            for l,rp in zip(path,path[1:]):
                i,j=map(int,l.split('-')[1:]);u,v=map(int,rp.split('-')[1:])
                check(abs(i-u)+abs(j-v)==1 and tiles[l] in {'ridge','plains','forest'} and tiles[rp] in {'ridge','plains','forest'}, 'Invalid chart adjacency/terrain')
        else:
            check(acts and t['before']['civic']['cargo'][x['id']]['status']=='traveling' and x['settled_turn']==n, 'Duplicate or early cargo settlement')
            if ev['kind']=='cargo_delivered':
                check(x['status']=='delivered' and x['eta_turn']==n and (ev['food_delivered'],ev['timber_delivered'])==(x['food'],x['timber']), 'Late or inaccurate cargo credit')
            else:
                check(x['status']=='failed' and (ev['food_returned'],ev['timber_returned'])==(x['food'],x['timber']), 'Missing original escrow refund')
        acts.append((n,ev['kind'],x['food'],x['timber']))

check(sorted(crops)==[(3,'a','stream',9),(3,'c','dry',3)], 'Paired dry/stream yields not shown')
check(trades=={'offer-003-a':[(4,'cargo_dispatched',4,2),(5,'cargo_failed',4,2)],
                'offer-006-a':[(7,'cargo_dispatched',6,3),(21,'cargo_delivered',6,3)]}, 'Missing or ambiguous cargo outcomes')
check(kind_counts['reserve_policy']==1 and kind_counts['field_commitment_stopped']==1, 'Policy/stop action not exercised')
half=10
w=json.loads(json.dumps(engine.resume(config,r['turns'][:half])))
check(w['civic']['cargo']['offer-006-a']['status']=='traveling', 'Restart did not split the moving escrow')
for i, old in enumerate(r['turns'][half:],start=half):
    restored=engine.record(config,w,old['decisions'],i)
    check(restored==old, 'Cargo exact recovery differs')
    w=restored['after']
print(json.dumps({'mode':'authored, not neutral model choices','scenario_sha256':r['scenario_sha256'],
                  'replay_sha256':r['replay_sha256'],'terminal_sha256':digest(w),'turns':len(r['turns']),
                  'mid_escrow_restored_after':half,'audited_drought_crops':crops,'booked_cargo_once':trades},indent=2))
