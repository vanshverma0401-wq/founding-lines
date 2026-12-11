"""A05 energy sources: the same board-to-tool chain under fuel, river, wind and mixed power.

Opt-in scenario field energy_sources. A water wheel lets a works beside a river run on the current:
the pond is emptied by ice in winter and fills at half rate in drought. Wind sails let a works on
plains or ridge run on a seeded public wind draw. Fuel through the hub stays the paid, reliable
option. Every stock closes from recorded events every round, nothing goes negative, b's works and
records stay private to b, restart is exact around a freeze, and with the field absent the legacy
rule runs unchanged.
"""
import hashlib
import json
import unittest

import engine as e
import energy_sources_fixture as f
import infrastructure as infra
from replay_archive import public_projection

STOCKS = ('timber', 'fuel', 'tools', 'boards', 'yard_timber')
CHAIN = ('hub-b', 'mill-b', 'joinery-b')
ENERGY_KINDS = ('wind_draw', 'works_power', 'works_power_set', 'energy_installed')
ENERGY_ARMS = tuple(a for a in f.ARMS if a != 'control')


def stocks(w):
    ws = w['market']['workshops']['b']
    return {'timber': w['seats']['b']['timber'], 'fuel': ws['fuel'], 'tools': ws['tools'],
            'boards': w['infrastructure']['b']['boards'], 'yard_timber': ws.get('yard_timber', 0)}


def change(x, k):
    """What one recorded event says about stock k of its seat (as in test_industry_cycle)."""
    if x['kind'] == 'production':
        return x['timber'] if k == 'timber' else 0
    if x['kind'] == 'goods_crafted':
        return x['outputs'].get(k, 0) - x['inputs'].get(k, 0)
    if x['kind'] == 'workshop_yard_consumed' and k == 'timber':
        return x['qty']
    if k == 'timber' and 'timber_paid' in x:
        return -x['timber_paid']
    return (x.get('deltas') or {}).get(k, 0)


def b_events(row, kind=None):
    return [x for x in row['events'] if x['seat'] == 'b' and (kind is None or x['kind'] == kind)]


def power(row, site):
    rec = [x for x in b_events(row, 'works_power') if x['site'] == site]
    return rec[0] if rec else None


def ran(r, site, source=None):
    return [t['turn'] for t in r['turns'] if (p := power(t, site)) and p['ran'] and source in (None, p['source'])]


def rounds(r, kind):
    return [t['turn'] for t in r['turns'] if b_events(t, kind)]


def legacy_view(row):
    """Events as the legacy rule records them: no energy records, no ids, no added privacy."""
    return [{k: v for k, v in x.items() if k not in ('id', 'private_to')}
            for x in row['events'] if x['kind'] not in ENERGY_KINDS]


def winter(row):
    return row['season'].startswith('Winter')


