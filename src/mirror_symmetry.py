"""Mirror symmetry of a map plus its founding positions, under the mirrored-study reflection.

The reflection is the one the mirrored fair-start study already uses
(study_order.relative_order, study_opening_fairness.Reflection and
resources.prepare_extraction): seat a is the anchor, seat b's view mirrors x, seat c's
mirrors y and seat d's mirrors both. A map plus founding positions is 'symmetric' when
every tile has the same terrain as its x-mirror and its y-mirror, and each seat's
founding tile is the reflection of seat a's founding tile for that seat. Anything else
is 'asymmetric'. Before a founding choice is made, the candidate set takes the place of
the founding positions: it is symmetric when it maps onto itself under both mirrors.

This module only reports. It never repairs a map or moves a settlement.
"""
SEATS = ('a', 'b', 'c', 'd')
REFLECTION = 'mirrored_study_v1'
RULE = ("seat a is the anchor; seat b mirrors x, seat c mirrors y and seat d mirrors both "
        "(width-1-x, height-1-y), as in study_order and study_opening_fairness")
EXAMPLES = 5


def flips(seat):
    return seat in ('b', 'd'), seat in ('c', 'd')


def reflect_xy(x, y, seat, width, height):
    fx, fy = flips(seat)
    return (width - 1 - x if fx else x, height - 1 - y if fy else y)


def tile_id(x, y):
    return f"t-{x:02d}-{y:02d}"


def parse(tile):
    _, x, y = tile.split('-')
    return int(x), int(y)


def reflect(tile, seat, width, height):
    return tile_id(*reflect_xy(*parse(tile), seat, width, height))


def _terrain(tiles, width, height):
    grid = {(t['x'], t['y']): t['terrain'] for t in tiles}
    bad = []
    for (x, y) in sorted(grid, key=lambda p: (p[1], p[0])):
        for mirror in ('b', 'c'):
            q = reflect_xy(x, y, mirror, width, height)
            if grid.get(q) != grid[(x, y)]:
                bad.append({'tile': tile_id(x, y), 'terrain': grid[(x, y)],
                            'mirror': tile_id(*q), 'mirror_terrain': grid.get(q)})
                break
    return {'status': 'asymmetric' if bad else 'symmetric',
            'mismatched_tiles': len(bad), 'examples': bad[:EXAMPLES]}


def _sites(sites, width, height):
    anchor = sites['a']
    wrong = {s: {'expected': reflect(anchor, s, width, height), 'actual': sites[s]}
             for s in SEATS if sites[s] != reflect(anchor, s, width, height)}
    return {'status': 'asymmetric' if wrong else 'symmetric',
            'sites': {s: sites[s] for s in SEATS}, 'mismatches': wrong}


def _candidates(candidates, width, height):
    present = set(candidates)
    missing = sorted({reflect(t, s, width, height) for t in present for s in ('b', 'c', 'd')} - present)
    return {'status': 'asymmetric' if missing else 'symmetric',
            'candidates': sorted(present), 'missing_reflections': missing}


def symmetry(tiles, width, height, sites=None, candidates=None):
    """Report terrain, founding-site and candidate-set symmetry.

    'status' covers the map plus the founding positions when sites are given, and the map
    plus the candidate set otherwise (before a founding choice has been made).
    """
    out = {'reflection': REFLECTION, 'rule': RULE, 'terrain': _terrain(tiles, width, height)}
    parts = [out['terrain']['status']]
    if sites is not None:
        out['founding'] = _sites(sites, width, height)
        parts.append(out['founding']['status'])
    if candidates is not None:
        out['candidates'] = _candidates(candidates, width, height)
        if sites is None:
            parts.append(out['candidates']['status'])
    out['basis'] = 'map_and_founding_positions' if sites is not None else (
        'map_and_candidate_set' if candidates is not None else 'map_only')
    out['status'] = 'symmetric' if all(p == 'symmetric' for p in parts) else 'asymmetric'
    return out


def from_replay(replay, width=24, height=16):
    """The recorded statement when present, otherwise the same report recomputed from the
    replay's own recorded map and seat homes (works for every replay, old or new)."""
    if 'map_symmetry' in replay:
        return replay['map_symmetry']
    homes = {s: replay['seats'][s]['home'] for s in SEATS}
    return symmetry(replay['tiles'], width, height, sites=homes)


def explain(report):
    """One line saying why a report is asymmetric (empty for a symmetric one)."""
    why = []
    t = report['terrain']
    if t['status'] != 'symmetric':
        e = t['examples'][0]
        why.append(f"{t['mismatched_tiles']} tiles differ from a mirror image "
                   f"(first: {e['tile']} is {e['terrain']}, mirror {e['mirror']} is {e['mirror_terrain']})")
    f = report.get('founding')
    if f and f['status'] != 'symmetric':
        s, m = sorted(f['mismatches'].items())[0]
        why.append(f"founding tile of seat {s} is {m['actual']}, the reflection of seat a's is {m['expected']}")
    k = report.get('candidates')
    if k and report['basis'] == 'map_and_candidate_set' and k['status'] != 'symmetric':
        why.append('candidate set lacks reflections ' + ', '.join(k['missing_reflections'][:EXAMPLES]))
    return '; '.join(why)
