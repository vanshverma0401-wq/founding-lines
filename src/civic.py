"""Deterministic road queues, bilateral freight, and a separate public food reserve.

All lengths and costs are abstract fictional game turns and tokens.
The V1 engine can opt in without changing the legacy replay contract.
"""
from __future__ import annotations

from copy import deepcopy
from contracts import values
from heapq import heappop, heappush

ORDERS = ('build_road', 'work_road', 'cancel_road', 'maintain_road',
          'contribute_food', 'reserve_hold', 'reserve_meals')
RULES = {'road_start_timber': 4, 'road_start_effort': 2,
         'road_total_work': 4, 'road_maintenance_timber': 1,
         'road_maintenance_effort': 1, 'road_upkeep_turns': 4,
         'reserve_contribution': 3, 'reserve_capacity': 24}
PUBLIC_ORDERS = ('contribute_food', 'reserve_hold', 'reserve_meals')
COSTS = {'plains': 2, 'forest': 3, 'ridge': 4}


def initialize(w):
    if 'civic' in w:
        raise ValueError('Civic world already initialized')
    w['civic'] = {'projects': {}, 'roads': {}, 'cargo': {},
                  'reserves': {s: {'food': 0, 'policy': 'hold'} for s in sorted(w['seats'])}}
    return w


def edge_id(a, b):
    return '@'.join(sorted((a, b)))


def coords(k):
    if not isinstance(k, str):
        raise ValueError('Tile ID must be text')
    prefix, x, y = k.split('-')
    if prefix != 't' or len(x) != 2 or len(y) != 2:
        raise ValueError('Use a canonical tile ID')
    return int(x), int(y)


def adjacent(a, b):
    try:
        ax, ay = coords(a)
        bx, by = coords(b)
        return abs(ax - bx) + abs(ay - by) == 1
    except ValueError:
        return False


def connections(c):
    tiles = {t['id']: t for t in c['tiles'] if t['terrain'] in COSTS}
    neigh = {k: [] for k in tiles}
    for k, t in tiles.items():
        x, y = t['x'], t['y']
        for a, b in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            cand = f't-{a:02d}-{b:02d}'
            if cand in tiles:
                neigh[k].append(cand)
    return tiles, {k: sorted(v) for k, v in neigh.items()}


def allowed_roads(c, w, s, obs):
    tiles, edges = connections(c)
    loc = w['civic']
    own_tiles = set(obs['own_tiles'])
    for a in sorted(own_tiles):
        for b in edges.get(a, ()):
            if b in own_tiles and a < b:
                eid = edge_id(a, b)
                if eid not in loc['roads'] and eid not in loc['projects']:
                    yield eid


def observation(c, w, s, obs):
    """Do not expose an enemy edge or a freight leg to nonparticipants."""
    civic = w['civic']
    known = {t for t, v in obs['tiles'].items() if v['status'] == 'known'}
    own = lambda d: {k: deepcopy(x) for k, x in d.items() if x.get('seat') == s}
    projects = own(civic['projects'])
    roads = {k: deepcopy(x) for k, x in civic['roads'].items()
             if x['seat'] == s or all(t in known for t in x['endpoints'])}
    cargo = {k: deepcopy(x) for k, x in civic['cargo'].items()
             if s in (x['seller'], x['buyer'])}
    targets = {'build_road': list(allowed_roads(c, w, s, obs)),
               'work_road': sorted(projects),
               'cancel_road': sorted(projects),
               'maintain_road': sorted(k for k, x in roads.items() if x['seat'] == s)}
    targets.update({k: [obs['home']] for k in PUBLIC_ORDERS})
    return {'projects': projects, 'roads': roads, 'cargo': cargo,
            'reserve': deepcopy(civic['reserves'][s]), 'rules': deepcopy(RULES)}, targets


