"""A01: season and mode consequences decided when a freight or port order is placed."""
import copy
import unittest

import engine
import geography as geo
import transport
from orders import interpret, OrderTargetError
from test_workshop_freight import by_kind
from workshop_freight_fixture import AUTUMN_OFFER, SHIPMENT, WINTER_OFFER, config, run


def at(r, n):
    return r['turns'][n - 1]


def in_season(obs, name):
    o = copy.deepcopy(obs)
    for s in o:
        o[s]['season'] = name + o[s]['season'][o[s]['season'].index(' '):]
    return o


def rule_turns(step, season, index):
    """The duration geography.py assigns to one quoted leg in one season."""
    mode = step['mode']
    if mode == 'transfer':
        return geo.TRANSFER
    if mode == 'sea':
        return 2 + geo.SEA_SURCHARGE[season]
    if mode == 'river':
        return (1 if step['direction'] == 'downstream' else 2) + geo.RIVER_SURCHARGE[season]
    a, b = step['from'], step['to']
    return max(geo.ROAD_BASE[index[a]['terrain']], geo.ROAD_BASE[index[b]['terrain']]) + geo.ROAD_SURCHARGE[season]


class SeasonAndMode(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.clear, cls.season = run('clear'), run('season')

    def test_winter_closes_the_only_route_when_the_offer_is_answered(self):
        r = self.season; row = at(r, 16)
        self.assertTrue(row['observations']['a']['season'].startswith('Winter'))
        for s in 'ab':   # both partners currently see the road, so the season is the only change
            self.assertIn('t-10-03@t-10-04', row['observations'][s]['civic']['roads'])
        (n, refused), = [(n, e) for n, e in by_kind(r, 'transport_deferred') if e['seat'] == 'b']
        self.assertEqual((n, refused['reason_code']), (16, 'no_shared_route'))
        self.assertEqual([n for n, e in by_kind(r, 'freight_offer_expired') if e['freight'] == WINTER_OFFER], [16])
        self.assertNotIn(WINTER_OFFER, row['after']['transport']['freight'])
        self.assertEqual(row['after']['market']['workshops'], row['before']['market']['workshops'])
        c = config('season'); offer = row['before']['transport']['offers'][WINTER_OFFER]
        self.assertIsNone(transport._shared_route(c, row['before'], row['observations'], offer))
        summer = transport._shared_route(c, row['before'], in_season(row['observations'], 'Summer'), offer)
        self.assertEqual(summer['duration_turns'], 9)
        self.assertIn('river', [x['mode'] for x in summer['steps']])

    def test_booked_route_uses_the_booking_season_leg_by_leg_and_arrives_on_time(self):
        expected = {'clear': ('summer', 14, 23), 'season': ('autumn', 19, 28)}
        legs = {}
        for name, r, fid in (('clear', self.clear, SHIPMENT), ('season', self.season, AUTUMN_OFFER)):
            with self.subTest(arm=name):
                season, booked, due = expected[name]
                index = engine.byid(config(name))
                f = r['turns'][-1]['after']['transport']['freight'][fid]
                self.assertEqual((f['route']['season'], f['accepted_turn'], f['eta_turn'], f['delivered_turn']),
                                 (season, booked, due, due))
                self.assertEqual({x['mode'] for x in f['route']['steps']}, {'transfer', 'river', 'road', 'sea'})
                for step in f['route']['steps']:
                    self.assertEqual(step['turns'], rule_turns(step, season, index), step['id'])
                self.assertEqual(sum(x['turns'] for x in f['route']['steps']), f['route']['duration_turns'])
                self.assertEqual(booked + f['route']['duration_turns'], due)
                self.assertEqual([n for n, e in by_kind(r, 'freight_delivered') if e['freight'] == fid], [due])
                legs[name] = {x['mode']: x['turns'] for x in f['route']['steps'] if x['mode'] in ('river', 'sea')}
        self.assertEqual(legs, {'clear': {'river': 2, 'sea': 2}, 'season': {'river': 1, 'sea': 3}})

    def test_port_order_onto_the_wrong_kind_of_tile_is_refused_when_placed(self):
        c = config('clear'); row = at(self.clear, 3)
        o = row['observations']['a']; base = row['decisions']['a']
        self.assertEqual((base['action']['order'], o['targets']['build_port']), ('build_port', ['t-10-05@t-11-05']))
        idle = copy.deepcopy(row['decisions']); idle['a']['action'].update(order='none', target='')
        control = engine.record(c, row['before'], idle, 2)['after']
        for forged in ('t-10-05@t-10-06', 't-11-05@t-10-05', 't-10-05@t-12-03'):
            with self.subTest(target=forged):
                with self.assertRaises(OrderTargetError):
                    interpret({**base['action'], 'target': forged}, o)
                ds = copy.deepcopy(row['decisions']); ds['a']['action']['target'] = forged
                out = engine.record(c, row['before'], ds, 2)
                (e,) = [x for x in out['events'] if x['seat'] == 'a' and x['kind'] == 'transport_deferred']
                self.assertEqual((e['order'], e['reason_code']), ('build_port', 'target_unavailable'))
                self.assertFalse([x for x in out['events'] if x['kind'] == 'port_queued' and x['seat'] == 'a'])
                self.assertEqual(out['after']['seats']['a'], control['seats']['a'])
                self.assertEqual(out['after']['transport'], control['transport'])


if __name__ == '__main__':
    unittest.main()
