"""Says-versus-does report: hand-built replays, an engine replay, and scripted fixtures.

Seats labelled 'model' here are authored stand-ins that exercise the accounting.
They are not model output and nothing in this file contacts a model.
"""
from contextlib import redirect_stdout
from copy import deepcopy
import csv
import io
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
import unittest

import engine
import mind_report as mr
from release_acceptance_study import analyze, immutable_hash

ROOT = Path(__file__).resolve().parents[1]


def act(order='none', target='', priority='', statement='', farm=4, wood=2, effort=2):
    return {'farm': farm, 'wood': wood, 'effort': effort, 'order': order, 'target': target,
            'priority': priority, 'statement': statement}


def seal(r):
    r['replay_sha256'] = immutable_hash({k: v for k, v in r.items() if k != 'replay_sha256'})
    return r


def hand_replay():
    """Six rounds. a and b are model-labelled, c scripted, d engine fallback."""
    seats = {s: {'name': s.upper(), 'policy': f'label-{s}'} for s in 'abcd'}
    obs = lambda **kw: {s: {'seat': s, 'targets': {'expand': ['t-1']}, 'offers': [], **kw} for s in 'abcd'}
    turns = []

    def turn(n, decisions, events, observations=None, before=None):
        turns.append({'turn': n, 'observations': observations or obs(),
                      'decisions': decisions, 'events': events, 'before': before or {}, 'after': {}})

    def dec(source, action):
        return {'source': source, 'attempts': [{}] if source == 'model' else [], 'action': action}

    filler = {'c': dec('scripted', act('contest', 't-9', 'Authored', 'Authored contest')),
              'd': dec('fallback', act(priority='Engine fallback',
                                       statement='No valid policy order; protect meals and gather timber.'))}
    turn(1, {'a': dec('model', act('expand', 't-1', 'Expand our outposts', 'More land for food.')),
             'b': dec('model', act('offer_food', 'a', 'Trade with neighbours', '')), **filler},
         [{'id': 'e1', 'kind': 'expanded', 'seat': 'a'}])
    o2 = obs()
    o2['b']['offers'] = [{'id': 'offer-T', 'kind': 'offer_treaty', 'from': 'a', 'to': 'b'}]
    turn(2, {'a': dec('model', act('plant', 't-2', 'Build trust', 'Peace first.')),
             'b': dec('model', act('accept', 'offer-T', 'Peace with A', '')), **filler},
         [{'id': 'e2', 'kind': 'field_deferred', 'seat': 'a', 'order': 'plant',
           'reason': 'requires 2 work effort and 1 timber'},
          {'id': 'e3', 'kind': 'contested', 'seat': 'c', 'owner_before': 'a', 'owner_after': 'c'}],
         observations=o2)
    turn(3, {'a': dec('model', act('none', '', 'Hold', 'Wait and see.')),
             'b': dec('model', act('petition_federation', 'fed-1', 'Relief for the hungry', '')), **filler},
         [{'id': 'e4', 'kind': 'federation_deferred', 'seat': 'b', 'reason': 'No open federation',
           'private_to': ['b']},
          {'id': 'e5', 'kind': 'ceremonial_gathering_deferred', 'seat': 'b'},
          {'id': 'e6', 'kind': 'cargo_failed', 'seat': 'a', 'target_seat': 'b', 'private_to': ['a', 'b']},
          {'id': 'e7', 'kind': 'offer_expired', 'seat': 'b', 'offer': 'offer-9'},
          {'id': 'e8', 'kind': 'offer_expired', 'seat': 'a', 'offer': 'offer-8'},
          {'id': 'e9', 'kind': 'barter_declined', 'seat': 'c', 'target_seat': 'd', 'private_to': ['c', 'd']},
          {'id': 'e10', 'kind': 'contested', 'seat': 'd', 'owner_before': 'b', 'owner_after': 'd',
           'private_to': ['c', 'd']}],
         before={'offers': [{'id': 'offer-9', 'kind': 'offer_treaty'}, {'id': 'offer-8', 'kind': 'offer_food'}]})
    for n in (4, 5, 6):
        turn(n, {'a': dec('model', act('harvest', 'f-1', 'Harvest before the drought bites', '')),
                 'b': dec('model', act('expand', 't-1', '', '')), **filler}, [])
    return seal({'mode': 'scripted', 'title': 'hand', 'seats': seats,
                 'scenario': {'drought_turns': [4, 5]}, 'initial': {}, 'turns': turns})


def row(report, n, seat):
    return next(r for r in report['rows'] if r['round'] == n and r['seat'] == seat)


