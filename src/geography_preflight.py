"""Opt-in mirrored map authoring checks. This never edits a scenario or runs a model."""
from host_policy import studio_host_allowed
import argparse
import json
from pathlib import Path
import socket

import engine
import geography as geo
from study_opening_fairness import Reflection

SEATS='abcd'
HOLDOUTS=(448931,358578464)


def mask_difference(expected,actual):
    a,b=set(expected),set(actual)
    return {'missing':sorted(a-b),'extra':sorted(b-a)}


def remap_closure(text,m):
    if ':' not in text:
        return '@'.join(sorted(m.tile[k] for k in text.split('@')))
    mode,edge=text.rsplit(':',1)
    if mode.startswith('port:'):
        mode='port:'+m.atom(mode.split(':',1)[1])
    return geo.edge_id(mode,*(m.tile[k] for k in edge.split('@')))


def published_quote(c, pair, season, closed=()):
    """Public hypothetical ports only. No claim that infrastructure starts built."""
    t=c.get('transport',{})
    public=set(t.get('public_water_tiles',[]))
    sites=set(t.get('public_port_sites',[]))
    sea=set(t.get('sea_tiles',[]))
    if any(cell not in sites or berth not in public for cell,berth in pair):return None
    calcs=[{**v,'terrain':'sea'} if v['id'] in sea else v for v in c['tiles']
           if v['id'] in public or any(v['id']==x for x,_ in pair)]
    reaches=[x for x in t.get('river_reaches',[]) if {x['from'],x['to']}<=public]
    network=geo.plan_routes(calcs,rivers=reaches,ports=[{'id':'port-'+k,'land':k,'berths':[b]} for k,b in pair])
    q=geo.quote(network,pair[0][0],pair[-1][0],season,closed_edges=closed)
    return ([x['mode'] for x in q['steps']], [x['turns'] for x in q['steps']]) if q else None


def opening_wood(c,w,obs):
    actions={}
    for s,o in obs.items():
        n=o['own']['workers']
        action={'order':'none','target':'','farm':n-1,'wood':1,'effort':0,
                'priority':'Authored parity check','statement':'Not a model decision.'}
        actions[s]={'source':'scripted','attempts':[],'action':engine.validate(action,o)}
    row=engine.record(c,w,actions,0)
    r=engine.make_replay(c,{s:'Authored parity check' for s in SEATS},[row],'scripted')
    engine.verify(r)
    return r


def audit(raw,probe=None):
    c=engine.prepare(raw);w=engine.start(c);obs={s:engine.observe(c,w,s,0) for s in SEATS}
    terrain={t['id']:t['terrain'] for t in c['tiles']};anchor=obs['a']; trans=c.get('transport',{})
    route_cols=('sea_tiles','public_water_tiles','public_port_sites')
    route=[(x['from'],x['to']) for x in trans.get('river_reaches',[])]
    cuts=[(x['turn'],x['edge']) for x in trans.get('disruptions',[])]
    land_cuts=[(x['turn'],x['edge']) for x in c.get('route_disruptions',[])]
    r=opening_wood(c,w,obs);turn=r['turns'][0];report={}
    def parcels(o):return {(k,x['stock'],x['rest_until']) for k,x in o.get('resources',{}).get('groves',{}).items()}
    def draws(s):
        return sorted((e['grove'],-e['stock_delta']) for e in turn['events'] if e['kind']=='forest_stock_drawn' and e['seat']==s)
    def wood(s):
        return next(e['timber'] for e in turn['events'] if e['kind']=='production' and e['seat']==s)
    if probe and not any(published_quote(c,probe,season) is not None for season in geo.SEASONS):
        raise ValueError('Author probe has no published path in any season')
    for s,o in obs.items():
        m=Reflection(c,s);mk=m.tile
        diffs={k:mask_difference((mk[t] for t in trans.get(k,[])),trans.get(k,[])) for k in route_cols}
        diffs['directed_river_reaches']=mask_difference(((mk[u],mk[v]) for u,v in route),route)
        diffs['transport_disruptions']=mask_difference(((n,remap_closure(e,m)) for n,e in cuts),cuts)
        diffs['land_route_disruptions']=mask_difference(((n,remap_closure(e,m)) for n,e in land_cuts),land_cuts)
        diffs['usable_groves']=mask_difference((mk[t] for t in anchor.get('resources',{}).get('usable',[])),
                                              o.get('resources',{}).get('usable',[]))
        diffs['visible_grove_stocks']=mask_difference(((mk[t],b,r) for t,b,r in parcels(anchor)),parcels(o))
        diffs={k:v for k,v in diffs.items() if v['missing'] or v['extra']}
        stage={}
        if probe:
            mirrored=[(mk[x],mk[b]) for x,b in probe]
            schedules=[('season:'+season,season,()) for season in geo.SEASONS]
            schedules.extend((f'disruption:{n}',engine.season(c,n-1)[0].split()[0].lower(),
                              tuple(e for t,e in cuts if n==t)) for n in sorted({t for t,e in cuts}))
            for case,season,closed in schedules:
                for mode,p,q in [('forward',probe,mirrored),('reverse',probe[::-1],mirrored[::-1])]:
                    base=published_quote(c,p,season,closed);test=published_quote(c,q,season,closed)
                    stage[case+':'+mode]={'anchor':base,'mirror':test,'matches':base==test}
        rotated_draws=sorted((mk[k],v) for k,v in draws('a'))
        report[s]={'mirrored_home_correct':mk[anchor['home']]==o['home'],
                   'opening_stocks_match':anchor['own']==o['own'],
                   'terrain_mismatch_tiles':sorted(mk[k] for k,v in terrain.items() if terrain[mk[k]]!=v),
                   'mask_differences':diffs,'quote_profile':stage,
                   'authored_wood':{'mirrored_draw_expected':rotated_draws,'actual_draw':draws(s),
                                    'same_draw_parcels':rotated_draws==draws(s),'same_timber_produced':wood(s)==wood('a'),
                                    'timber_produced':wood(s)}}
    pass_=all(t['mirrored_home_correct'] and t['opening_stocks_match'] and not t['terrain_mismatch_tiles']
              and not t['mask_differences'] and all(q['matches'] for q in t['quote_profile'].values())
              for t in report.values())
    return {'seed':c['seed'],'scenario_sha256':engine.digest(engine.scenario_state(c)),
            'tiles_sha256':engine.digest(c['tiles']),'initial_sha256':engine.digest(w),
            'static_geography_pass':pass_,'functional_opening_timber_parity':all(
                t['authored_wood']['same_timber_produced'] for t in report.values()),
            'strict_opening_extraction_path_parity':all(t['authored_wood']['same_draw_parcels'] for t in report.values()),
            'verified_authored_opening_replay_sha256':r['replay_sha256'],
            'seats':report,'limitations':['No forced scenario edits, model calls, or claims about later choices.',
            'Quoted ports are explicit hypothetical publicly charted author probes, not built in the replay.',
            'True counts do not imply identical depletion: inspect actual parcel paths. No later throughput or traffic proof.']}


