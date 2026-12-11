"""Opt-in season food facts: one arithmetic line at the top of the model prompt.

The 2026-12-10 Studio smoke (Dot receipt) ran out of food by turn 5: the 3B seats put
one or two of twelve workers on farm. These tests replay that receipted order table.
"""
import copy
import json
import unittest
from pathlib import Path

import engine
from orders import choices, interpret

ROOT = Path(__file__).resolve().parents[1]
# seat: [(order, target, farm, wood, effort)] per turn, from the Studio receipt.
ORDERS = {
    'a': [('plant', 't-06-03', 1, 9, 2), ('plant', 't-06-05', 1, 9, 2), ('plant', 't-05-04', 1, 9, 2), ('plant', 't-07-04', 1, 10, 2),
          ('none', '', 0, 0, 11), ('none', '', 0, 0, 11), ('none', '', 0, 0, 9), ('none', '', 3, 3, 3)],
    'b': [('expand', 't-17-03', 2, 8, 2), ('expand', 't-16-03', 0, 10, 2), ('expand', 't-15-03', 2, 8, 2), ('expand', 't-16-02', 0, 11, 2),
          ('expand', 't-15-02', 0, 9, 2), ('expand', 't-17-02', 0, 9, 2), ('expand', 't-17-01', 0, 7, 2), ('expand', 't-15-01', 0, 7, 2)],
    'c': [('expand', 't-05-11', 2, 8, 2), ('expand', 't-05-10', 2, 8, 2), ('expand', 't-04-10', 1, 9, 2), ('expand', 't-03-10', 0, 11, 2),
          ('expand', 't-03-11', 0, 10, 2), ('expand', 't-02-10', 0, 9, 2), ('expand', 't-02-09', 0, 8, 2), ('expand', 't-01-09', 0, 7, 2)],
    'd': [('plant', 't-17-12', 1, 9, 2), ('plant', 't-17-10', 1, 9, 2), ('plant', 't-16-11', 1, 9, 2), ('plant', 't-18-11', 1, 10, 2),
          ('none', '', 0, 0, 11), ('expand', 't-16-11', 1, 8, 2), ('granary', None, 1, 5, 3), ('expand', 't-15-11', 5, 2, 2)],
}


def config(on):
    data = json.loads((ROOT / 'scenario-full-smoke.json').read_text())
    if on:
        data['season_food_facts'] = True
    return engine.prepare(data)


def run(on):
    c = config(on)
    w = engine.start(c)
    records = []
    for i in range(c['turns']):
        decisions = {}
        for s in engine.SEATS:
            o = engine.observe(c, w, s, i)
            order, target, farm, wood, effort = ORDERS[s][i]
            if target is None:
                target = choices(order, o)[0]
            raw = {'farm': farm, 'wood': wood, 'effort': effort, 'order': order, 'target': target,
                   'priority': 'p', 'statement': 's'}
            decisions[s] = {'source': 'model', 'action': interpret(raw, o) if o.get('order_targets_version') else raw}
        rec = engine.record(c, w, decisions, i)
        records.append(rec)
        w = rec['after']
    return c, records


