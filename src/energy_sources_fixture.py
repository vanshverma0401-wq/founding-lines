"""A05 energy sources: the board-to-tool chain under fuel, river, wind and mixed power.

Every arm is the industry_cycle 'restored' game (hub, mill, joinery, two neutral shocks, a worn
road) carried on to round 44, with two scenario changes shared by all arms: a mill stream on
t-14-04 beside the workshop town t-14-03, and drought in rounds 37-39. Only the 'control' arm
leaves out energy_sources, so it is the legacy rule on the same map. Seat b's other orders are the
same in every arm; the energy arms add orders only in rounds where b otherwise does nothing
(22, 34, 39).

Arms:
  control  energy_sources absent: fuel through the hub, the legacy rule.
  fuel     energy_sources on, but b never fits a free source.
  river    b fits a water wheel to the mill in round 22.
  wind     b fits wind sails to the mill in round 22.
  mixed    a water wheel on the mill (round 22); the joinery runs on fuel from round 30 until wind
           sails are fitted to it in round 34.
  switch   the wind arm until the calm round 38 stops the mill; b switches it to fuel in round 39,
           so in the next calm round (41) it runs on paid fuel.
"""
import engine
from orders import interpret
import industry_cycle_fixture as cycle

ARMS = ('control', 'fuel', 'river', 'wind', 'mixed', 'switch')
TURNS = 44
STREAM = 't-14-04'
DROUGHT = (37, 38, 39)
ENERGY = {
    'river': {22: ('install_water_wheel', 'mill-b', 2)},
    'wind': {22: ('install_wind_sails', 'mill-b', 2)},
    'mixed': {22: ('install_water_wheel', 'mill-b', 2), 34: ('install_wind_sails', 'joinery-b', 2)},
    'switch': {22: ('install_wind_sails', 'mill-b', 2), 39: ('set_works_power', 'mill-b@fuel', 0)},
}
# Rounds after industry_cycle's 40: keep the road maintained and make fuel, as before.
LATER = {41: ('none', '', 0), 42: ('make_fuel', cycle.HOME, 2), 43: ('maintain_road', cycle.ROAD, 1),
         44: ('none', '', 0)}


def plan(arm, now):
    return ENERGY.get(arm, {}).get(now) or LATER.get(now) or cycle.plan('restored', now)


def config(arm, **changes):
    """Scenario for one arm; changes (e.g. terrain_overrides) build legality variants."""
    if arm not in ARMS: raise ValueError('Unknown authored arm')
    raw = cycle.config()
    raw.update(title='Industrial Recovery • Energy Sources', turns=TURNS, drought_turns=list(DROUGHT))
    raw['terrain_overrides'][STREAM] = 'river'
    if arm != 'control': raw['energy_sources'] = True
    raw.update(changes)
    return raw


def decide(arm, c, w, i):
    now = i + 1; ds = {}
    for s in engine.SEATS:
        o = engine.observe(c, w, s, i); n = o['own']['workers']
        order, k, eff = plan(arm, now) if s == 'b' else cycle.BASE.get(now, {}).get(s, ('none', '', 0))
        wood = min(n - eff, 3)
        a = dict(order=order, target=k, effort=eff, wood=wood, farm=n - eff - wood,
                 priority='Authored energy sources', statement='Fictional scripted check, no inference.')
        try:
            a = engine.validate(interpret(a, o), o)
        except ValueError as e:
            raise ValueError(f'{arm} {now}/{s} {order} {k}: {e}') from e
        ds[s] = {'source': 'scripted', 'attempts': [], 'action': a}
    return ds


def run(arm):
    c = engine.prepare(config(arm)); w = engine.start(c); rows = []
    for i in range(c['turns']):
        t = engine.record(c, w, decide(arm, c, w, i), i); rows.append(t); w = t['after']
    r = engine.make_replay(c, {s: 'Authored fixture' for s in engine.SEATS}, rows, 'scripted',
                           {'purpose': 'one board-to-tool chain under fuel, river, wind and mixed power',
                            'arm': arm})
    engine.verify(r)
    return r
