"""Offline replay verification, time-series export and scenario preview."""
from __future__ import annotations
import argparse
from collections import Counter
import csv
import json
from pathlib import Path
import subprocess
import sys
import engine


def read(path):
    data=json.loads(Path(path).read_text())
    if type(data) is not dict:raise ValueError('Expected a JSON object')
    return data


def verify_replay(path):
    data=read(path)
    if data.get('schema_version') == 2 and data.get('engine_version') == 'riven-vale/1.0':
        # The release worktree or isolated bundled legacy verifier is read-only.
        for candidate in (engine.ROOT.parent/'v1',engine.ROOT/'legacy-v1'):
            if (candidate/'engine.py').is_file():
                cli="import engine,json,sys; engine.verify(json.load(open(sys.argv[1])))"
                subprocess.run([sys.executable,'-c',cli,str(Path(path).resolve())],
                               cwd=candidate,check=True)
                break
        else:
            raise ValueError('V1 verifier not installed')
    else:
        engine.verify(data)
    return data


def entities(snapshot,field,seat):
    x=snapshot.get(field,{})
    return [e for e in (x.values() if isinstance(x,dict) else x) if e.get('seat')==seat]


def metric_rows(data):
    for n in data['turns']:
        for seat,d in sorted(n['decisions'].items()):
            w=n['after']; s=w['seats'][seat]
            events=[e for e in n['events'] if e.get('seat')==seat]
            counts=Counter(e['kind'] for e in events)
            attempts=Counter(a.get('error_kind','schema') for a in d.get('attempts',[]) if a.get('error'))
            settlement=entities(w,'settlements',seat)
            groups=entities(w,'units',seat)
            fields=entities(w,'fields',seat)
            workshop=w.get('market',{}).get('workshops',{}).get(seat,{})
            credit=w.get('finance',{})
            living=w.get('generations',{}).get(seat,{})
            welfare=w.get('welfare',{}).get(seat,{})
            mobility=w.get('mobility',{}).get(seat,{})
            yield {'run':data['replay_sha256'],'scenario':data['scenario_sha256'],'mode':data['mode'],
                   'turn':n['turn'],'season':n['season'],'harvest_index':n['harvest'],'seat':seat,
                   'decision_source':d['source'],'order':d['action']['order'],
                   'schema_errors':attempts['schema'],'target_errors':attempts['target'],
                   'world_deferrals':sum(v for k,v in counts.items() if k.endswith('_deferred')),
                   'food':s['food'],'timber':s['timber'],'workers':s['workers'],
                   'population':s.get('population'),'public_food':w.get('civic',{}).get('reserves',{}).get(seat,{}).get('food'),
                   'unfed_cumulative':s['unfed_total'],'allocated_farm':d['action']['farm'],
                   'allocated_wood':d['action']['wood'],'allocated_effort':d['action']['effort'],
                   'owned_tiles':sum(v==seat for v in w['ownership'].values()),
                   'settlements':len(settlement),'fields':len(fields),'groups':len(groups),
                   'trade_instant':counts['trade_cleared'],
                   'cargo_dispatched':counts['cargo_dispatched'],'cargo_delivered':counts['cargo_delivered'],
                   'cargo_failed':counts['cargo_failed'],'covenants_fulfilled':counts['covenant_fulfilled'],
                   'covenants_breached':counts['covenant_breached'],
                   'ports_opened':counts['port_opened'],'freight_held':counts['freight_held'],
                   'freight_delivered':counts['freight_delivered'],
                   'market_fills_as_seller':counts['market_filled'],'workshop_tokens':workshop.get('tokens'),
                   'public_credit_pool':credit.get('pool_tokens'),
                   'temporary_credit_defaults':counts['credit_defaulted'],
                   'institutional_era':living.get('era'),'variety_stock':sum(v['stock'] for v in welfare.get('stock',())) if welfare else None,
                   'cohort_savings':sum(v['savings'] for v in mobility.get('accounts',{}).values()) if mobility else None,
                   'treaties_active':sum(seat in t['parties'] for t in w['treaties']),
                   'conflicts':sum(v for k,v in counts.items() if k in ('contested','contest_defended')),
                   'events':';'.join(sorted(counts))}


