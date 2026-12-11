"""Authoritative Studio scenario preview and future-only fork validation."""
from pathlib import Path

import branching
import engine

BASE_SCENARIOS = (
    'scenario-timed-neutral.json', 'scenario-timed-sandbox.json',
    'scenario-full-sandbox.json', 'scenario-linked-histories.json', 'scenario.json',
    'scenario-full-scope-candidate.json', 'scenario-full-scope-development.json',
    'scenario-studio-release-acceptance.json', 'scenario-study-fair-start.json',
    'scenario-study-founding-choice-symmetric.json', 'scenario-study-founding-choice-asymmetric.json',
    'scenario-study-optional-rules.json',
)

def preview(draft):
    cfg = engine.prepare(draft)
    result = {
        'scenario': engine.scenario_state(cfg),
        'tiles': cfg['tiles'],
        'width': cfg['map_width'],
        'height': cfg['map_height'],
    }
    choice = cfg.get('founding_choice')
    if choice:
        # Homes are chosen in play, so the map shows where each town arrives and what it may choose.
        import founding_choice
        result['foundings'] = {s: founding_choice.arrival(s) for s in engine.SEATS}
        result['founding_choice'] = {k: choice[k] for k in ('candidate_set', 'candidates', 'rounds')}
    else:
        result['foundings'] = engine.founding_sites(cfg)
    return result

def starter(root, name):
    if name not in BASE_SCENARIOS:
        raise ValueError('Choose a listed base scenario')
    return preview(engine.scenario_state(engine.load_config(Path(root) / name)))

FORK_PLAN_SCHEMA = 'founding-lines-future-plan-v1'


def fork(raw):
    if type(raw) is not dict or set(raw) not in ({'parent','turn','future'},{'parent','plan'}):
        raise ValueError('Provide an exact parent and future edits or a saved fork plan')
    if type(raw['parent']) is not dict:
        raise ValueError('Parent must be an exact replay object')
    from copy import deepcopy

    parent = raw['parent']
    imported = raw.get('plan')
    if 'plan' in raw:
        if (type(imported) is not dict or
            set(imported)!={'schema','turn','future','lineage','scenario_sha256','plan_sha256'} or
            imported['schema']!=FORK_PLAN_SCHEMA or type(imported['lineage']) is not dict or
            imported['plan_sha256']!=engine.digest({k:v for k,v in imported.items() if k!='plan_sha256'})):
            raise ValueError('Invalid or changed saved fork plan')
        if imported['lineage'].get('parent_replay')!=parent.get('replay_sha256'):
            raise ValueError('This saved plan requires its original exact parent replay')
        turn,future=imported['turn'],imported['future']
    else:
        turn,future=raw['turn'],raw['future']
    draft, history = branching.branch(parent, turn, future=future, preview_timed=True,preview_authored=True)
    result = preview(draft)
    result['inherited_rounds'] = len(history)
    result['continuation'] = {
        'scripted':'Authored analysis only; model launch disabled',
        'local-models':'legacy Studio runner',
        'timed-models':'verified preview; use separate short local timed-child preflight for an eligible archived replay',
    }[parent['mode']]
    result['lineage'] = draft['lineage']
    core={'schema':FORK_PLAN_SCHEMA,'turn':turn,'future':deepcopy(future),'lineage':draft['lineage'],
          'scenario_sha256':engine.digest(result['scenario'])}
    plan={**core,'plan_sha256':engine.digest(core)}
    if 'plan' in raw and plan!=imported:
        raise ValueError('Saved plan does not reconstruct the same checkpoint or scenario')
    result['fork_plan']=plan
    return result


def register(root, draft):
    """Store a normalized, immutable-by-name local match scenario."""
    import json
    import os

    result = preview(draft)
    value = result['scenario']
    if 'lineage' in value:
        raise ValueError('A fork cannot launch as a fresh match. Export it with its parent instead.')
    if 'founding_choice' in value:
        raise ValueError('A founding-choice scenario cannot be used in New match: timed matches do not run the '
                         'founding rounds. Export it and run it with the live runner instead.')
    digest = engine.digest(value)
    path = Path(root) / ('scenario-custom-' + digest + '.json')
    recipe = (json.dumps(value, sort_keys=True, indent=2) + '\n').encode()
    try:
        with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), 'wb') as f:
            f.write(recipe)
    except FileExistsError:
        if path.is_symlink() or not path.is_file() or path.read_bytes() != recipe:
            raise ValueError('Studio scenario name already exists with different contents')
    return {'file': path.name, 'scenario_sha256': digest, 'title': value['title']}


def schedule_droughts(raw):
    """Materialize a reproducible schedule without changing the engine's event grammar."""
    import hashlib

    keys = {'scenario', 'first', 'last', 'count', 'seed', 'merge'}
    if type(raw) is not dict or set(raw) != keys or type(raw['merge']) is not bool:
        raise ValueError('Specify range, count, seed and merge for drought scheduling')
    s = preview(raw['scenario'])['scenario']
    first, last, count, seed = (raw[k] for k in ('first','last','count','seed'))
    if (any(type(n) is not int for n in (first,last,count,seed)) or
        not 1<=first<=last<=s['turns'] or not 0<count<=last-first+1 or not 0<=seed<2**31):
        raise ValueError('Use whole turns in range, a positive count and a nonnegative 32-bit seed')
    base = set(s['drought_turns']) if raw['merge'] else set()
    remaining = sorted(set(range(first,last+1))-base)
    if count>len(remaining):
        raise ValueError('Not enough unassigned turns in the range')
    ranked = sorted(remaining,key=lambda day:hashlib.sha256(f'founding-lines:drought:v1:{seed}:{day}'.encode()).digest())
    chosen = sorted(ranked[:count])
    s['drought_turns'] = sorted(base|set(chosen))
    result = preview(s)
    result['generated_droughts'] = chosen
    return result
