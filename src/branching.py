"""Build a future-only shock variant without erasing committed outcomes."""
import copy
import engine

FUTURE_KEYS={'drought_turns','credit_freeze_turns','route_disruptions','price_shocks'}

def _tick(key,x):
    return x if key in ('drought_turns','credit_freeze_turns') else (x.get('turn') if type(x) is dict else None)

def branch(parent, committed_turn, droughts=None, *, future=None, preview_timed=False, preview_authored=False):
    engine.verify(parent)
    supported={'local-models','timed-models'} if preview_timed else {'local-models'}
    if preview_authored:supported.add('scripted')
    if parent.get('mode') not in supported:
        raise ValueError('The live branch runner requires a recorded model parent')
    if type(committed_turn) is not int or not 1<=committed_turn<len(parent['turns']):
        raise ValueError('Choose a committed turn before the parent replay’s end')
    data=copy.deepcopy(parent['scenario'])
    patch={} if future is None else future
    if type(patch) is not dict or set(patch)-FUTURE_KEYS:
        raise ValueError('Fork edits only future droughts, credit freezes, route closures and prices')
    patch=copy.deepcopy(patch)
    if droughts is not None:
        if 'drought_turns' in patch:raise ValueError('Specify droughts once')
        patch['drought_turns']=droughts
    if not patch:raise ValueError('Specify at least one future schedule to edit')
    for key,change in patch.items():
        if type(change) is not list or any(type(_tick(key,x)) is not int or _tick(key,x)<=committed_turn for x in change):
            raise ValueError(f'Only {key} strictly after the branch turn can be changed')
        historical=[x for x in data.get(key,[]) if _tick(key,x)<=committed_turn]
        data[key]=historical+sorted(change,key=lambda x:_tick(key,x))
    data['lineage']={'parent_replay':parent['replay_sha256'],'parent_scenario':parent['scenario_sha256'],
                     'committed_turn':committed_turn,'parent_checkpoint':parent['turns'][committed_turn-1]['checkpoint_sha256']}
    cfg=engine.prepare(data)
    records=parent['turns'][:committed_turn]
    engine.resume(cfg,records)
    return engine.scenario_state(cfg),records
