"""Optional founding choice before the first season (P01, opt-in scenario field).

With ``founding_choice`` in a scenario, no settlement exists at the start. Each seat
sees a list of candidate home sites with facts computed from the public map and
measured from its own arrival point, and picks one with a priority and statement,
through the ordinary decision path (validate, prompt, grammar, interpret, live.py).

Picks are simultaneous. A site picked by one seat becomes its home. When several seats
pick the same site a recorded seeded draw decides: the lowest
sha256([FOUNDING, seed, round, site, seat]) wins. Losers pick again next round from the
sites still open. After the last round any seat still without a site is given, in
seeded order, the open site nearest its arrival point. Every pick, stated reason,
conflict and fallback is an event private to the seat it concerns; researchers see all
of them, plus the full draw table, in the replay.

Seats never learn who founded where: later rounds show only which candidates are no
longer open. Without the field nothing here runs.
"""
from collections import Counter
import copy
import json

ORDERS = ('found_home',)
VERSION = 1
DEFAULT_ROUNDS = 3
MAX_ROUNDS = 4
MIN_CANDIDATES = 4
MAX_CANDIDATES = 16
SPACING = 5      # same minimum distance as founding_positions
SIGHT = 2        # a home's initial sight radius
# Quadrant-a coordinates tried, in order, for the default set's second site per quadrant.
# Every one keeps 5+ tiles from the default home and from its own reflections.
SECOND_SITES = ((9, 2), (3, 2), (2, 5), (2, 3), (2, 2))
FOUNDING = 'founding_choice'
CONFLICT_RULE = ('When several seats pick the same site in a round, the lowest '
                 'sha256([founding_choice, seed, round, site, seat]) wins it; the others '
                 'choose again next round from the sites still open.')
FALLBACK_RULE = ('After the last round, seats still without a site are ordered by '
                 'sha256([founding_choice_fallback, seed, seat]); each in turn is given the open '
                 'site nearest its arrival point, ties broken by '
                 'sha256([founding_choice_fallback_site, seed, seat, site]).')
PROMPT = (
    "Before the first season, choose where your people found their home settlement. "
    "Every seat picks one listed candidate tile at the same time; other seats do not see your pick. "
    "A site picked by one seat becomes its home. "
    + CONFLICT_RULE + " " + FALLBACK_RULE + " "
    "Candidate facts come from the public map: terrain, water (distance to the nearest river tile, "
    "river tiles within 2), terrain counts within 2 tiles (a home's starting sight), distance from "
    "your arrival point and distance to every other candidate. Later, plains outposts add food and "
    "forest outposts add timber (up to 3 each); river tiles cannot be claimed. "
    "No workers are assigned before founding: use 0 for farm, wood and effort. Order is found_home "
    "and target is one listed candidate tile ID. Return a single JSON object with farm, wood, effort, "
    "order, target, priority, statement. Priority and statement are short recorded text about your "
    "choice, not hidden reasoning; other seats do not see them.")
# Optional (text_limits): the prompt states the limits the engine enforces, and a rejected attempt is told them.
TEXT_SENTENCE = ("Priority and statement are short recorded text about your "
                 "choice, not hidden reasoning; other seats do not see them.")
LIMITS_SENTENCE = ("Priority ({priority[min]} to {priority[max]} characters) and statement ({statement[min]} to "
                   "{statement[max]} characters) are short recorded text about your choice, not hidden reasoning; "
                   "other seats do not see them. Longer text is rejected.")
RETRY_NOTE = (" Priority must be {priority[min]} to {priority[max]} characters and statement "
              "{statement[min]} to {statement[max]} characters.")
TEXT_ERRORS = ('Invalid priority field', 'Invalid statement field')
# Optional (candidate_order: seeded): each seat's list is in a seeded order instead of nearest first, so a
# study can tell "chose the nearest site" apart from "chose the first site listed".
ORDERS_OF_LISTING = ('nearest', 'seeded')
NEAREST_SENTENCE = "Candidates are listed nearest your arrival first."
SEEDED_SENTENCE = "Candidates are listed in a seeded random order, not by distance."
OPTIONAL_NOTES = ("Priority and statement can each be empty when you have nothing to say. They are "
                  "recorded text, not hidden reasoning; up to 512 characters each; other seats do not see them.")


