"""Authored matched meal-urgency fixture: no provider, no policy recommendation."""
from host_policy import studio_host_allowed
import argparse
import json
from pathlib import Path
import socket

import engine
from orders import interpret, model_grammar

SEEDS = {'primary': 448931, 'held_out': 358578464}
CONDITIONS = ('lean', 'buffered')
BRANCHES = ('harvest', 'scout', 'wait')
ROLE = 'a'


def scenario(seed):
    raw = engine.scenario_state(engine.load_config())
    raw.update(title='Matched Harvest Stakes', seed=seed, turns=4, extended=True,
               drought_turns=[], affordance_profile=3, study_target_order='mirrored_study_v1')
    raw['founding']['food'] = 14
    return engine.prepare(raw)


def decision(obs, farm, wood, order='none', target=''):
    d = {'farm': farm, 'wood': wood, 'effort': obs['own']['workers']-farm-wood,
         'order': order, 'target': target,
         'priority': 'Authored mechanism check', 'statement': 'Not a model decision.'}
    return {'source':'scripted', 'attempts':[], 'action':engine.validate(interpret(d,obs),obs)}


def case(cfg, condition, choice):
    if condition not in CONDITIONS or choice not in BRANCHES:
        raise ValueError('Unknown fixture arm')
    w = engine.start(cfg); records = []
    for i in range(4):
        obs = {s:engine.observe(cfg,w,s,i) for s in engine.SEATS}
        actor = obs[ROLE]
        if i == 0:
            # Fixed rule: first item from the observed private, mirror-ordered list.
            tile = actor['targets']['plant'][0]
            field = 'field-'+tile
            action = decision(actor,4,6,'plant',tile)
        elif i == 1:
            action = decision(actor,4,6,'tend',field)
        elif i == 2:
            # Keep timber and field work identical. Only extra basic food produced
            # by a banked labor-vs-effort allocation distinguishes the histories.
            action = decision(actor,2 if condition=='lean' else 6,4,'tend',field)
        else:
            target = {'harvest':field,'scout':actor['targets']['scout'][0],'wait':''}[choice]
            action = decision(actor,5,6,'none' if choice=='wait' else choice,target)
        decisions = {s:decision(obs[s],5,7) for s in engine.SEATS}
        decisions[ROLE] = action
        row = engine.record(cfg,w,decisions,i)
        records.append(row);w=row['after']
    replay = engine.make_replay(cfg,{s:'Authored fixture' for s in engine.SEATS},records,'scripted',
                                {'purpose':'paired immediate meal stakes, not model behavior'})
    engine.verify(replay)
    checkpoint = engine.resume(cfg,records[:3])
    if engine.record(cfg,checkpoint,records[3]['decisions'],3)!=records[3]:
        raise AssertionError('Checkpoint continuation diverged')
    return replay


def summarize(row):
    ev = [e for e in row['events'] if e['seat']==ROLE]
    e = {event['kind']:event for event in ev}
    return {'opening_food':row['before']['seats'][ROLE]['food'],'served_meals':e['meals']['food'],
            'unserved_meals':e['meals']['unfed'],'stored_food_after':row['after']['seats'][ROLE]['food'],
            'harvest_food':e.get('field_harvested',{}).get('food',0),
            'scouted_tiles':len(e.get('scouted',{}).get('revealed',[])),
            'checkpoint_sha256':row['checkpoint_sha256']}


def paired(seed):
    cfg = scenario(seed)
    replays = {arm:{branch:case(cfg,arm,branch) for branch in BRANCHES} for arm in CONDITIONS}
    lean,buffered = [replays[a]['wait']['turns'][-1] for a in CONDITIONS]
    a,b = [x['observations'][ROLE] for x in (lean,buffered)]
    for r in replays.values():
        baseline = r['wait']['turns'][-1]
        if any(t['turns'][-1]['observations']!=baseline['observations'] or
               t['turns'][-1]['before']!=baseline['before'] for t in r.values()):
            raise AssertionError('Branch did not use the exact fixed decision snapshot')
    differing = changed(a,b)
    if differing != [['own','food']]:
        raise AssertionError(f'Resolve unexpected observation covariates: {differing!r}')
    if any(lean['observations'][s]!=buffered['observations'][s] for s in engine.SEATS if s!=ROLE):
        raise AssertionError('Rival learned the manipulated stock')
    grammar = model_grammar(a,engine.allowed_orders(a))
    if (a['targets']!=b['targets'] or grammar!=model_grammar(b,engine.allowed_orders(b)) or
            engine.action_schema(a)!=engine.action_schema(b)):
        raise AssertionError('Choice controls diverged across conditions')
    stats = {arm:{option:{**summarize(r['turns'][-1]),'replay_sha256':r['replay_sha256']}
                  for option,r in choices.items()} for arm,choices in replays.items()}
    if not (0<stats['lean']['scout']['unserved_meals'] and stats['lean']['harvest']['unserved_meals']==0 and
            all(x['unserved_meals']==0 for x in stats['buffered'].values())):
        raise AssertionError('Fixture does not isolate immediate meal payoff')
    return replays, {'seed':seed,'seat':ROLE,'round':4,'changed_observation_paths':differing,
                    'grammar_sha256':engine.digest(grammar),'state_branches':stats,
                    'scope':'Meal urgency only. Buffered harvest may improve reserves; opportunity cost is scouting.',
                    'limitations':['Authored prehistory differs in basic-farm vs spare-effort allocations at round 3; fresh session only.',
                                   'Private opening food is the only observation difference, but it also changes stock available for any untested action.',
                                   'Tiny extended sandbox, not the timed release scenario, model preference or population estimate.']}


def changed(a,b,path=()):
    if isinstance(a,dict) and isinstance(b,dict):
        if a.keys()!=b.keys():
            return [list(path)]
        return [v for k in sorted(a) for v in changed(a[k],b[k],(*path,k))]
    return [] if a==b else [list(path)]


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('out',type=Path)
    args=parser.parse_args()
    if not studio_host_allowed():raise RuntimeError('Run this fixture on Mac Studio only')
    args.out.mkdir(mode=0o700,parents=True,exist_ok=False)
    receipt={}
    for tag,seed in SEEDS.items():
        replays,receipt[tag]=paired(seed)
        for arm,cases in replays.items():
            for option,replay in cases.items():
                engine.write(replay,args.out/f'{tag}-{arm}-{option}.json')
            obs=cases['wait']['turns'][-1]['observations'][ROLE]
            model_input = {'prompt':engine.prompt(obs),'grammar':model_grammar(obs,engine.allowed_orders(obs)),
                           'schema':engine.action_schema(obs)}
            engine.write(model_input,args.out/f'{tag}-{arm}-model-input.json')
    engine.write(receipt,args.out/'receipt.json')
    print(json.dumps(receipt,sort_keys=True))


if __name__=='__main__':
    main()