def route(c, obs, start, finish, visible_roads):
    """Price a shared route only over terrain both parties have observed."""
    index, graph = connections(c)
    if start not in index or finish not in index or start not in obs or finish not in obs or start == finish:
        return None
    q = [(0, (start,), ())]
    done = set()
    while q:
        cost, path, edges = heappop(q)
        a = path[-1]
        if a in done:
            continue
        done.add(a)
        if a == finish:
            return list(path), list(edges)
        for b in graph[a]:
            if b in done or b not in obs:
                continue
            eid = edge_id(a, b)
            road = visible_roads.get(eid, {}).get('condition') == 'open'
            dt = 1 if road else max(COSTS[index[x]['terrain']] for x in (a, b))
            heappush(q, (cost + dt, path + (b,), edges + (dt,)))
    return None


def quote_barter(c,out,observations,homes,seller,buyer):
    """Exact resolver route, using only mutual old sight and currently open known roads."""
    common = set(observations[seller]['tiles']) & set(observations[buyer]['tiles'])
    road_a = observations[seller].get('civic', {}).get('roads', {})
    road_b = observations[buyer].get('civic', {}).get('roads', {})
    roads = {k: x for k, x in out['civic']['roads'].items()
             if k in road_a and k in road_b and all(t in common for t in x['endpoints'])}
    q=observations[seller].get('economy',{}).get('public_charters',{}).get(buyer)
    r=observations[buyer].get('economy',{}).get('public_charters',{}).get(seller)
    public=bool(q and r and q['path']==list(reversed(r['path'])) and q['edge_turns']==list(reversed(r['edge_turns'])))
    trail=(list(q['path']),list(q['edge_turns'])) if public else route(c, common, homes[seller], homes[buyer], roads)
    return trail,public


def dispatch(c, out, trades, observations, homes, i, ev, fail):
    """Replace the instant-transfer success branch after affordability checks.

    `trades` entries are accepting seat, offer, food seller, timber seller.
    Engine rejects oversubscribed trades symmetrically before making this call.
    """
    from affordances import barter_denial
    from barter_collateral import debits
    consumed = set()
    rules = c['rules']
    for s, offer, seller, buyer in trades:
        oid = offer['id']
        if oid in out['civic']['cargo']:
            fail(s, 'this contract already dispatched', **barter_denial(observations[s],oid,'already_dispatched'))
            continue
        trail,public=quote_barter(c,out,observations,homes,seller,buyer)
        if trail is None:
            fail(s, 'no mutually charted land route between the settlements', **barter_denial(observations[s],oid,'no_shared_route'))
            continue
        f, t = values(rules,offer)
        food_now,timber_now=debits(rules,offer)
        if out['seats'][seller]['food'] < food_now or out['seats'][buyer]['timber'] < timber_now:
            fail(s, 'private inventory no longer covers the cargo', **barter_denial(observations[s],oid,'private_stock_shortfall'))
            continue
        out['seats'][seller]['food'] -= food_now
        out['seats'][buyer]['timber'] -= timber_now
        path, durations = trail
        out['civic']['cargo'][oid] = {
            'id': oid, 'status': 'traveling', 'seller': seller, 'buyer': buyer,
            'path': path, 'edge_turns': durations, 'edge_index': 0, 'edge_elapsed': 0,
            'food_tile': path[0], 'timber_tile': path[-1], 'food': f, 'timber': t,
            'departed_turn': i + 1, 'eta_turn': i + 1 + sum(durations), 'settled_turn': None,
        }
        if public:
            out['civic']['cargo'][oid]['path_basis']='public_land_chart'
        private={'private_to':sorted((seller,buyer))} if c.get('affordance_profile') else {}
        out['civic']['cargo'][oid].update(private)
        consumed.add(oid)
        ev('cargo_dispatched', s, f'Dispatched {f} food and {t} timber in opposite directions.',
           where=path[0], target_tile=path[-1], peer=offer['from'], cargo=oid,
           food_reserved=f, timber_reserved=t, eta_turn=i + 1 + sum(durations),
           **({'path_basis':'public_land_chart'} if public else {}),**private,
           **({'prebooked':deepcopy(offer['collateral']),'debit_now':{'food':food_now,'timber':timber_now}}
              if offer.get('collateral') else {}))
    return consumed