class EnergySources(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.r = {arm: f.run(arm) for arm in f.ARMS}

    def row(self, arm, n):
        return self.r[arm]['turns'][n - 1]

    # The field and its absence.

    def test_field_is_opt_in_and_validated(self):
        base = f.config('control')
        self.assertNotIn('energy_sources', base)
        for off in ({}, {'energy_sources': False}):
            c = e.prepare({**base, **off})
            self.assertNotIn('energy_sources', c)
            self.assertNotIn('install_water_wheel', c['rules']['cost_effort_timber'])
            self.assertNotIn('energy', e.start(c))
        with self.assertRaisesRegex(ValueError, 'energy_sources must be a boolean'):
            e.prepare({**base, 'energy_sources': 1})
        no_infra = {k: v for k, v in base.items() if k != 'infrastructure'}
        with self.assertRaisesRegex(ValueError, 'energy_sources requires infrastructure'):
            e.prepare({**no_infra, 'energy_sources': True})
        on = e.prepare(f.config('fuel'))
        self.assertIs(on['energy_sources'], True)
        self.assertEqual(e.scenario_state(on)['energy_sources'], True)
        self.assertEqual({k: on['rules']['cost_effort_timber'][k] for k in infra.ENERGY_COST},
                         {'install_water_wheel': [2, 3], 'install_wind_sails': [2, 3]})

    def test_absent_field_leaves_the_legacy_rule_unchanged(self):
        r = self.r['control']
        for row in r['turns']:
            self.assertFalse([x for x in row['events'] if x['kind'] in ENERGY_KINDS], row['turn'])
            self.assertNotIn('energy', row['after'])
            for s in e.SEATS:
                o = row['observations'][s]
                self.assertNotIn('energy', o['infrastructure'])
                self.assertFalse(set(infra.ENERGY_ORDERS) & set(o['targets']))
                self.assertFalse(set(infra.ENERGY_ORDERS) & set(e.allowed_orders(o)))
                self.assertNotIn(infra.ENERGY_PROMPT, e.prompt(o))
            for k in ('mill', 'joinery'):
                asset = row['after']['infrastructure']['b'][k]
                if asset:
                    self.assertFalse({'power', 'free_source', 'pond'} & set(asset))
            # Legacy privacy is untouched: only the yard-repair records carry private_to.
            for x in b_events(row):
                if x.get('module') == 'infrastructure' and 'private_to' in x:
                    self.assertTrue(x['kind'].startswith('service_yard_repair'), x['kind'])
        self.assertEqual(len(r['turns']), f.TURNS)

    def test_fuel_only_is_the_legacy_chain(self):
        """energy_sources on but no free source: every stock and legacy record equals the control."""
        P, Q = self.r['control']['turns'], self.r['fuel']['turns']
        for p, q in zip(P, Q):
            self.assertEqual(stocks(p['after']), stocks(q['after']), p['turn'])
            self.assertEqual(legacy_view(p), legacy_view(q), p['turn'])
            self.assertEqual(p['decisions'], q['decisions'], p['turn'])
        fuel = self.r['fuel']
        self.assertEqual({x['source'] for t in fuel['turns'] for x in b_events(t, 'works_power')}, {'fuel'})
        self.assertEqual(ran(fuel, 'mill-b'), rounds(self.r['control'], 'mill_produced'))
        self.assertEqual(ran(fuel, 'joinery-b'), rounds(self.r['control'], 'joinery_produced'))

    # The same chain under each source.

    def test_same_chain_under_each_source(self):
        expected = {
            'control': ([20, 21, 26, 30, 32, 33, 35, 37, 38, 39, 40, 41, 42, 43],
                        [30, 32, 33, 35, 37, 38, 39, 40, 41, 42, 43], 14),
            'river': ([20, 21, 22, 30, 33, 34, 35, 38, 41, 42, 43],
                      [30, 32, 33, 35, 37, 38, 39, 40, 41, 42, 43], 13),
            'wind': ([20, 21, 23, 30, 32, 33, 35, 37, 39, 40, 42, 43, 44],
                     [30, 32, 33, 35, 37, 38, 39, 40, 41, 42, 43, 44], 14),
            'mixed': ([20, 21, 22, 30, 33, 34, 35, 38, 41, 42, 43],
                      [30, 32, 33, 34, 35, 36, 37, 39, 42, 43, 44], 5),
            'switch': ([20, 21, 23, 30, 32, 33, 35, 37, 39, 40, 41, 42, 43, 44],
                       [30, 32, 33, 35, 37, 38, 39, 40, 41, 42, 43, 44], 14),
        }
        for arm, (mill, joinery, paid) in expected.items():
            r = self.r[arm]
            self.assertEqual(rounds(r, 'mill_produced'), mill, arm)
            self.assertEqual(rounds(r, 'joinery_produced'), joinery, arm)
            self.assertEqual(len(rounds(r, 'service_paid')), paid, arm)
        # Which source powered each run, from the per-works records.
        self.assertEqual(ran(self.r['river'], 'mill-b', 'river'), [22, 30, 33, 34, 35, 38, 41, 42, 43])
        self.assertEqual(ran(self.r['wind'], 'mill-b', 'wind'), [23, 30, 32, 33, 35, 37, 39, 40, 42, 43, 44])
        self.assertEqual(ran(self.r['mixed'], 'joinery-b', 'fuel'), [30, 32, 33])
        self.assertEqual(ran(self.r['mixed'], 'joinery-b', 'wind'), [34, 35, 36, 37, 39, 42, 43, 44])
        for arm in ENERGY_ARMS:
            r = self.r[arm]
            for row in r['turns']:
                works = [k for k in CHAIN[1:] if row['after']['infrastructure']['b'][k.split('-')[0]]]
                recs = b_events(row, 'works_power')
                # One power record per installed works per round, naming its source.
                self.assertEqual(sorted(x['site'] for x in recs), sorted(works), (arm, row['turn']))
                for x in recs:
                    asset = row['after']['infrastructure']['b'][x['site'].split('-')[0]]
                    self.assertEqual(x['source'], asset['power'], (arm, row['turn']))
                    self.assertEqual(x['deltas'], {})
                    kind = 'mill_produced' if x['site'] == 'mill-b' else 'joinery_produced'
                    self.assertEqual(x['ran'], bool(b_events(row, kind)), (arm, row['turn'], x['site']))
                # The hub burns one fuel exactly when a fuel-powered works ran.
                fueled = [x for x in recs if x['ran'] and x['source'] == 'fuel']
                self.assertEqual(len(b_events(row, 'service_paid')), 1 if fueled else 0, (arm, row['turn']))
        # Free power keeps works running through both hub shocks, where fuel stops.
        for n in (22, 34):
            self.assertFalse(b_events(self.row('fuel', n), 'mill_produced'), n)
        self.assertTrue(b_events(self.row('river', 22), 'mill_produced'))
        self.assertEqual([x['kind'] for x in b_events(self.row('mixed', 34)) if x['kind'].endswith('_produced')],
                         ['mill_produced', 'joinery_produced'])
        # Mixed: river and fuel together (rounds 30-33), then no fuel at all once both works are free.
        for n in (30, 33):
            self.assertEqual({x['site']: x['source'] for x in b_events(self.row('mixed', n), 'works_power')},
                             {'mill-b': 'river', 'joinery-b': 'fuel'})
        self.assertEqual([n for n in rounds(self.r['mixed'], 'service_paid') if n >= 34], [])
        ends = {arm: stocks(self.r[arm]['turns'][-1]['after']) for arm in f.ARMS}
        self.assertEqual(ends['mixed']['fuel'], 9)
        self.assertEqual(ends['control'], ends['fuel'])

    def test_building_costs_timber_and_effort(self):
        fits = {'river': (22, 'river'), 'wind': (22, 'wind'), 'mixed': (34, 'wind'), 'switch': (22, 'wind')}
        for arm, (n, src) in fits.items():
            row = self.row(arm, n)
            got = b_events(row, 'energy_installed')
            self.assertEqual([(x['source'], x['deltas']) for x in got], [(src, {'timber': -3})], arm)
            self.assertGreaterEqual(row['decisions']['b']['action']['effort'], 2)
        self.assertEqual([t['turn'] for arm in f.ARMS for t in self.r[arm]['turns'] if b_events(t, 'energy_installed')],
                         [22, 22, 22, 34, 22])
        self.assertEqual([x['previous'] for x in b_events(self.row('switch', 39), 'works_power_set')], ['wind'])

    # River: winter freeze and drought.

    def test_winter_freeze_and_drought_reduction(self):
        r = self.r['river']; drought = set(f.DROUGHT); last = None
        for row in r['turns'][21:]:
            n = row['turn']; p = power(row, 'mill-b'); pond = p['pond']
            self.assertEqual(p['source'], 'river', n)
            cold = winter(row)
            self.assertEqual(p['river']['frozen'], cold, n)
            self.assertEqual(p['river']['drought'], n in drought, n)
            self.assertEqual(pond['inflow'], 0 if cold else 1 if n in drought else 2, n)
            self.assertEqual(pond['iced'], pond['before'] if cold else 0, n)
            self.assertEqual(pond['after'], pond['before'] + pond['inflow'] - pond['iced'] - pond['spilled'] - pond['used'], n)
            self.assertTrue(0 <= pond['after'] <= 2 and pond['spilled'] >= 0, n)
            self.assertEqual(pond['used'], 2 if p['ran'] else 0, n)
            self.assertEqual(pond['after'], row['after']['infrastructure']['b']['mill']['pond'], n)
            if last is not None:
                self.assertEqual(pond['before'], last, n)
            last = pond['after']
            if cold:
                self.assertFalse(p['ran'], n)
                self.assertEqual(p['reason'], 'river is frozen in winter', n)
                self.assertFalse(row['after']['infrastructure']['b']['mill']['online'], n)
        frozen = [t['turn'] for t in r['turns'][21:] if winter(t)]
        self.assertEqual(frozen, [24, 28, 32, 36, 40, 44])
        # Fuel runs the same mill in winter; the river does not.
        self.assertEqual([n for n in frozen if n in ran(self.r['fuel'], 'mill-b')], [32, 40])
        self.assertEqual([n for n in frozen if n in ran(r, 'mill-b')], [])
        # Drought after the winter ice: the pond fills by one, so the wheel runs every other round.
        self.assertEqual([(n, power(self.row('river', n), 'mill-b')['ran']) for n in f.DROUGHT],
                         [(37, False), (38, True), (39, False)])
        self.assertEqual(power(self.row('river', 37), 'mill-b')['reason'], 'drought: the mill pond is still filling')
        self.assertEqual([n for n in f.DROUGHT if n in ran(self.r['fuel'], 'mill-b')], [37, 38, 39])
        # Outside winter and drought the wheel never waits for water.
        for row in r['turns'][21:]:
            p = power(row, 'mill-b')
            if not winter(row) and row['turn'] not in drought:
                self.assertNotIn('pond', p['reason'], row['turn'])

    def test_river_season_follows_the_scenario_calendar(self):
        """Frozen exactly in the engine's winter rounds, with or without a multi-round season."""
        for profile in (None, {'schema_version': 1, 'rounds_per_season': 2}):
            c = e.prepare(f.config('river', **({'calendar_profile': profile} if profile else {})))
            frozen = []
            for i in range(c['turns']):
                name, harvest = e.season(c, i); state = infra.river_now(c, i)
                self.assertEqual(state['season'], name.split(' ')[0].lower(), (profile, i))
                self.assertEqual(state['frozen'], name.startswith('Winter'), (profile, i))
                self.assertEqual(state['drought'], harvest == 1 and i + 1 in c['drought_turns'], (profile, i))
                if state['frozen']:
                    frozen.append(i + 1)
            self.assertEqual(frozen[:4], [4, 8, 12, 16] if profile is None else [7, 8, 15, 16], profile)

    # Wind: seeded, recorded, public.

    def test_wind_is_one_seeded_public_draw_per_round(self):
        seed = e.prepare(f.config('wind'))['seed']
        draws = []
        for n in range(1, f.TURNS + 1):
            d = int(hashlib.sha256(f'founding-lines:wind:v1:{seed}:{n}'.encode()).hexdigest()[:8], 16) % 100
            draws.append({'round': n, 'draw': d, 'wind': 'calm' if d < 35 else 'blowing'})
        self.assertEqual([n for n, d in enumerate(draws, 1) if d['wind'] == 'calm'],
                         [1, 2, 6, 8, 9, 10, 13, 14, 16, 20, 22, 25, 26, 38, 41])
        for arm in ENERGY_ARMS:
            for row, want in zip(self.r[arm]['turns'], draws):
                got = [x for x in row['events'] if x['kind'] == 'wind_draw']
                self.assertEqual([(x['seat'], x['round'], x['draw'], x['wind'], x['deltas']) for x in got],
                                 [(None, want['round'], want['draw'], want['wind'], {})], (arm, row['turn']))
                self.assertNotIn('private_to', got[0])
                self.assertEqual(row['after']['energy']['last_wind'], want)
                # A seat sees only the previous round's wind, never the one about to be drawn.
                for s in e.SEATS:
                    seen = row['observations'][s]['infrastructure']['energy']['last_wind']
                    self.assertEqual(seen, draws[row['turn'] - 2] if row['turn'] > 1 else None)
        r = self.r['wind']
        for row in r['turns'][21:]:
            p = power(row, 'mill-b'); calm = draws[row['turn'] - 1]['wind'] == 'calm'
            self.assertEqual(p['wind'], draws[row['turn'] - 1])
            if calm:
                self.assertEqual((p['ran'], p['reason']), (False, 'wind is calm'), row['turn'])
            elif not p['ran']:
                self.assertEqual(p['reason'], 'required input or buffer unavailable', row['turn'])

    def test_seat_switches_to_fuel_when_the_wind_fails(self):
        W, S = self.r['wind']['turns'], self.r['switch']['turns']
        self.assertEqual(W[:38], S[:38])
        self.assertEqual({s for s in e.SEATS if W[38]['decisions'][s] != S[38]['decisions'][s]}, {'b'})
        # Round 38: calm, so the wind mill stands idle in both arms.
        p = power(self.row('switch', 38), 'mill-b')
        self.assertEqual((p['source'], p['ran'], p['reason']), ('wind', False, 'wind is calm'))
        o = S[38]['observations']['b']
        self.assertEqual(o['infrastructure']['energy']['last_wind']['wind'], 'calm')
        self.assertEqual(o['targets']['set_works_power'], ['mill-b@fuel'])
        self.assertEqual((S[38]['decisions']['b']['action']['order'], S[38]['decisions']['b']['action']['target']),
                         ('set_works_power', 'mill-b@fuel'))
        switched = b_events(self.row('switch', 39), 'works_power_set')
        self.assertEqual([(x['source'], x['previous'], x['private_to'], x['deltas']) for x in switched],
                         [('fuel', 'wind', ['b'], {})])
        self.assertEqual(S[39]['observations']['b']['targets']['set_works_power'], ['mill-b@wind'])
        # Round 41 is calm again: the switched mill runs on paid fuel, the wind mill does not.
        calm = self.row('switch', 41)
        self.assertEqual((power(calm, 'mill-b')['source'], power(calm, 'mill-b')['ran']), ('fuel', True))
        self.assertEqual([x['deltas'] for x in b_events(calm, 'service_paid')], [{'fuel': -1}])
        self.assertEqual((power(self.row('wind', 41), 'mill-b')['ran'], power(self.row('wind', 41), 'mill-b')['reason']),
                         (False, 'wind is calm'))
        self.assertEqual(ran(self.r['switch'], 'mill-b', 'fuel'), [20, 21, 39, 40, 41, 42, 43, 44])

    # Ledger and limits.

    def test_stocks_never_go_negative_and_the_ledger_closes_every_round(self):
        for arm in f.ARMS:
            for row in self.r[arm]['turns']:
                after = stocks(row['after'])
                self.assertTrue(all(v >= 0 for v in after.values()), (arm, row['turn'], after))
                self.assertLessEqual(after['boards'], infra.RULES['board_capacity'])
                if row['turn'] < 20:
                    continue  # earlier land claims charge timber without recording it (known finding)
                before = stocks(row['before'])
                for k in STOCKS:
                    self.assertEqual(after[k] - before[k], sum(change(x, k) for x in b_events(row)),
                                     (arm, row['turn'], k))
                for x in row['events']:
                    if x.get('module') == 'infrastructure':
                        self.assertIn('deltas', x, (arm, row['turn'], x['kind']))

    def test_module_audit_reconciles_energy_records(self):
        """infrastructure.audit_transition closes the module's own step, energy records included."""
        seen = {}
        for arm, n in (('river', 22), ('mixed', 34), ('switch', 39), ('river', 40)):
            row = self.row(arm, n); c = e.prepare(f.config(arm)); w = row['before']
            obs = {s: e.observe(c, w, s, n - 1) for s in e.SEATS}
            act = {'b': row['decisions']['b']['action']}
            out = json.loads(json.dumps(w)); out['turn'] = n; boundary = json.loads(json.dumps(out))
            events = []
            infra.advance(c, w, out, act, obs, n - 1, lambda kind, seat, text, **kw: events.append(
                dict(kind=kind, seat=seat, text=text, **kw)))
            self.assertTrue(infra.audit_transition(boundary, out, events), (arm, n))
            kinds = seen[arm, n] = [x['kind'] for x in events]
            self.assertEqual(kinds.count('wind_draw'), 1)
            for bad in ({'kind': 'wind_draw', 'deltas': {'fuel': 1}},
                        {'kind': 'energy_installed', 'deltas': {'timber': -2}, 'order': 'install_wind_sails'}):
                forged = events + [dict(seat=None if bad['kind'] == 'wind_draw' else 'b', module='infrastructure', **bad)]
                with self.assertRaises(ValueError, msg=(arm, n, bad['kind'])):
                    infra.audit_transition(boundary, out, forged)
        self.assertIn('energy_installed', seen['river', 22])
        self.assertIn('energy_installed', seen['mixed', 34])
        self.assertIn('works_power_set', seen['switch', 39])
        self.assertIn('works_power', seen['river', 40])

    # Legal sites only.

    def test_free_sources_are_offered_only_where_legal(self):
        c = e.prepare(f.config('wind'))
        self.assertEqual(infra.legal_sources(c, 't-14-03'), ['river', 'wind'])   # plains beside the stream
        self.assertEqual(infra.legal_sources(c, 't-13-03'), ['wind'])            # only configured sea beside
        self.assertEqual(infra.legal_sources(c, 't-13-05'), ['river'])           # forest beside the main river
        self.assertEqual(infra.legal_sources(c, 't-15-03'), [])                  # forest, no river
        self.assertEqual(infra.legal_sources(c, 't-02-00'), ['wind'])            # ridge
        terrain = dict(f.config('wind')['terrain_overrides'])
        dry = {k: v for k, v in terrain.items() if k != f.STREAM}
        variants = {'stream': terrain, 'dry': dry, 'forest': {**dry, 't-14-03': 'forest'}}
        row = self.row('wind', 22)  # mill installed, no free source yet
        offered = {}
        for name, overrides in variants.items():
            cv = e.prepare(f.config('wind', terrain_overrides=overrides))
            o = e.observe(cv, row['before'], 'b', 21)
            offered[name] = (o['targets']['install_water_wheel'], o['targets']['install_wind_sails'])
        self.assertEqual(offered, {'stream': (['mill-b'], ['mill-b']), 'dry': ([], ['mill-b']), 'forest': ([], [])})
        # One free source per works: once sails are fitted the mill is offered nothing more.
        after = self.row('wind', 23)['observations']['b']['targets']
        self.assertEqual((after['install_water_wheel'], after['install_wind_sails']), ([], []))
        # An unlisted wheel is refused, privately, and costs nothing.
        cv = e.prepare(f.config('wind', terrain_overrides=dry))
        o = e.observe(cv, row['before'], 'b', 21)
        acts = {s: dict(row['decisions'][s]['action']) for s in e.SEATS}
        acts['b'].update(order='install_water_wheel', target='mill-b')
        out, events = e.resolve(cv, row['before'], acts, 21)
        refused = [x for x in events if x['seat'] == 'b' and x['kind'] == 'infrastructure_deferred']
        self.assertEqual([(x['order'], x['reason'], x['private_to']) for x in refused],
                         [('install_water_wheel', 'target is not available in the recorded observation', ['b'])])
        self.assertFalse([x for x in events if x['kind'] == 'energy_installed'])
        self.assertIsNone(out['infrastructure']['b']['mill']['free_source'])
        self.assertEqual(o['targets']['install_water_wheel'], [])
        # Short of effort: listed, but refused without charge.
        c = e.prepare(f.config('wind'))
        acts['b'].update(order='install_wind_sails', target='mill-b', effort=1, wood=acts['b']['wood'] + 1)
        out, events = e.resolve(c, row['before'], acts, 21)
        refused = [x for x in events if x['seat'] == 'b' and x['kind'] == 'infrastructure_deferred']
        self.assertEqual([x['reason'] for x in refused], ['requires more allotted work or private timber'])
        self.assertEqual(sum(change(x, 'timber') for x in events if x['seat'] == 'b'),
                         out['seats']['b']['timber'] - row['before']['seats']['b']['timber'])

    # Privacy.

    def test_works_and_records_are_private_to_their_seat(self):
        for arm in ENERGY_ARMS:
            r = self.r[arm]
            for row in r['turns']:
                for s in ('a', 'c', 'd'):
                    seen = json.dumps(row['observations'][s])
                    self.assertFalse([k for k in CHAIN if k in seen], (arm, row['turn'], s))
                    self.assertEqual(row['observations'][s]['infrastructure']['energy']['legal_free_sources'], {})
                for x in row['events']:
                    if x.get('module') == 'infrastructure' and x['seat'] is not None:
                        self.assertEqual(x.get('private_to'), [x['seat']], (arm, row['turn'], x['kind']))
            # Researchers see everything in the replay; the public spectator export drops b's records.
            self.assertTrue(any(b_events(t, 'works_power') for t in r['turns']))
            _, turns = public_projection(r)
            kinds = {x['kind'] for t in turns for x in t['events']}
            self.assertFalse(kinds & {'works_power', 'works_power_set', 'energy_installed', 'mill_produced',
                                      'joinery_produced', 'service_paid'}, arm)

    # Restart.

    def test_exact_restart_around_a_freeze(self):
        for arm, cuts in (('river', (23, 24, 32, 36, 39, 40)), ('mixed', (36,))):
            r = self.r[arm]
            cfg = e.prepare(r['scenario']); rows = r['turns']
            for cut in cuts:
                w = e.resume(cfg, json.loads(json.dumps(rows[:cut])))
                self.assertEqual(w, rows[cut]['before'], (arm, cut))
                for row in rows[cut:cut + 2]:
                    out = e.record(cfg, w, row['decisions'], row['turn'] - 1)
                    self.assertEqual(out, row, (arm, cut, row['turn']))
                    w = out['after']
        # The pond carried across the cut is the recorded one: emptied by ice, refilled at the thaw.
        river = self.r['river']['turns']
        self.assertEqual([river[n - 1]['after']['infrastructure']['b']['mill']['pond'] for n in range(35, 39)],
                         [0, 0, 1, 0])


if __name__ == '__main__':
    unittest.main()