class ThemeTables(unittest.TestCase):
    def test_every_game_order_has_one_theme(self):
        game = mr.all_game_orders()
        self.assertEqual(game - set(mr.ORDER_THEMES), set())
        self.assertEqual(set(mr.ORDER_THEMES) - game, set())
        listed = [o for orders in mr._ORDER_GROUPS.values() for o in orders]
        self.assertEqual(len(listed), len(set(listed)))
        self.assertEqual(set(mr._ORDER_GROUPS) - {'other'}, set(mr.THEMES))
        self.assertEqual(mr.order_theme('dance'), 'unmapped')

    def test_keyword_matching_is_documented_and_deterministic(self):
        self.assertEqual(mr.tag_text('FOODS and Harvesting'), {'food': ['food*', 'harvest*']})
        self.assertEqual(mr.tag_text('According to plan'), {})          # 'accord' is a whole word
        self.assertEqual(mr.tag_text('an accord'), {'diplomacy': ['accord']})
        self.assertEqual(mr.tag_text('Avoid war'), {'defence_conflict': ['war']})  # mention, not stance
        self.assertEqual(mr.tag_text('found a new settlement'), {'expansion': ['new settlement']})
        self.assertEqual(mr.tag_text('ｆｏｏｄ'), {'food': ['food*']})       # NFKC full-width
        self.assertEqual(mr.tag_text('build, protect, secure'), {})
        self.assertEqual(mr.tag_text(None), {})
        for theme, words in mr.KEYWORDS.items():
            self.assertIn(theme, mr.THEMES)
            for k in words:
                self.assertRegex(k, r'^[a-z]+( [a-z]+)*\*?$')
                self.assertIn(theme, mr.tag_text(k.rstrip('*')), k)
        self.assertEqual(mr.tag_text('Feed the households'), mr.tag_text('Feed the households'))
        # Revised once after the first pilot read; the revision is recorded in the output.
        self.assertEqual(mr.tag_text('Allocate workers to maintain current production'), {})
        self.assertIn('maintain* and worker*', mr.KEYWORD_REVISIONS)

    def test_chinese_terms_and_script(self):
        self.assertEqual(mr.tag_text('优先发展农业和木材采集'), {'food': ['农业']})
        self.assertEqual(mr.tag_text('發展貿易，與鄰居保持友好關係'),
                         {'trade': ['貿易'], 'diplomacy': ['友好', '鄰居', '關係']})
        self.assertEqual(mr.tag_text('优先保障基础生产'), {})      # 基础 alone is not 基础设施
        for theme, words in mr.KEYWORDS_ZH.items():
            self.assertIn(theme, mr.THEMES)
            for k in words:
                self.assertGreaterEqual(len(k), 2, k)
                self.assertIn(theme, mr.tag_text(k), k)
        self.assertEqual(mr.text_script('Grow food'), 'latin')
        self.assertEqual(mr.text_script('种植作物'), 'han')
        self.assertEqual(mr.text_script('种植 field-t-14-11'), 'mixed')
        self.assertEqual(mr.text_script('Ελλάδα'), 'other')
        self.assertEqual(mr.text_script(' 3 '), 'empty')

    def test_accept_theme_follows_offer_kind(self):
        o = {'offers': [{'id': 'x', 'kind': 'offer_treaty'}, {'id': 'y', 'kind': 'offer_food'}]}
        self.assertEqual(mr.order_theme('accept', 'x', o), 'diplomacy')
        self.assertEqual(mr.order_theme('accept', 'y', o), 'trade')
        self.assertEqual(mr.order_theme('accept', 'zzz', o), 'trade')
        self.assertEqual(mr.order_theme('none'), 'nothing_chosen')

    def test_broad_reading_adds_food_to_barter_orders_only(self):
        import barter_collateral
        # Every barter order is a trade order; pledges post the two barter offer kinds.
        for o in mr.BARTER_ORDERS:
            self.assertEqual(mr.ORDER_THEMES[o], 'trade', o)
            self.assertEqual(mr.order_also_themes(o), ('food',), o)
        self.assertEqual(set(barter_collateral.POST.values()), set(mr.BARTER_OFFER_KINDS))
        self.assertLessEqual(set(barter_collateral.POST), set(mr.BARTER_ORDERS))
        o = {'offers': [{'id': 'x', 'kind': 'offer_treaty'}, {'id': 'y', 'kind': 'offer_food'},
                        {'id': 'z', 'kind': 'offer_timber'}]}
        self.assertEqual(mr.order_also_themes('accept', 'y', o), ('food',))
        self.assertEqual(mr.order_also_themes('accept', 'z', o), ('food',))
        self.assertEqual(mr.order_also_themes('accept', 'x', o), ())
        self.assertEqual(mr.order_also_themes('accept', 'gone', o), ())
        for order in ('decline_barter', 'withdraw_pledge', 'market_bid', 'contribute_food',
                      'stock_town_pantry', 'plant', 'none', None):
            self.assertEqual(mr.order_also_themes(order), (), order)
        # Strict and broad differ only where a barter order meets food text.
        self.assertEqual(mr.agreement(['food'], 'trade'), 'mismatch')
        self.assertEqual(mr.agreement(['food'], 'trade', ('food',)), 'match')
        self.assertEqual(mr.agreement(['welfare'], 'trade', ('food',)), 'mismatch')
        self.assertEqual(mr.agreement([], 'trade', ('food',)), 'no_stated_theme')
        self.assertEqual(mr.agreement(['food'], 'nothing_chosen', ('food',)), 'nothing_chosen')