def _engine():
    import engine
    return engine


def distance(a, b):
    ax, ay = _xy(a)
    bx, by = _xy(b)
    return abs(ax - bx) + abs(ay - by)


def _xy(tile):
    _, x, y = tile.split('-')
    return int(x), int(y)


def arrival(seat):
    """Where a seat's people arrive: its default founding tile. Distances are measured from here."""
    E = _engine()
    return E.tile_id(*E.HOMES[seat])


def default_candidates(c):
    """The four default homes plus, per quadrant, the reflections of the first listed
    second site whose four reflections are all plains on this map."""
    E = _engine()
    import mirror_symmetry as ms
    index = E.byid(c)
    homes = [E.tile_id(*E.HOMES[s]) for s in E.SEATS]
    for x, y in SECOND_SITES:
        group = [E.tile_id(*ms.reflect_xy(x, y, s, c['map_width'], c['map_height'])) for s in E.SEATS]
        if all(index[t]['terrain'] == 'plains' for t in group):
            return sorted(homes + group)
    raise ValueError('founding_choice: this map has no default second founding site in any quadrant; '
                     'list candidates explicitly')


def prepare(c, raw, data):
    """Validate and normalise the field. The stored form lists every candidate explicitly."""
    E = _engine()
    if (type(raw) is not dict or raw.get('version') != VERSION or
            set(raw) - {'version', 'candidate_set', 'candidates', 'rounds', 'text_limits', 'candidate_order'}):
        raise ValueError('founding_choice must be {version: 1, candidate_set?: default|listed, '
                         'candidates?: [tile IDs], rounds?: 1-4, text_limits?: true|false, '
                         'candidate_order?: nearest|seeded}')
    if raw.get('candidate_order', 'nearest') not in ORDERS_OF_LISTING:
        raise ValueError('founding_choice candidate_order must be nearest or seeded')
    if 'text_limits' in raw and type(raw['text_limits']) is not bool:
        raise ValueError('founding_choice text_limits must be a boolean')
    for other, why in (('founding_positions', 'it replaces fixed founding positions'),
                       ('economic_play', 'economic_play needs fixed founding positions when the scenario is prepared'),
                       ('lineage', 'a fork continues a parent whose homes are already founded')):
        if other in data:
            raise ValueError(f'founding_choice cannot be combined with {other}: {why}')
    rounds = raw.get('rounds', DEFAULT_ROUNDS)
    if not E.integer(rounds, 1, MAX_ROUNDS):
        raise ValueError(f'founding_choice rounds must be an integer from 1 to {MAX_ROUNDS}')
    kind = raw.get('candidate_set', 'listed' if 'candidates' in raw else 'default')
    if kind not in ('default', 'listed'):
        raise ValueError('founding_choice candidate_set must be default or listed')
    if kind == 'default':
        candidates = default_candidates(c)
        if 'candidates' in raw and raw['candidates'] != candidates:
            raise ValueError('founding_choice candidates differ from the default set for this map')
    else:
        candidates = raw.get('candidates')
        if (type(candidates) is not list or any(type(t) is not str for t in candidates)
                or len(set(candidates)) != len(candidates)
                or not MIN_CANDIDATES <= len(candidates) <= MAX_CANDIDATES):
            raise ValueError(f'founding_choice candidates must list {MIN_CANDIDATES}-{MAX_CANDIDATES} distinct tile IDs')
        candidates = sorted(candidates)
    index = E.byid(c)
    for t in candidates:
        tile = index.get(t)
        if (not tile or tile['terrain'] != 'plains' or not 2 <= tile['x'] < c['map_width'] - 2
                or not 2 <= tile['y'] < c['map_height'] - 2):
            raise ValueError(f'founding_choice candidate {t} must be interior plains with a full initial sight radius')
    for n, a in enumerate(candidates):
        for b in candidates[n + 1:]:
            if distance(a, b) < SPACING:
                raise ValueError(f'founding_choice candidates {a} and {b} are closer than {SPACING} tiles')
    return {'version': VERSION, 'candidate_set': kind, 'candidates': candidates, 'rounds': rounds,
            **({'text_limits': True} if raw.get('text_limits') else {}),
            **({'candidate_order': 'seeded'} if raw.get('candidate_order') == 'seeded' else {})}