def summarize(data):
    counts=Counter(e['kind'] for t in data['turns'] for e in t['events'])
    rows=list(metric_rows(data))
    from mirror_symmetry import from_replay
    return {'replay':data['replay_sha256'],'scenario':data['scenario_sha256'],'mode':data['mode'],
            'seats':data['seats'],'turns':len(data['turns']),'complete':data['complete'],
            'map_symmetry':from_replay(data,engine.WIDTH,engine.HEIGHT)['status'],
            'decisions_by_source':dict(Counter(x['decision_source'] for x in rows)),
            'schema_errors':sum(x['schema_errors'] for x in rows),
            'target_errors':sum(x['target_errors'] for x in rows),
            'world_deferrals':sum(x['world_deferrals'] for x in rows),'events':dict(counts)}


def preview(c):
    out=engine.scenario_state(c)
    index={(t['x'],t['y']):t['terrain'] for t in c['tiles']}
    return {'scenario':out,'revision':engine.digest(out),
            'geometry':{'width':c['map_width'],'height':c['map_height'],'adjacency':'orthogonal'},
            'starts':None if 'founding_choice' in c else engine.founding_sites(c),
            **({'founding_candidates':c['founding_choice']['candidates']} if 'founding_choice' in c else {}),
            'map_symmetry':engine.map_symmetry(c)['status'],
            'terrain':Counter(x['terrain'] for x in c['tiles']),
            'matches_mirrored_basin':all(t['terrain']==index[(engine.WIDTH-1-t['x'],t['y'])] and
                                        t['terrain']==index[(t['x'],engine.HEIGHT-1-t['y'])] for t in c['tiles'])}


def main():
    p=argparse.ArgumentParser(description=__doc__); cmds=p.add_subparsers(dest='command',required=True)
    for name in ('verify','compare','csv'):
        cmd=cmds.add_parser(name);cmd.add_argument('replays',nargs='+')
        if name=='csv':cmd.add_argument('--output',type=Path,required=True)
    cmd=cmds.add_parser('preview');cmd.add_argument('scenario',type=Path)
    cmd=cmds.add_parser('clone');cmd.add_argument('scenario',type=Path);cmd.add_argument('output',type=Path)
    cmd.add_argument('--title');cmd.add_argument('--seed',type=int);cmd.add_argument('--drought',nargs='*',type=int)
    cmd.add_argument('--turns',type=int);cmd.add_argument('--terrain-overrides',type=Path)
    cmd=cmds.add_parser('fork');cmd.add_argument('parent',type=Path);cmd.add_argument('output',type=Path)
    cmd.add_argument('--turn',type=int,required=True);cmd.add_argument('--drought',nargs='*',type=int);cmd.add_argument('--future-schedule',type=Path)
    a=p.parse_args()
    try:
        if a.command=='fork':
            from branching import branch
            data,_=branch(verify_replay(a.parent),a.turn,a.drought,future=read(a.future_schedule) if a.future_schedule else None)
            with a.output.open('x') as f:json.dump(data,f,indent=2)
            print(json.dumps(preview(engine.prepare(data)),indent=2))
        elif a.command in ('clone','preview'):
            data=engine.load_config(a.scenario)
            if a.command=='preview':
                print(json.dumps(preview(data),indent=2))
            else:
                base=engine.scenario_state(data)
                edited={**base, **{x:getattr(a,x) for x in ('title','seed','turns') if getattr(a,x) is not None}}
                if a.drought is not None:edited['drought_turns']=a.drought
                if a.terrain_overrides is not None:edited['terrain_overrides']=read(a.terrain_overrides)
                if edited['turns']!=base['turns'] and a.drought is None:
                    raise ValueError('Changing turns requires specifying --drought explicitly (empty permitted)')
                result=preview(engine.prepare(edited))
                with a.output.open('x') as f:json.dump(result['scenario'],f,indent=2)
                lineage=a.output.with_suffix(a.output.suffix+'.lineage.json')
                with lineage.open('x') as f:json.dump({'parent':engine.digest(base),'revision':result['revision']},f,indent=2)
                print(json.dumps(result,indent=2))
        else:
            data=[verify_replay(x) for x in a.replays]
            if a.command=='csv':
                rows=[item for replay in data for item in metric_rows(replay)]
                if not rows:raise ValueError('No committed turns to export')
                with a.output.open('x',newline='') as f:
                    w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
            else:
                print(json.dumps([summarize(d) for d in data],indent=2))
                if a.command=='compare' and len({d['scenario_sha256'] for d in data})>1:
                    print('Different scenario revisions: descriptive comparison only.',file=sys.stderr)
    except (ValueError,OSError,KeyError,TypeError,subprocess.CalledProcessError) as e:
        p.exit(2,f'{p.prog}: {e}\n')


if __name__=='__main__':main()
