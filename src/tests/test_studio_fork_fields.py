"""A fork's future schedules have fields in the editor. The fields only write the JSON box, so the server
checks are the ones already in place; these tests pin the shapes the fields produce."""
import json
from pathlib import Path
import re
import unittest

import branching
import engine
import studio_scenario

ROOT = Path(engine.ROOT)
PAGE = (ROOT / 'scenario-studio.html').read_text()


def replay(name):
    return json.loads((ROOT / 'replays' / name).read_text())


class EditorForkFields(unittest.TestCase):
    def test_the_page_has_a_tick_and_a_field_for_each_schedule(self):
        for name in ('droughts', 'freezes', 'floors', 'closures'):
            with self.subTest(name):
                self.assertEqual(PAGE.count(f'id="future-{name}-on"'), 1)
                self.assertEqual(PAGE.count(f'id="future-{name}"'), 1)
        fields = "const FUTURE_FIELDS={drought_turns:'droughts',credit_freeze_turns:'freezes',price_shocks:'floors',route_disruptions:'closures'}"
        # The page offers a field for exactly the schedules a fork may change.
        self.assertEqual(set(re.findall(r'(\w+):\'', fields)), branching.FUTURE_KEYS)
        for needle in (fields,
                       "$('future').addEventListener('input',()=>{if(!futureSync)futureToFields();saveForkInputs();});",
                       "futureToFields();saveForkInputs();nativeUnselect();",
                       "if(!$('future-'+id+'-on').checked)continue;"):
            self.assertEqual(PAGE.count(needle), 1, needle)

    def test_field_shaped_edits_fork_an_authored_replay(self):
        parent = replay('scripted-culture-finance.json')
        self.assertEqual(parent['scenario']['credit_freeze_turns'], [3])
        self.assertEqual(parent['scenario']['drought_turns'], [6])
        future = {'drought_turns': [8, 9], 'credit_freeze_turns': [7]}
        out = studio_scenario.fork({'parent': parent, 'turn': 5, 'future': future})
        self.assertEqual(out['inherited_rounds'], 5)
        self.assertEqual(out['scenario']['drought_turns'], [8, 9])          # the parent's round-6 drought is replaced
        self.assertEqual(out['scenario']['credit_freeze_turns'], [3, 7])    # round 3 is history and stays
        self.assertEqual(out['fork_plan']['future'], future)

    def test_price_floors_fork_only_from_a_parent_that_already_has_the_schedule(self):
        priced = replay('scripted-prices-shock.json')
        self.assertEqual(priced['scenario']['price_shocks'], [{'turn': 2, 'min_price': 5}])
        out = studio_scenario.fork({'parent': priced, 'turn': 4, 'future': {'price_shocks': [{'turn': 6, 'min_price': 7}]}})
        self.assertEqual(out['scenario']['price_shocks'], [{'turn': 2, 'min_price': 5}, {'turn': 6, 'min_price': 7}])
        # The schedule's presence changes what the exchange shows from round 1, so a parent without it cannot gain it.
        plain = replay('scripted-culture-finance.json')
        self.assertNotIn('price_shocks', plain['scenario'])
        for floors in ([{'turn': 8, 'min_price': 6}], []):
            with self.assertRaisesRegex(ValueError, 'Checkpoint differs from deterministic resolution at turn 1'):
                studio_scenario.fork({'parent': plain, 'turn': 5, 'future': {'price_shocks': floors}})

    def test_a_ticked_empty_field_removes_the_future_dates_and_an_unticked_one_keeps_them(self):
        parent = replay('scripted-culture-finance.json')
        removed = studio_scenario.fork({'parent': parent, 'turn': 5, 'future': {'drought_turns': []}})['scenario']
        self.assertEqual(removed['drought_turns'], [])
        self.assertEqual(removed['credit_freeze_turns'], [3])
        kept = studio_scenario.fork({'parent': parent, 'turn': 5, 'future': {'credit_freeze_turns': [9]}})['scenario']
        self.assertEqual(kept['drought_turns'], [6])
        self.assertEqual(kept['credit_freeze_turns'], [3, 9])

    def test_what_a_mistyped_field_sends_is_refused(self):
        parent = replay('scripted-culture-finance.json')
        cases = (({'drought_turns': [None]}, 'Only drought_turns strictly after the branch turn'),      # letters become null
                 ({'drought_turns': [5]}, 'Only drought_turns strictly after the branch turn'),         # not after the turn
                 ({'price_shocks': [{'turn': None, 'min_price': 6}]}, 'Only price_shocks strictly after the branch turn'),
                 ({}, 'Specify at least one future schedule to edit'))                                  # nothing ticked
        for future, message in cases:
            with self.subTest(future=future):
                with self.assertRaisesRegex(ValueError, message):
                    studio_scenario.fork({'parent': parent, 'turn': 5, 'future': future})
        priced = replay('scripted-prices-shock.json')
        with self.assertRaisesRegex(ValueError, 'minimum nominal price'):                             # "6" without a price
            studio_scenario.fork({'parent': priced, 'turn': 4, 'future': {'price_shocks': [{'turn': 6, 'min_price': None}]}})

    def test_a_future_route_closure_forks_a_parent_with_roads_and_is_refused_otherwise(self):
        edge = 't-06-04@t-06-05'
        parent = replay('scripted-civic.json')
        self.assertEqual(parent['scenario']['route_disruptions'], [{'turn': 9, 'edge': edge}])
        out = studio_scenario.fork({'parent': parent, 'turn': 12, 'future': {'route_disruptions': [{'turn': 19, 'edge': edge}]}})
        self.assertEqual(out['inherited_rounds'], 12)
        self.assertEqual(out['scenario']['route_disruptions'], [{'turn': 9, 'edge': edge}, {'turn': 19, 'edge': edge}])
        self.assertEqual(out['scenario']['drought_turns'], parent['scenario']['drought_turns'])
        # Before the parent's own closure, a ticked empty field removes it and a new list replaces it.
        self.assertEqual(studio_scenario.fork({'parent': parent, 'turn': 5, 'future': {'route_disruptions': []}})['scenario']['route_disruptions'], [])
        moved = [{'turn': 11, 'edge': edge}, {'turn': 8, 'edge': 't-06-05@t-06-06'}]
        self.assertEqual(studio_scenario.fork({'parent': parent, 'turn': 5, 'future': {'route_disruptions': moved}})['scenario']['route_disruptions'],
                         [{'turn': 8, 'edge': 't-06-05@t-06-06'}, {'turn': 11, 'edge': edge}])
        cases = (([{'turn': 19, 'edge': 't-06-05@t-06-04'}], 'Route disruption must affect a canonical adjacent land edge'),   # the page sorts the ends
                 ([{'turn': 19, 'edge': 't-06-04@t-08-05'}], 'Route disruption must affect a canonical adjacent land edge'),   # not neighbours
                 ([{'turn': 19, 'edge': ''}], 'Route disruption must affect a canonical adjacent land edge'),                 # no edge typed
                 ([{'turn': 12, 'edge': edge}], 'Only route_disruptions strictly after the branch turn'),
                 ([{'turn': None, 'edge': edge}], 'Only route_disruptions strictly after the branch turn'),                    # letters become null
                 ([{'turn': 35, 'edge': edge}], 'Use each route disruption as'),                                               # past the last round
                 ([{'turn': 19, 'edge': edge}, {'turn': 19, 'edge': edge}], 'Duplicate route disruption'))
        for closures, message in cases:
            with self.subTest(closures=closures):
                with self.assertRaisesRegex(ValueError, message):
                    studio_scenario.fork({'parent': parent, 'turn': 12, 'future': {'route_disruptions': closures}})
        without_roads = replay('scripted-prices-shock.json')
        with self.assertRaisesRegex(ValueError, 'route_disruptions require civic rules'):
            studio_scenario.fork({'parent': without_roads, 'turn': 4, 'future': {'route_disruptions': [{'turn': 6, 'edge': edge}]}})

    def test_the_page_shows_a_lineage_table_built_from_text_only(self):
        self.assertEqual(PAGE.count('<table id="lineage-view" hidden><caption>Lineage of the verified fork</caption><tbody></tbody></table>'), 1)
        for needle in ("showLineage(parent,p);",
                       "$('lineage-view').hidden=true;$('lineage-view').tBodies[0].replaceChildren();",
                       "th.scope='row';th.textContent=name;td.textContent=value;",
                       "return {turn:Number(at<0?x:x.slice(0,at)),edge:ends.length===2?ends.sort().join('@'):ends.join('@')};",
                       "b.title=tile.id+' '+tile.terrain;"):
            self.assertEqual(PAGE.count(needle), 1, needle)
        self.assertNotIn('innerHTML', PAGE.split('function showLineage')[1].split('\n}')[0])
        # The fork answer carries everything the table reads.
        out = studio_scenario.fork({'parent': replay('scripted-civic.json'), 'turn': 12, 'future': {'drought_turns': [20]}})
        self.assertEqual(set(out['lineage']), {'parent_replay', 'parent_scenario', 'committed_turn', 'parent_checkpoint'})
        self.assertEqual(out['lineage']['committed_turn'], 12)
        self.assertRegex(out['fork_plan']['scenario_sha256'], '^[0-9a-f]{64}$')


if __name__ == '__main__':
    unittest.main()