def start(c):
    E = _engine()
    return {'version': VERSION, 'round': 0, 'settled': {}, 'history': {s: [] for s in E.SEATS},
            'complete': False}


def waiting(f):
    E = _engine()
    return [s for s in E.SEATS if s not in f['settled']]


def site_facts(c, site, seat):
    """Facts about one candidate from the public map, measured from this seat's arrival."""
    E = _engine()
    index = E.byid(c)
    t = index[site]
    nearby = Counter(index[k]['terrain'] for k in E.near(t['x'], t['y'], SIGHT) if k != site)
    rivers = [q for q in c['tiles'] if q['terrain'] == 'river']
    water = {'river_distance': min((abs(q['x'] - t['x']) + abs(q['y'] - t['y']) for q in rivers), default=None),
             'river_tiles_within_2': nearby['river']}
    if c.get('extended'):
        spring = E.tile_id(t['x'] + (1 if t['x'] < 12 else -1), t['y'])
        water.update(spring_tile=spring, spring_tile_terrain=index[spring]['terrain'])
    return {'tile': site, 'terrain': t['terrain'], 'water': water,
            'within_2': {k: nearby[k] for k in ('plains', 'forest', 'ridge', 'river')},
            'distance_from_arrival': distance(arrival(seat), site),
            'distance_to_candidates': {k: distance(site, k) for k in c['founding_choice']['candidates'] if k != site}}


def _relative(tile, seat, c):
    import mirror_symmetry as ms
    x, y = _xy(tile)
    rx, ry = ms.reflect_xy(x, y, seat, c['map_width'], c['map_height'])
    return (ry, rx)


def observe(c, f, s):
    """One seat's private founding window: open candidates in its own order, nearest first unless seeded."""
    E = _engine()
    if f['complete'] or s in f['settled']:
        raise ValueError(f'Seat {s} has no founding choice to make')
    k = f['round'] + 1
    spec = c['founding_choice']
    taken = set(f['settled'].values())
    facts = [site_facts(c, t, s) for t in spec['candidates'] if t not in taken]
    facts.sort(key=lambda q: (q['distance_from_arrival'],) + _relative(q['tile'], s, c))
    seeded = spec.get('candidate_order') == 'seeded'
    if seeded:
        # One draw per seat, round and site; a seat's order says nothing about any other seat's.
        facts.sort(key=lambda q: draw(FOUNDING + '_order', c['seed'], k, s, q['tile']))
    obs = {'seat': s, 'name': c['names'][s], 'phase': 'founding', 'turn': 0, 'founding_round': k,
           'season': f"Founding · round {k} of {spec['rounds']}",
           'own': {'workers': 0, 'arriving_workers': c['founding']['workers'], 'food': c['founding']['food'],
                   'timber': c['founding']['timber'], 'capacity': c['founding']['capacity'], 'projects': []},
           'rules': {'cost_effort_timber': {'found_home': [0, 0]}, 'minimum_spacing': SPACING,
                     'sight_radius': SIGHT},
           'order_targets_version': 1,
           'targets': {'found_home': [q['tile'] for q in facts]},
           'founding_choice': {'version': VERSION, 'round': k, 'rounds': spec['rounds'], 'arrival': arrival(s),
                               'candidates': facts, 'unavailable': sorted(taken),
                               'your_earlier_picks': copy.deepcopy(f['history'][s]),
                               'conflict_rule': CONFLICT_RULE, 'fallback_rule': FALLBACK_RULE}}
    if c.get('choice_text_v2'):
        obs['choice_text_v2'] = copy.deepcopy(E.CHOICE_TEXT_V2)
    if c.get('bounded_choice_notes'):
        obs['bounded_choice_notes'] = True
    if seeded:
        obs['founding_choice']['candidate_order'] = 'seeded'
    if spec.get('text_limits'):
        # The limits engine.validate enforces for this observation, stated to the seat.
        explicit = obs.get('choice_text_v2') or {}
        obs['founding_choice']['text_limits'] = {
            k: {'min': 0 if k in explicit else 1, 'max': explicit.get(k, E.TEXT_LIMITS[k])}
            for k in ('priority', 'statement')}
    return obs