def _progress_cargo(out, i, disrupted, ev):
    for oid, x in sorted(out['civic']['cargo'].items()):
        if x['status'] != 'traveling' or x['departed_turn'] >= i + 1:
            continue
        j, path = x['edge_index'], x['path']
        reverse = path.index(x['timber_tile'])
        edges = set()
        if j + 1 < len(path):
            edges.add(edge_id(path[j], path[j + 1]))
        if reverse > 0:
            edges.add(edge_id(path[reverse], path[reverse - 1]))
        seat_a, seat_b = x['seller'], x['buyer']
        audience={'private_to':x['private_to']} if 'private_to' in x else {}
        a, b = out['seats'][seat_a], out['seats'][seat_b]
        if edges & disrupted:
            x.update(status='failed', settled_turn=i + 1)
            a['food'] += x['food']
            b['timber'] += x['timber']
            ev('cargo_failed', seat_a, 'Disrupted edge canceled delivery; reserved goods returned.',
               where=path[j], peer=seat_b, cargo=oid,
               food_returned=x['food'], timber_returned=x['timber'],**audience)
            continue
        x['edge_elapsed'] += 1
        # The two payloads make separate progress over the same frozen path.
        elapsed = sum(x['edge_turns'][:j]) + x['edge_elapsed']
        def reached(ds):
            distance = prefix = 0
            for dt in ds:
                prefix += dt
                if prefix > elapsed:
                    break
                distance += 1
            return distance
        k = reached(x['edge_turns'])
        back = reached(reversed(x['edge_turns']))
        x['food_tile'], x['timber_tile'] = path[k], path[-1 - back]
        x['edge_index'], x['edge_elapsed'] = k, elapsed - sum(x['edge_turns'][:k])
        if k == back == len(path) - 1:
            x.update(status='delivered', settled_turn=i + 1)
            b['food'] += x['food']
            a['timber'] += x['timber']
            ev('cargo_delivered', seat_a, 'Both payloads arrived; destination inventory credited once.',
               where=path[-1], peer=seat_b, cargo=oid,
               food_delivered=x['food'], timber_delivered=x['timber'],**audience)
        elif x['food_tile'] != path[j] or x['timber_tile'] != path[reverse]:
            ev('cargo_progress', seat_a, 'A reserved payload reached the next route tile.',
               where=x['food_tile'], target_tile=x['timber_tile'], peer=seat_b, cargo=oid,**audience)