def demo(seed):
    """Author two parallel local-river profiles under all four geometric reflections."""
    raw=engine.scenario_state(engine.load_config())
    raw.update(title='Mirrored opening geography • author check',seed=seed,turns=4,extended=True,civic=True,
               resources=True,drought_turns=[],study_target_order='mirrored_study_v1')
    c=engine.prepare(raw)
    ports=('t-10-04','t-10-05');river=('t-11-04','t-11-05')
    # These stored features are NOT authored as built ports in the opening.
    norm=[Reflection(c,s).tile for s in SEATS]
    raw['terrain_overrides']={m[p]:'plains' for m in norm for p in ports}
    waters=[tuple(m[x] for x in river) for m in norm]
    raw['transport']={'sea_tiles':sorted({m['t-11-03'] for m in norm}),
        'river_reaches':[{'from':u,'to':v} for u,v in waters],
        'public_water_tiles':sorted({t for pair in waters for t in pair}),
        'public_port_sites':sorted({m[p] for m in norm for p in ports}),
        'disruptions':[{'turn':2,'edge':geo.edge_id('river',u,v)} for u,v in waters]}
    return raw,tuple(zip(ports,river))


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--scenario',type=Path)
    cli.add_argument('--probe',nargs=2,metavar=('LAND@BERTH','LAND@BERTH'),
                     help='Two declared public port sites and berths on a custom scenario')
    cli.add_argument('--require-static-parity',action='store_true')
    cli.add_argument('--require-exact-extraction-paths',action='store_true')
    cli.add_argument('--out',type=Path)
    args=cli.parse_args()
    if not studio_host_allowed():raise RuntimeError('Mac Studio only')
    if args.scenario:
        probe=[tuple(x.split('@')) for x in args.probe] if args.probe else None
        if probe and any(len(x)!=2 for x in probe):cli.error('--probe doors must use LAND@BERTH')
        result={'authored':audit(json.loads(args.scenario.read_text()),probe)}
    else:
        result={str(seed):audit(*demo(seed)) for seed in HOLDOUTS}
    data=json.dumps(result,indent=2,sort_keys=True)+'\n'
    if args.out:
        args.out.parent.mkdir(parents=True,exist_ok=True)
        with args.out.open('x') as f:f.write(data)
    else:print(data,end='')
    if args.require_static_parity and not all(x['static_geography_pass'] for x in result.values()):
        raise SystemExit('Mirrored founding geography or published route profile differs')
    if args.require_exact_extraction_paths and not all(x['strict_opening_extraction_path_parity'] for x in result.values()):
        raise SystemExit('Real matched founding actions draw from different mirrored parcels')


if __name__=='__main__':main()