def prompt(obs):
    text = PROMPT
    if 'choice_text_v2' in obs:
        text = text.replace("Priority and statement are short recorded text about your choice, not hidden "
                            "reasoning; other seats do not see them.", OPTIONAL_NOTES)
    k = obs['founding_choice']
    if 'text_limits' in k and 'choice_text_v2' not in obs:
        text = text.replace(TEXT_SENTENCE, LIMITS_SENTENCE.format(**k['text_limits']))
    return (text + f"\nROUND={k['round']} of {k['rounds']}. ARRIVAL={k['arrival']}. "
            + (SEEDED_SENTENCE if k.get('candidate_order') == 'seeded' else NEAREST_SENTENCE) + "\n"
            + json.dumps(obs, sort_keys=True, ensure_ascii=True, separators=(',', ':')))


def retry_note(obs, error):
    """Extra text for a retry after a rejected attempt; empty unless text_limits is on and the text was the fault."""
    limits = (obs.get('founding_choice') or {}).get('text_limits')
    if not limits or error not in TEXT_ERRORS:
        return ''
    return RETRY_NOTE.format(**limits)


def fallback(obs):
    k = obs['founding_choice']
    if k.get('candidate_order') == 'seeded':
        # Still the site nearest the arrival point; the first listed of any equally near.
        near = min(k['candidates'], key=lambda q: q['distance_from_arrival'])['tile']
        return {'farm': 0, 'wood': 0, 'effort': 0, 'order': 'found_home', 'target': near,
                'priority': 'Engine fallback',
                'statement': 'No valid founding choice; take the candidate nearest the arrival point.'}
    return {'farm': 0, 'wood': 0, 'effort': 0, 'order': 'found_home',
            'target': obs['targets']['found_home'][0], 'priority': 'Engine fallback',
            'statement': 'No valid founding choice; take the first listed candidate, nearest the arrival point.'}


def draw(*parts):
    return _engine().digest(list(parts))