class SeasonFoodFacts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.off = run(False)[1]
        cls.c_on, cls.on = run(True)

    def test_off_by_default_and_only_adds_the_line_when_on(self):
        o_off = self.off[0]['observations']['a']
        self.assertNotIn('season_food_facts', o_off)
        self.assertFalse(engine.prompt(o_off).startswith('Season food facts'))
        for rec in self.on:
            for s in engine.SEATS:
                o = rec['observations'][s]
                stripped = {k: v for k, v in o.items() if k != 'season_food_facts'}
                self.assertEqual(engine.prompt(o), engine.food_facts_text(o['season_food_facts']) + engine.prompt(stripped))
                self.assertEqual(engine.prompt(o).count('\n'), engine.prompt(stripped).count('\n') + 1)

    def test_facts_never_change_the_game(self):
        self.assertEqual(len(self.off), len(self.on))
        for a, b in zip(self.off, self.on):
            self.assertEqual(a['after'], b['after'])
            self.assertEqual(a['events'], b['events'])
            self.assertEqual(a['checkpoint_sha256'], b['checkpoint_sha256'])
        kinds = {s: [e['kind'] for r in self.on for e in r['events'] if e.get('seat') == s] for s in engine.SEATS}
        self.assertEqual((kinds['a'].count('field_planted'), kinds['a'].count('resident_departed')), (4, 4))
        self.assertEqual((kinds['b'].count('expanded'), kinds['b'].count('resident_departed')), (8, 4))
        self.assertEqual((kinds['c'].count('expanded'), kinds['c'].count('resident_departed')), (8, 3))
        self.assertEqual((kinds['d'].count('field_planted'), kinds['d'].count('expanded'),
                          kinds['d'].count('project_completed'), kinds['d'].count('resident_departed')), (4, 2, 1, 3))

    def test_turn_one_numbers(self):
        f = self.on[0]['observations']['a']['season_food_facts']
        self.assertEqual(f, {'version': 1, 'food': 26, 'capacity': 42, 'household_meals': 14, 'group_upkeep': 0,
                             'food_per_farm_worker': 3, 'outpost_food': 0, 'farm_workers_to_cover': 5, 'workers': 12})
        line = engine.prompt(self.on[0]['observations']['a']).split('\n')[0]
        for text in ('you hold 26 food', '14 meals', 'makes 3 food', 'covers that with 5 of your 12 workers', 'not a recommendation'):
            self.assertIn(text, line)

    def test_facts_match_what_the_engine_then_does(self):
        land_seen = 0
        for rec in self.on:
            for s in engine.SEATS:
                f = rec['observations'][s]['season_food_facts']
                act = rec['decisions'][s]['action']
                prod = [e for e in rec['events'] if e.get('seat') == s and e['kind'] == 'production']
                meals = [e for e in rec['events'] if e.get('seat') == s and e['kind'] == 'meals']
                self.assertEqual(len(prod), 1)
                self.assertEqual(len(meals), 1)
                self.assertEqual(prod[0]['food_from_land'], f['outpost_food'])
                self.assertGreaterEqual(prod[0]['food'], act['farm'] * f['food_per_farm_worker'] + f['outpost_food'])
                m = meals[0]
                self.assertEqual(m['food'] + m['public_food'] + m['unfed'] + m.get('town_care_food', 0), f['household_meals'])
                land_seen += f['outpost_food']
                need = f['household_meals'] + f['group_upkeep'] - f['outpost_food']
                k = f['farm_workers_to_cover']
                if need > 0:
                    self.assertGreaterEqual(k * f['food_per_farm_worker'], need)
                    self.assertLess((k - 1) * f['food_per_farm_worker'], need)
                else:
                    self.assertEqual(k, 0)
        self.assertGreater(land_seen, 0)

    def test_facts_match_scenarios_without_households(self):
        for name in ('scenario.json', 'scenario-completion-smoke.json'):
            data = json.loads((ROOT / name).read_text())
            self.assertFalse(data.get('society'))
            data['season_food_facts'] = True
            c = engine.prepare(data)
            w = engine.start(c)
            for i in range(4):
                obs = {s: engine.observe(c, w, s, i) for s in engine.SEATS}
                rec = engine.record(c, w, {s: {'source': 'scripted', 'action': engine.fallback(obs[s])} for s in engine.SEATS}, i)
                for s in engine.SEATS:
                    f = obs[s]['season_food_facts']
                    m = [e for e in rec['events'] if e.get('seat') == s and e['kind'] == 'meals']
                    p = [e for e in rec['events'] if e.get('seat') == s and e['kind'] == 'production']
                    self.assertEqual(len(m), 1, name)
                    self.assertEqual(m[0]['food'] + m[0].get('public_food', 0) + m[0]['unfed'], f['household_meals'], name)
                    self.assertEqual(p[0]['food_from_land'], f['outpost_food'], name)
                    self.assertTrue(engine.prompt(obs[s]).startswith('Season food facts'), name)
                w = rec['after']

    def test_facts_follow_drought_and_irrigation(self):
        c = copy.deepcopy(self.c_on)
        w = engine.start(c)
        w['seats']['a']['projects'].append('irrigation')
        c['drought_turns'] = [1]
        f = engine.observe(c, w, 'a', 0)['season_food_facts']
        self.assertEqual(f['food_per_farm_worker'], 2)
        self.assertEqual(f['farm_workers_to_cover'], 7)

    def test_switch_must_be_boolean(self):
        data = json.loads((ROOT / 'scenario-full-smoke.json').read_text())
        data['season_food_facts'] = 'yes'
        with self.assertRaisesRegex(ValueError, 'season_food_facts must be a boolean'):
            engine.prepare(data)

    def test_ready_to_run_scenario_is_the_smoke_plus_the_switch(self):
        base = json.loads((ROOT / 'scenario-full-smoke.json').read_text())
        variant = json.loads((ROOT / 'scenario-full-smoke-food-facts.json').read_text())
        self.assertIs(variant.pop('season_food_facts'), True)
        self.assertEqual(variant.pop('title'), base.pop('title') + ' (season food facts)')
        self.assertEqual(variant, base)


if __name__ == '__main__':
    unittest.main()
