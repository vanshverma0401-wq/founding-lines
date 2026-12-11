"""Independent whole-board and founding-observation opportunity audit."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import engine

SEATS='abcd'
PRIMARY_TILE_ORDERS={'expand','scout','plant','plant_cycle','conserve_grove','contribute_food'}


def audit(path):
    cfg=engine.load_config(path); state=engine.start(cfg)
    obs={s:engine.observe(cfg,state,s,0) for s in SEATS}
    board={(t['x'],t['y']):t for t in cfg['tiles']}
    by_id={t['id']:t for t in cfg['tiles']}
    width,height=cfg['map_width'],cfg['map_height']
    pairs={s:absent for s,absent in zip(SEATS,'cdab')}
    matrix={s:{k:len(v) for k,v in o['targets'].items()} for s,o in obs.items()}
    menu_mismatches={key:{s:matrix[s].get(key,0) for s in SEATS}
                     for key in sorted(set().union(*(set(x) for x in matrix.values())))
                     if len({matrix[s].get(key,0) for s in SEATS})>1}
    report={}
    for seat in SEATS:
        o=obs[seat]
        ref=obs['a']
        flip_x=seat in 'bd';flip_y=seat in 'cd'
        def xy(x,y): return (width-1-x if flip_x else x,height-1-y if flip_y else y)
        def mirror(tile):
            t=by_id[tile]
            return board[xy(t['x'],t['y'])]['id']
        map_mismatches=sum(t['terrain']!=board[xy(*p)]['terrain'] for p,t in board.items())
        reflected_terrain={mirror(k):v['terrain'] for k,v in ref['tiles'].items()}
        tile_out={k:{'reflected_targets':sorted(mirror(t) for t in ref['targets'].get(k,[])),
                     'actual_targets':sorted(o['targets'].get(k,[]))}
                  for k in sorted(PRIMARY_TILE_ORDERS)
                  if sorted(mirror(t) for t in ref['targets'].get(k,[]))!=sorted(o['targets'].get(k,[]))}
        ordered_tile_differences=[k for k in sorted(PRIMARY_TILE_ORDERS)
                                  if [mirror(t) for t in ref['targets'].get(k,[])]!=o['targets'].get(k,[])]
        chart=o.get('economy',{}).get('public_charters',{}).get(pairs[seat],{})
        base_chart=ref.get('economy',{}).get('public_charters',{}).get(pairs['a'],{})
        actual_terrain={k:v['terrain'] for k,v in o['tiles'].items()}
        water=lambda obs,transform:sorted((transform(x['tile']),x['kind'],x['capacity_per_turn'])
                                    for x in obs.get('water_sources',{}).values())
        report[seat]={'home':o['home'],'mirrors_home':o['home']==mirror(ref['home']),
                      'founding_stock_equal':o['own']==ref['own'],
                      'founding_stock':o['own'],
                      'whole_map_terrain_mismatches':map_mismatches,
                      'fog_terrain_mirrors':reflected_terrain==actual_terrain,
                      'visible_tiles':len(actual_terrain),
                      'visible_terrain_counts':Counter(actual_terrain.values()),
                      'local_water_sources_mirror':water(ref,mirror)==water(o,lambda k:k),
                      'primary_target_set_mismatches':tile_out,
                      'primary_target_listing_order_differs':ordered_tile_differences,
                      'contact_count':len(o['contacts']),
                      'charter_eta_seasons':chart.get('eta_turns'),
                      'charter_path_cost_mirrors':bool(chart and base_chart and
                          [mirror(k) for k in base_chart['path']]==chart['path'] and chart['edge_turns']==base_chart['edge_turns'])}
    keys=('mirrors_home','founding_stock_equal','fog_terrain_mirrors','local_water_sources_mirror','charter_path_cost_mirrors')
    mirrors=all(not r['whole_map_terrain_mismatches'] and not r['primary_target_set_mismatches'] and all(r[k] for k in keys) for r in report.values())
    return {'scenario_file_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'scenario_sha256':engine.digest(engine.scenario_state(cfg)),
            'geometry':{'width':width,'height':height,'adjacency':'orthogonal'},'initial_pass_core_mirrors':mirrors,
            'founding_menu_count_equal':not menu_mismatches,'founding_menu_count_mismatches':menu_mismatches,
            'seats':report,'scope':'Initial opportunity audit only. Legal menu targets are not subsequent realized access; rotated order/wording and later priority rules may still differ.'}


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('scenario',type=Path)
    p.add_argument('--require-initial-symmetry',action='store_true')
    a=p.parse_args(); r=audit(a.scenario)
    print(json.dumps(r,indent=2,sort_keys=True))
    if a.require_initial_symmetry and (not r['initial_pass_core_mirrors'] or not r['founding_menu_count_equal']):
        raise SystemExit('Founding geometry, routes, or legal target counts differ')