def resolve(c, f, acts, obs):
    E = _engine()
    spec = c['founding_choice']
    k = f['round'] + 1
    out = copy.deepcopy(f)
    out['round'] = k
    events = []

    def ev(kind, s, text, tile=None, private=True, **kw):
        events.append({'id': f'evt-f{k:02d}-{len(events) + 1:03d}', 'kind': kind, 'seat': s, 'tile': tile,
                       'target_tile': None, 'text': text, 'target_seat': None, 'round': k,
                       **({'private_to': [s]} if private else {}), **kw})

    picks = {}
    for s in sorted(acts):
        a = acts[s]
        site = a['target']
        facts = next((q for q in obs[s]['founding_choice']['candidates'] if q['tile'] == site), None)
        if facts is None:
            ev('founding_pick_refused', s, 'The requested site is not an open listed candidate; no site this round.',
               requested_target=site, reason_code='target_unavailable', priority=a['priority'],
               statement=a['statement'])
            out['history'][s].append({'round': k, 'site': site, 'result': 'refused_not_listed'})
            continue
        picks[s] = site
        ev('founding_pick', s, f'Chose to found the home at {site}.', tile=site, site=site,
           site_facts=copy.deepcopy(facts), priority=a['priority'], statement=a['statement'])
    by_site = {}
    for s, site in picks.items():
        by_site.setdefault(site, []).append(s)
    conflicts = []
    for site in sorted(by_site):
        claimants = sorted(by_site[site])
        via = 'choice'
        winner = claimants[0]
        if len(claimants) > 1:
            via = 'conflict'
            draws = {s: draw(FOUNDING, c['seed'], k, site, s) for s in claimants}
            winner = min(claimants, key=draws.get)
            conflicts.append({'site': site, 'claimants': claimants, 'draws': draws, 'winner': winner})
            for s in claimants:
                won = s == winner
                ev('founding_conflict', s, f"{len(claimants)} seats picked {site}; the seeded draw "
                   f"{'gave it to you' if won else 'went to another seat, so you choose again'}.",
                   tile=site, site=site, claimants=len(claimants), outcome='won' if won else 'lost',
                   draw=draws[s], winning_draw=draws[winner], rule=CONFLICT_RULE)
                if not won:
                    out['history'][s].append({'round': k, 'site': site, 'result': 'lost_draw'})
        out['settled'][winner] = site
        out['history'][winner].append({'round': k, 'site': site, 'result': 'founded'})
        ev('home_founded', winner, f'Founded the home settlement at {site}.', tile=site, site=site, via=via)
    assigned = []
    if k >= spec['rounds']:
        for s in sorted(waiting(out), key=lambda x: draw(FOUNDING + '_fallback', c['seed'], x)):
            home = arrival(s)
            open_sites = [t for t in spec['candidates'] if t not in out['settled'].values()]
            site = min(open_sites, key=lambda t: (distance(home, t), draw(FOUNDING + '_fallback_site', c['seed'], s, t)))
            out['settled'][s] = site
            out['history'][s].append({'round': k, 'site': site, 'result': 'fallback'})
            assigned.append({'seat': s, 'site': site, 'order_draw': draw(FOUNDING + '_fallback', c['seed'], s)})
            ev('founding_fallback', s, f'No site after {k} rounds; given {site}, the open site nearest the arrival point.',
               tile=site, site=site, rule=FALLBACK_RULE, order_draw=assigned[-1]['order_draw'])
            ev('home_founded', s, f'Founded the home settlement at {site}.', tile=site, site=site, via='fallback')
    if not waiting(out):
        out['complete'] = True
        ev('founding_complete', None, 'All four homes are founded; the first season begins.', private=False)
    resolution = {'picks': picks, 'conflicts': conflicts, 'fallback': assigned, 'settled': dict(out['settled'])}
    return out, events, resolution


def record(c, f, decisions):
    """Resolve one founding round from the decisions of the seats still choosing."""
    E = _engine()
    if f['complete']:
        raise ValueError('Founding is already complete')
    seats = waiting(f)
    if type(decisions) is not dict or set(decisions) != set(seats):
        raise ValueError('Founding decisions are required from exactly the seats still choosing')
    obs = {s: observe(c, f, s) for s in seats}
    acts = {s: E.validate(decisions[s]['action'], obs[s]) for s in seats}
    after, events, resolution = resolve(c, f, acts, obs)
    return {'round': after['round'], 'phase': 'founding', 'before': copy.deepcopy(f), 'after': after,
            'observations': obs, 'decisions': copy.deepcopy(decisions), 'events': events,
            'resolution': resolution, 'checkpoint_sha256': E.digest(after)}


def resume(c, rounds):
    """Replay recorded founding rounds exactly; any difference is an error."""
    if type(rounds) is not list or len(rounds) > c['founding_choice']['rounds']:
        raise ValueError('Founding record has more rounds than the scenario allows')
    f = start(c)
    for i, old in enumerate(rounds):
        new = record(c, f, old.get('decisions') if type(old) is dict else None)
        if new != old:
            raise ValueError(f'Founding round {i + 1} differs from deterministic resolution')
        f = new['after']
    return f