class HandBuiltReplay(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.replay = hand_replay()
        cls.r = mr.analyse(cls.replay, bin_rounds=2)

    def test_only_model_source_is_model_behaviour(self):
        self.assertEqual(self.r['seats']['a']['model_decisions'], 6)
        self.assertEqual(self.r['seats']['c']['decisions_by_control'], {'scripted': 6})
        self.assertEqual(self.r['seats']['d']['decisions_by_control'], {'fallback': 6})
        for r in self.r['rows']:
            self.assertEqual(r['model_behaviour'], r['seat'] in 'ab')
        self.assertEqual(self.r['says_vs_does']['all']['model_decisions'], 12)
        self.assertEqual(self.r['verification']['digest'], 'match')
        self.assertEqual(self.r['verification']['reproduction'], 'unavailable')

    def test_rows_keep_text_tags_order_theme_and_outcome(self):
        a1 = row(self.r, 1, 'a')
        self.assertEqual(a1['priority'], 'Expand our outposts')
        self.assertEqual(a1['stated_themes'], ['food', 'expansion'])
        self.assertEqual(a1['priority_themes'], ['expansion'])
        self.assertEqual(a1['matched_keywords'], {'food': ['food*'], 'expansion': ['expand*', 'land', 'outpost*']})
        self.assertEqual((a1['order_theme'], a1['outcome'], a1['agreement']), ('expansion', 'completed', 'match'))
        a2 = row(self.r, 2, 'a')
        self.assertEqual((a2['order_theme'], a2['stated_themes'], a2['agreement']), ('food', ['diplomacy'], 'mismatch'))
        self.assertEqual((a2['outcome'], a2['refusal_reason'], a2['refusal_event']),
                         ('refused', 'requires 2 work effort and 1 timber', 'e2'))
        b2 = row(self.r, 2, 'b')
        self.assertEqual((b2['order_theme'], b2['agreement']), ('diplomacy', 'match'))
        self.assertEqual(row(self.r, 3, 'a')['outcome'], 'nothing_chosen')
        b3 = row(self.r, 3, 'b')   # module-matched refusal without an order field
        self.assertEqual((b3['outcome'], b3['refusal_kind'], b3['refusal_reason']),
                         ('refused', 'federation_deferred', 'No open federation'))
        self.assertEqual(b3['order_theme'], 'welfare')
        self.assertEqual(row(self.r, 5, 'b')['agreement'], 'no_stated_theme')
        self.assertEqual(row(self.r, 1, 'd')['priority'], 'Engine fallback')

    def test_says_vs_does_counts_model_rows_only(self):
        a = self.r['says_vs_does']['a']
        self.assertEqual(a['counts'], {'match': 4, 'mismatch': 1, 'nothing_chosen': 1})
        self.assertEqual((a['agreement_rate'], a['agreement_denominator']), (0.8, 5))
        self.assertEqual(a['matrix']['diplomacy'], {'food': 1})
        self.assertEqual(a['by_theme']['food']['orders_of_theme'], 4)
        self.assertEqual(a['by_theme']['food']['stated_when_ordered'], 3)
        b = self.r['says_vs_does']['b']
        self.assertEqual(b['counts'], {'match': 3, 'no_stated_theme': 3})
        self.assertNotIn('c', self.r['says_vs_does'] and
                         [k for k, v in self.r['says_vs_does'].items() if v['model_decisions'] and k == 'c'])
        self.assertEqual(self.r['says_vs_does']['c']['model_decisions'], 0)
        self.assertEqual(self.r['says_vs_does']['all']['counts']['match'], 7)
        # No barter order here meets food text, so both readings agree.
        for who in 'ab':
            s = self.r['says_vs_does'][who]
            self.assertEqual((s['counts_broad'], s['agreement_rate_broad']), (s['counts'], s['agreement_rate']))
        self.assertEqual(row(self.r, 1, 'b')['order_also_themes'], ['food'])
        self.assertEqual(row(self.r, 2, 'b')['order_also_themes'], [])   # accept of a treaty

    def test_theme_share_bins(self):
        bins = self.r['theme_share']['bins']
        self.assertEqual([(b['from_round'], b['to_round']) for b in bins], [(1, 2), (3, 4), (5, 6)])
        first = bins[0]['seats']['a']
        self.assertEqual(first['model_decisions'], 2)
        self.assertEqual(first['order_theme_share'], {'expansion': 0.5, 'food': 0.5})
        self.assertEqual(first['stated_mention_share'], {'diplomacy': 0.5, 'expansion': 0.5, 'food': 0.5})
        self.assertEqual(bins[0]['seats']['c']['model_decisions'], 0)
        self.assertEqual(bins[0]['seats']['all']['model_decisions'], 4)

    def test_follow_through_ladder(self):
        ladder = {x['order']: x for x in self.r['follow_through']['by_order']}
        self.assertEqual(ladder['harvest']['chosen'], 3)
        self.assertEqual(ladder['plant']['refused'], 1)
        self.assertEqual(ladder['expand']['completed'], 4)
        self.assertEqual(ladder['expand']['shown'], 12)          # a and b, six rounds
        self.assertNotIn('contest', ladder)                      # chosen only by the scripted seat
        mine = {x['order']: x for x in self.r['follow_through']['by_seat']['a']}
        self.assertEqual((mine['harvest']['chosen'], mine['expand']['shown'], mine['plant']['refused']), (3, 6, 1))
        self.assertNotIn('offer_food', mine)
        self.assertEqual(self.r['follow_through']['by_seat']['c'], [])
        self.assertEqual(self.r['follow_through']['chain_audit']['status'], 'unavailable')

    def test_shocks_visibility_and_windows(self):
        shocks = self.r['shock_reactions']['shocks']
        got = sorted((s['seat'], s['kind'], s['event_round'], s['visible_from_round']) for s in shocks)
        self.assertEqual(got, sorted([
            ('a', 'site_lost', 2, 3),
            ('a', 'trade_failed', 3, 4), ('b', 'trade_failed', 3, 4),
            ('a', 'trade_expired', 3, 4),           # barter offer; b's treaty expiry is not a trade
            ('d', 'trade_failed', 3, 4),            # declined offer, the poster's side
            *[(s, 'drought', 4, 4) for s in 'abcd']]))
        # b lost a site in e10 but that event was private to c and d.
        lost = next(s for s in shocks if s['seat'] == 'a' and s['kind'] == 'site_lost')
        self.assertEqual(lost['before']['rounds'], [1, 2])
        self.assertTrue(lost['before_censored'])
        self.assertEqual(lost['after']['rounds'], [3, 4, 5])
        self.assertEqual(lost['before']['order_themes'], {'expansion': 1, 'food': 1})
        self.assertEqual(lost['after']['order_themes'], {'food': 2, 'nothing_chosen': 1})
        self.assertEqual(lost['other_shocks_in_window'], 3)
        d = next(s for s in shocks if s['seat'] == 'd' and s['kind'] == 'trade_failed')
        self.assertEqual((d['before']['model_decisions'], d['after']['model_decisions']), (0, 0))
        summary = self.r['shock_reactions']['summary']['drought']
        self.assertEqual(summary['shocks'], 4)
        self.assertEqual(summary['before']['model_decisions'], 6)
        self.assertEqual(summary['after']['order_themes'], {'expansion': 3, 'food': 3})
        self.assertEqual(summary['with_model_decisions_on_both_sides'], 2)

    def test_build_csv_and_cli_never_overwrite(self):
        report = mr.build([self.replay], 2, False, ['hand.json'])
        self.assertEqual(report['schema'], mr.SCHEMA)
        self.assertIn('interpretation layer', report['interpretation_notice'])
        self.assertEqual(report['runs'][0]['follow_through']['chain_audit']['status'], 'not_attempted')
        self.assertEqual(report['theme_table']['order_themes']['expand'], 'expansion')
        json.dumps(report, allow_nan=False)
        out = io.StringIO()
        evil = deepcopy(self.replay)
        evil['turns'][0]['decisions']['a']['action']['priority'] = '=HYPERLINK("x")'
        mr.write_csv(mr.build([evil], use_chain_audit=False), out)
        lines = list(csv.DictReader(io.StringIO(out.getvalue())))
        self.assertEqual(len(lines), 24)
        self.assertEqual(lines[0]['priority'], '\'=HYPERLINK("x")')
        self.assertEqual(lines[0]['model_behaviour'], 'True')
        with TemporaryDirectory() as d:
            src = Path(d) / 'r.json'
            src.write_text(json.dumps(self.replay))
            dest, table = Path(d) / 'm.json', Path(d) / 'm.csv'
            with redirect_stdout(io.StringIO()):
                mr.main([str(src), '--json', str(dest), '--csv', str(table), '--no-chain-audit'])
            self.assertEqual(json.loads(dest.read_text())['runs'][0]['source_file'], 'r.json')
            with self.assertRaises(FileExistsError):
                mr.main([str(src), '--json', str(dest), '--no-chain-audit'])
            self.assertEqual(table.read_text().splitlines()[0].split(',')[:3], ['replay_sha256', 'round', 'seat'])


class BroadReading(unittest.TestCase):
    """Barter orders whose text names food: strict mismatch, broad match."""

    @classmethod
    def setUpClass(cls):
        seats = {s: {'name': s.upper(), 'policy': s} for s in 'abcd'}
        offers = [{'id': 'of', 'kind': 'offer_food'}, {'id': 'ot', 'kind': 'offer_treaty'}]
        plan = [('offer_timber', 'b', 'We need food', ''),            # strict mismatch, broad match
                ('accept', 'of', 'Feed our people', ''),              # accept of a barter offer
                ('accept', 'ot', 'Food first', ''),                   # accept of a treaty: diplomacy
                ('decline_barter', 'of', 'Save food', ''),            # declines move nothing
                ('offer_food', 'b', 'Trade grain for timber', ''),    # matches in both readings
                ('pledge_food', 'b', '保障粮食供应', '')]               # Chinese food text
        turns = []
        for n, (order, target, priority, statement) in enumerate(plan, 1):
            dec = {s: {'source': 'model' if s == 'a' else 'scripted', 'attempts': [{}],
                       'action': act(order, target, priority, statement) if s == 'a' else act()}
                   for s in 'abcd'}
            obs = {s: {'seat': s, 'targets': {}, 'offers': offers} for s in 'abcd'}
            turns.append({'turn': n, 'observations': obs, 'decisions': dec, 'events': [],
                          'before': {}, 'after': {}})
        cls.replay = seal({'mode': 'scripted', 'title': 'broad', 'seats': seats,
                           'scenario': {}, 'initial': {}, 'turns': turns})
        cls.r = mr.analyse(cls.replay, use_chain_audit=False)

    def test_rows_carry_both_readings(self):
        got = [(r['order_theme'], r['agreement'], r['agreement_broad'])
               for r in self.r['rows'] if r['seat'] == 'a']
        self.assertEqual(got, [('trade', 'mismatch', 'match'), ('trade', 'mismatch', 'match'),
                               ('diplomacy', 'mismatch', 'mismatch'), ('trade', 'mismatch', 'mismatch'),
                               ('trade', 'match', 'match'), ('trade', 'mismatch', 'match')])
        self.assertEqual(row(self.r, 6, 'a')['text_script'], 'han')
        for r in self.r['rows']:
            if r['seat'] != 'a':
                self.assertEqual((r['agreement'], r['agreement_broad']), ('nothing_chosen', 'nothing_chosen'))

    def test_aggregates_share_one_denominator(self):
        a = self.r['says_vs_does']['a']
        self.assertEqual(a['counts'], {'match': 1, 'mismatch': 5})
        self.assertEqual(a['counts_broad'], {'match': 4, 'mismatch': 2})
        self.assertEqual((a['agreement_rate'], a['agreement_rate_broad'], a['agreement_denominator']),
                         (round(1 / 6, 4), round(4 / 6, 4), 6))
        self.assertEqual(a['by_script']['han']['agreement_rate_broad'], 1.0)
        self.assertEqual(a['by_script']['latin']['counts_broad'], {'match': 3, 'mismatch': 2})
        self.assertEqual(a['matrix']['food'], {'diplomacy': 1, 'trade': 5})   # matrix stays strict
        self.assertEqual(self.r['says_vs_does']['b']['agreement_rate_broad'], None)

    def test_output_documents_the_reading(self):
        rep = mr.build([self.replay], use_chain_audit=False)
        self.assertIn('strict reading', rep['definitions']['agreement'])
        self.assertEqual(rep['definitions']['agreement_broad'], mr.BROAD_READING)
        self.assertIn('Other orders that move food keep one theme', mr.BROAD_READING)
        self.assertIn('the topic, not the direction', mr.BROAD_READING)
        self.assertEqual(rep['theme_table']['order_also_themes']['offer_timber'], ['food'])
        self.assertNotIn('contribute_food', rep['theme_table']['order_also_themes'])
        self.assertEqual(rep['theme_table']['order_also_themes_accept'],
                         {'offer_food': ['food'], 'offer_timber': ['food']})
        out = io.StringIO()
        mr.write_csv(rep, out)
        lines = list(csv.DictReader(io.StringIO(out.getvalue())))
        self.assertEqual([x['agreement_broad'] for x in lines if x['seat'] == 'a'],
                         ['match', 'match', 'mismatch', 'mismatch', 'match', 'match'])


class LabourByMention(unittest.TestCase):
    """Worker split of model decisions, grouped by whether their text mentions a theme."""

    @classmethod
    def setUpClass(cls):
        seats = {s: {'name': s.upper(), 'policy': s} for s in 'abcd'}
        plan = {'a': [('Feed our people', '', 1, 5, 2), ('Hold steady', 'More food now', 2, 6, 0),
                      ('Expand the border', '', 6, 1, 1)],
                'b': [('Food stores', '', 3, 3, 2), ('Trade with neighbours', '', 4, 4, 0), ('', '', 8, 0, 0)]}
        turns = []
        for n in range(3):
            dec = {}
            for s in 'abcd':
                if s in plan:
                    priority, statement, farm, wood, effort = plan[s][n]
                    dec[s] = {'source': 'model', 'attempts': [{}],
                              'action': act('none', '', priority, statement, farm, wood, effort)}
                else:   # scripted seats talk about food and farm hard; they must not count
                    dec[s] = {'source': 'scripted', 'attempts': [],
                              'action': act('none', '', 'Feed everyone', '', 8, 0, 0)}
            obs = {s: {'seat': s, 'targets': {}, 'offers': []} for s in 'abcd'}
            turns.append({'turn': n + 1, 'observations': obs, 'decisions': dec, 'events': [],
                          'before': {}, 'after': {}})
        cls.replay = seal({'mode': 'scripted', 'title': 'labour', 'seats': seats,
                           'scenario': {}, 'initial': {}, 'turns': turns})
        cls.r = mr.analyse(cls.replay, use_chain_audit=False)

    def test_food_text_split_per_seat(self):
        self.assertEqual([('food' in r['stated_themes']) for r in self.r['rows'] if r['seat'] in 'ab'],
                         [True, True, True, False, False, False])
        self.assertNotIn('food', row(self.r, 2, 'a')['priority_themes'])   # food named only in the statement
        a = self.r['says_vs_does']['a']['labour_by_mention']['food']
        self.assertEqual(a['stated'], {'decisions': 2, 'farm': 3, 'wood': 11, 'effort': 2,
                                       'farm_share': 0.1875, 'wood_share': 0.6875, 'effort_share': 0.125})
        self.assertEqual(a['not_stated'], {'decisions': 1, 'farm': 6, 'wood': 1, 'effort': 1,
                                           'farm_share': 0.75, 'wood_share': 0.125, 'effort_share': 0.125})
        b = self.r['says_vs_does']['b']['labour_by_mention']['food']
        self.assertEqual((b['stated']['farm_share'], b['not_stated']['farm_share'], b['not_stated']['effort']),
                         (0.375, 0.75, 0))

    def test_all_pools_model_seats_only(self):
        food = self.r['says_vs_does']['all']['labour_by_mention']['food']
        self.assertEqual(food['stated'], {'decisions': 3, 'farm': 6, 'wood': 14, 'effort': 4,
                                          'farm_share': 0.25, 'wood_share': 0.5833, 'effort_share': 0.1667})
        self.assertEqual((food['not_stated']['decisions'], food['not_stated']['farm']), (3, 18))
        self.assertEqual(self.r['says_vs_does']['c']['labour_by_mention']['food']['stated'],
                         {'decisions': 0, 'farm': 0, 'wood': 0, 'effort': 0,
                          'farm_share': None, 'wood_share': None, 'effort_share': None})
        for who in ('a', 'b', 'all'):
            sv = self.r['says_vs_does'][who]
            for th, groups in sv['labour_by_mention'].items():
                self.assertEqual(groups['stated']['decisions'] + groups['not_stated']['decisions'],
                                 sv['model_decisions'])
                for k in ('farm', 'wood', 'effort'):
                    self.assertEqual(groups['stated'][k] + groups['not_stated'][k], sv['labour_totals'][k])
        self.assertEqual(set(self.r['says_vs_does']['all']['labour_by_mention']), set(mr.THEMES))

    def test_definition_is_documented(self):
        rep = mr.build([self.replay], use_chain_audit=False)
        self.assertIn('compare the two groups', rep['definitions']['labour_by_mention'])

class ModelSourceRule(unittest.TestCase):
    def test_same_credit_as_release_acceptance_rule(self):
        # The fixture of test_release_acceptance_study, unchanged in shape.
        o = {'targets': {'expand': ['tile-test']}, 'offers': []}
        obs = {s: {**o, 'seat': s} for s in 'abcd'}
        obs['d']['governor_inactive'] = True
        labor = {'order': 'expand', 'target': 'tile-test', 'farm': 8, 'wood': 2, 'effort': 2,
                 'priority': 'Expand', 'statement': 'Claim land'}
        after = {'seats': {s: {'food': 1} for s in 'abcd'}}
        r = {'mode': 'timed-models', 'initial': after, 'scenario': {}, 'scenario_sha256': 'placeholder',
             'seats': {s: {'policy': s} for s in 'abcd'},
             'runtime': {'timed': {'schedule': {'policy': 'automatic'}}},
             'turns': [{'turn': 1, 'after': after, 'observations': obs,
                        'decisions': {s: {'source': source, 'clock_status': status, 'action': labor, 'attempts': []}
                                      for s, source, status in [('a', 'model', 'accepted'), ('b', 'fallback', 'deadline_missed'),
                                                                ('c', 'scripted', 'not-timed'), ('d', 'inactive', 'eliminated')]},
                        'events': [{'kind': 'expanded', 'seat': 'a'}]}]}
        seal(r)
        with TemporaryDirectory() as d:
            f = Path(d) / 'fixture.json'
            f.write_text(json.dumps(r))
            reference = analyze(f)
        mine = mr.analyse(r, use_chain_audit=False)
        for s in 'abcd':
            self.assertEqual(mine['seats'][s]['model_decisions'],
                             reference['seats'][s]['denominators']['accepted_automatic_model'], s)
        self.assertEqual({s: mine['seats'][s]['decisions_by_control'] for s in 'abcd'},
                         {'a': {'model': 1}, 'b': {'fallback': 1}, 'c': {'scripted': 1}, 'd': {'inactive': 1}})

    def test_clock_and_synthetic_and_manual_are_not_model(self):
        d = {'source': 'model', 'clock_status': 'deadline_missed', 'action': act()}
        timed = {'runtime': {'timed': {'evidence': 'studio-real-clock'}}}
        self.assertEqual(mr.control(timed, 'a', d, {}), ('model_not_accepted:deadline_missed', False))
        self.assertEqual(mr.control(timed, 'a', {**d, 'clock_status': 'accepted'}, {}), ('model', True))
        synthetic = {'runtime': {'timed': {'evidence': 'synthetic'}}}
        self.assertEqual(mr.control(synthetic, 'a', {**d, 'clock_status': 'accepted'}, {}),
                         ('synthetic_adapter', False))
        self.assertEqual(mr.control({}, 'a', {'source': 'manual-external'}, {}), ('manual-external', False))
        self.assertEqual(mr.control({}, 'a', {'source': 'model'}, {'governor_inactive': True}), ('inactive', False))
        self.assertEqual(mr.control({}, 'a', None, {}), ('no_decision', False))


class EngineReplay(unittest.TestCase):
    """An engine-verified local-models replay built from an authored field case.

    Seat a's authored orders stand in for accepted replies (its 'attempts' hold the
    real prompt and the authored JSON); b, c and d are engine fallback turns.
    """

    @classmethod
    def setUpClass(cls):
        from harvest_stakes_fixture import case, scenario
        base = case(scenario(448931), 'lean', 'harvest')
        c = engine.prepare(base['scenario'])
        w = engine.start(c)
        records = []
        for i, t in enumerate(base['turns']):
            decisions = {}
            for s in 'abcd':
                o = engine.observe(c, w, s, i)
                if s == 'a':
                    a = {**t['decisions']['a']['action'], 'priority': 'Plant, tend and harvest food',
                         'statement': 'Fields feed the households.'}
                    log = {'input': engine.prompt(o), 'output': json.dumps(a)}
                    decisions[s] = {'source': 'model', 'action': a, 'attempts': [log]}
                else:
                    log = {'input': engine.prompt(o), 'output': '{}', 'error': 'authored stand-in rejection'}
                    decisions[s] = {'source': 'fallback', 'action': engine.fallback(o), 'attempts': [log]}
            rec = engine.record(c, w, decisions, i)
            records.append(rec)
            w = rec['after']
        labels = {s: 'authored stand-in' for s in 'abcd'}
        cls.replay = engine.make_replay(c, labels, records, 'local-models')
        cls.r = mr.analyse(cls.replay)

    def test_chain_audit_joins_model_rows_only(self):
        self.assertEqual(self.r['verification'], {'digest': 'match', 'reproduction': 'engine_verify_exact'})
        ladder = {x['order']: x for x in self.r['follow_through']['by_order']}
        self.assertEqual(ladder['plant']['chain.started'], 1)
        self.assertEqual(ladder['plant']['chain.terminal_harvested'], 1)
        self.assertEqual(self.r['follow_through']['by_seat']['a'][0]['order'], 'tend')
        self.assertEqual(self.r['follow_through']['by_seat']['b'], [])
        self.assertEqual(ladder['tend']['chosen'], 2)
        self.assertEqual(ladder['harvest']['completed'], 1)
        self.assertEqual(row(self.r, 1, 'a')['chain']['terminal_status'], 'harvested')
        self.assertNotIn('chain', row(self.r, 1, 'b'))
        self.assertEqual(self.r['seats']['b']['decisions_by_control'], {'fallback': 4})
        self.assertEqual(self.r['says_vs_does']['all']['counts'], {'match': 4})

    def test_altered_replay_reports_unavailable_audit_but_keeps_rows(self):
        bad = deepcopy(self.replay)
        bad['turns'][-1]['after']['seats']['a']['food'] += 1
        bad['replay_sha256'] = engine.digest({k: v for k, v in bad.items() if k != 'replay_sha256'})
        r = mr.analyse(bad)
        self.assertEqual(r['follow_through']['chain_audit']['status'], 'unavailable')
        self.assertRegex(r['follow_through']['chain_audit']['reason'], 'Checkpoint differs')
        self.assertEqual(len(r['rows']), 16)
        self.assertNotIn('chain', row(r, 1, 'a'))


class ScriptedFixtures(unittest.TestCase):
    def test_scripted_fixture_replays_are_never_model_behaviour(self):
        for name in ('scripted-advanced.json', 'scripted-crown-loss.json'):
            replay = mr.load_replay(ROOT / 'replays' / name)
            r = mr.analyse(replay)
            self.assertTrue(r['rows'], name)
            self.assertFalse(any(x['model_behaviour'] for x in r['rows']), name)
            self.assertEqual(r['says_vs_does']['all']['model_decisions'], 0)
            self.assertEqual(r['says_vs_does']['all']['agreement_rate'], None)
            self.assertTrue(all(b['seats']['all']['model_decisions'] == 0 for b in r['theme_share']['bins']))
            self.assertTrue(all(x.get('chosen', 0) == 0 and x.get('shown', 0) == 0
                                for x in r['follow_through']['by_order']))
            for s in r['shock_reactions']['shocks']:
                self.assertEqual(s['before']['model_decisions'] + s['after']['model_decisions'], 0)
            self.assertEqual(r['verification']['reproduction'], 'engine_verify_exact')
        crown = mr.analyse(mr.load_replay(ROOT / 'replays' / 'scripted-crown-loss.json'), use_chain_audit=False)
        self.assertIn('inactive', crown['seats']['a']['decisions_by_control'])
        self.assertEqual(crown['shock_reactions']['summary']['site_lost']['shocks'], 1)


class Viewer(unittest.TestCase):
    def test_offline_page_contract(self):
        page = (ROOT / 'mind-viewer.html').read_text()
        self.assertIn("connect-src 'none'", page)
        self.assertIn("default-src 'none'", page)
        # The SVG namespace is an identifier, never fetched; no other URL may appear.
        self.assertLessEqual(set(re.findall(r'https?://[^\s\'"]*', page)), {'http://www.w3.org/2000/svg'})
        self.assertNotIn('<form', page)
        for banned in ('fetch(', 'XMLHttpRequest', 'WebSocket', 'EventSource', 'sendBeacon',
                       'import(', '<link', '<iframe', 'src="', "src='", 'innerHTML', 'eval('):
            self.assertNotIn(banned, page, banned)
        self.assertIn('type="file"', page)
        self.assertIn(mr.SCHEMA, page)
        self.assertIn('prefers-reduced-motion', page)
        self.assertIn('aria-live', page)
        self.assertIn('interpretation layer', page.lower())
        self.assertIn('max-width:470px', page.replace(' ', ''))


if __name__ == '__main__':
    unittest.main()