def advance(c, w, out, active, observations, i, ev, fail, disrupted=()):
    """Progress existing deliveries and then civic actions, before meals."""
    loc = out['civic']
    disruption = set(disrupted)
    _progress_cargo(out, i, disruption, ev)
    for eid, x in sorted(loc['roads'].items()):
        if x['condition'] == 'open' and x['maintain_by'] <= i + 1:
            x['condition'] = 'worn'
            ev('road_worn', x['seat'], 'Road needs maintenance; future journeys lose its speed bonus.',
               where=x['endpoints'][0], target_tile=x['endpoints'][1], edge=eid)
    for s, a in sorted(active.items()):
        kind, target = a['order'], a['target']
        if kind not in ORDERS:
            continue
        ob = observations[s]
        if target not in ob['targets'].get(kind, ()):
            fail(s, 'target unavailable in this observation')
            continue
        seat = out['seats'][s]
        reserve = loc['reserves'][s]
        if kind == 'contribute_food':
            amount = RULES['reserve_contribution']
            if seat['food'] < amount or reserve['food'] + amount > RULES['reserve_capacity']:
                fail(s, 'contribution exceeds available food or public storage')
                continue
            seat['food'] -= amount
            reserve['food'] += amount
            ev('public_contribution', s, 'Moved private food into the public reserve.',
               private_food_delta=-amount, public_food_delta=amount)
        elif kind.startswith('reserve_'):
            before = reserve['policy']
            reserve['policy'] = 'hold' if kind == 'reserve_hold' else 'supplement_meals'
            ev('reserve_policy', s, 'Set public food reserve policy.',
               policy_before=before, policy_after=reserve['policy'])
        elif kind == 'build_road':
            ends = target.split('@')
            r, e = RULES['road_start_timber'], RULES['road_start_effort']
            if (len(ends) != 2 or not adjacent(*ends) or any(out['ownership'].get(t) != s for t in ends)
                or target in loc['roads'] or target in loc['projects']
                or a['effort'] < e or seat['timber'] < r):
                fail(s, 'road requires adjacent owned land, allotted work and timber')
                continue
            seat['timber'] -= r
            loc['projects'][target] = {'id': target, 'seat': s, 'endpoints': ends,
                                       'paid_timber': r, 'work_done': 1, 'queued_turn': i+1}
            ev('road_queued',s,'Reserved timber once and began the road project.',
               where=ends[0],target_tile=ends[1],edge=target,timber_paid=r,work_done=1)
        else:
            bucket = loc['roads'] if kind == 'maintain_road' else loc['projects']
            p = bucket.get(target)
            if not p or p['seat'] != s:
                fail(s, 'project or road is no longer under this seat’s authority')
                continue
            ends = p['endpoints']
            if kind == 'cancel_road':
                del bucket[target]
                ev('road_canceled',s,'Canceled the project; consumed materials were not recovered.',
                   where=ends[0],target_tile=ends[1],edge=target)
            elif any(out['ownership'].get(t) != s for t in ends):
                fail(s, 'endpoints no longer belong to this seat')
            elif kind == 'maintain_road':
                r, e = RULES['road_maintenance_timber'], RULES['road_maintenance_effort']
                if a['effort'] < e or seat['timber'] < r:
                    fail(s, 'not enough maintenance work or timber')
                    continue
                if p['condition'] == 'open' and p['maintain_by'] >= i + 1 + RULES['road_upkeep_turns']:
                    fail(s, 'road is already fully maintained')
                    continue
                seat['timber'] -= r
                p.update(condition='open', maintain_by=i + 1 + RULES['road_upkeep_turns'])
                ev('road_maintained',s,'Maintained the route once with allotted stock.',
                   where=ends[0],target_tile=ends[1],edge=target,timber_paid=r)
            elif a['effort'] < 1:
                fail(s, 'assign work to advance the road')
            else:
                p['work_done'] += min(2, a['effort'])
                if p['work_done'] >= RULES['road_total_work']:
                    loc['roads'][target] = {'id':target,'seat':s,'endpoints':ends,'condition':'open',
                                             'completed_turn':i+1,'maintain_by':i+1+RULES['road_upkeep_turns']}
                    del bucket[target]
                    ev('road_completed',s,'Road opened; future deliveries can use the quicker edge.',
                       where=ends[0],target_tile=ends[1],edge=target)
                else:
                    ev('road_progress',s,'Advanced the road with allotted work.',
                       where=ends[0],target_tile=ends[1],edge=target,work_done=p['work_done'])


def feed(out, s, demand, ev):
    """Draw only the shortage from public stock; engine feeds private food next."""
    reserve = out['civic']['reserves'][s]
    if reserve['policy'] != 'supplement_meals':
        return 0
    used = min(reserve['food'], max(0, demand - out['seats'][s]['food']))
    reserve['food'] -= used
    if used:
        ev('reserve_served',s,'The public reserve covered a private food shortfall.',
           public_food_delta=-used,food_access=used)
    return used
