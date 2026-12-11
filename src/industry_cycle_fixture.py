"""A05 scripted proof: timber, fuel, a service hub, a mill and a joinery run as one supply chain.

The game is the yard repair game ('repair' arm of yard_repair_fixture) carried on to round 40:
seat b adds a joinery, so the mill's boards become market tools, and a second neutral shock
faults the hub again in round 34.

Arms (identical until round 25):
  restored   - b books the yard-timber repair in round 25; once the chain runs again a tool it
               made itself repairs the hub after the second shock.
  unrestored - b declines that repair; the same later orders find the chain stopped.
"""
import engine
from infrastructure import YARD_REPAIR
from orders import interpret
from workshop_freight_fixture import BASE, config as freight_config
from yard_repair_fixture import B, HOME, HUB, ROAD, TOWN

ARMS = ('restored', 'unrestored')
TURNS = 40
SHOCKS = (22, 34)
DECLINE = 25
LATER = {
    28: ('make_fuel', HOME, 2), 29: ('make_tools', HOME, 3), 30: ('install_joinery', TOWN, 2),
    31: ('make_fuel', HOME, 2), 32: ('maintain_road', ROAD, 1), 33: ('make_fuel', HOME, 2),
    35: ('repair_hub', HUB, 2), 36: ('make_fuel', HOME, 2), 37: ('maintain_road', ROAD, 1),
    38: ('make_fuel', HOME, 2), 39: ('none', '', 0), 40: ('maintain_road', ROAD, 1),
}


def plan(arm, now):
    if now == DECLINE and arm == 'unrestored':
        return ('none', '', 0)
    return LATER.get(now) or B.get(now) or BASE.get(now, {}).get('b', ('none', '', 0))


def config():
    raw = engine.scenario_state(freight_config('held'))
    raw.update(title='Industrial Recovery • Board to Tool Cycle', turns=TURNS, colonies=True,
               infrastructure={'shock_turns': list(SHOCKS), 'yard_repair': True})
    raw['terrain_overrides']['t-14-03'] = 'plains'
    return raw


def decide(arm, c, w, i):
    now = i + 1; ds = {}
    for s in engine.SEATS:
        o = engine.observe(c, w, s, i); n = o['own']['workers']
        order, k, eff = plan(arm, now) if s == 'b' else BASE.get(now, {}).get(s, ('none', '', 0))
        wood = min(n - eff, 3)
        a = dict(order=order, target=k, effort=eff, wood=wood, farm=n - eff - wood,
                 priority='Authored supply chain', statement='Fictional scripted check, no inference.')
        ds[s] = {'source': 'scripted', 'attempts': [], 'action': engine.validate(interpret(a, o), o)}
    return ds


def run(arm):
    if arm not in ARMS: raise ValueError('Unknown authored arm')
    c = engine.prepare(config()); w = engine.start(c); rows = []
    for i in range(c['turns']):
        t = engine.record(c, w, decide(arm, c, w, i), i); rows.append(t); w = t['after']
    r = engine.make_replay(c, {s: 'Authored fixture' for s in engine.SEATS}, rows, 'scripted',
                           {'purpose': 'supply chain loss, substitute repair and repeated board-to-tool cycles',
                            'arm': arm})
    engine.verify(r)
    return r
