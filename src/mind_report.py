"""What each seat said mattered next to what it did, read from recorded replays only.

For every seat and round this report lists the recorded public priority and
statement, theme tags taken from that text, the theme of the chosen order and the
round's outcome. It then summarises, using model decisions only:

* each theme's share of stated text and of chosen orders over time;
* says-versus-does agreement (does the chosen order's theme appear in the text?);
* a follow-through ladder by order kind, joined with decision_chain_audit where the
  replay reproduces exactly under this code;
* orders in the 3 decision rounds before and after a drought, a lost site, or a
  failed or expired trade.

Interpretation layer. Theme tags come from a fixed keyword table and an
order-to-theme table defined below. They are a reading aid, not a measurement of
intent: a tag means the text mentions the topic ('avoid war' is tagged defence and
conflict), and the order table is one reasonable grouping among several.

Model behaviour means a decision recorded with source 'model', from an active seat,
accepted by the clock in a timed match, and not produced by a synthetic adapter.
Scripted, fallback, inactive caretaker and operator-pasted (manual-external)
decisions are listed but never counted as model behaviour. This follows the rule in
tests/release_acceptance_study.py and decision_chain_audit.identity.

The report starts no inference and contacts nothing. It reads JSON files only.
"""
from collections import Counter, defaultdict
import argparse
import csv
import gzip
import importlib
import json
from pathlib import Path
import re
import unicodedata

SCHEMA = 'founding-lines/mind-report/1'
WINDOW = 3
DEFAULT_BIN = 5

INTERPRETATION_NOTICE = (
    'Theme tags are an interpretation layer: a fixed keyword table applied to the public '
    'priority and statement, and a fixed order-to-theme table. A tag means the topic is '
    'mentioned, not that the player favours it, and the text is what the player chose to '
    'write, not hidden reasoning. Only decisions recorded as accepted model output count '
    'as model behaviour; scripted, fallback, inactive and manual turns are shown but '
    'never credited to a model. Descriptive only: not a ranking and not causal evidence.')

THEMES = ('food', 'growth_housing', 'expansion', 'trade', 'defence_conflict',
          'diplomacy', 'knowledge_culture', 'welfare', 'infrastructure')
THEME_LABELS = {
    'food': 'Food', 'growth_housing': 'Growth and housing', 'expansion': 'Expansion',
    'trade': 'Trade', 'defence_conflict': 'Defence and conflict', 'diplomacy': 'Diplomacy',
    'knowledge_culture': 'Knowledge and culture', 'welfare': 'Welfare',
    'infrastructure': 'Infrastructure',
    'other': 'Other (governance, labour, production, environment)',
    'unmapped': 'Order not in this table', 'nothing_chosen': 'Nothing chosen',
}

# Matching: text is Unicode-normalised (NFKC), case-folded and split into runs of
# letters. A keyword ending in '*' matches any word starting with the stem; other
# keywords match whole words only. A keyword with a space matches consecutive words.
# Ambiguous words that are often used generically ('build', 'protect', 'secure',
# 'offer', 'settlement', 'service', 'yield', 'tend') are left out on purpose.
# 'maintain*' and 'worker*' were removed after the first pilot read (see
# KEYWORD_REVISIONS): every decision allocates workers, and 'maintain' mostly
# qualified production or soil.
KEYWORDS = {
    'food': ('food*', 'meal*', 'hunger', 'hungry', 'starv*', 'famine', 'harvest*', 'crop*',
             'farm*', 'field', 'fields', 'grain*', 'granar*', 'ration*', 'sow', 'sowing',
             'plant', 'plants', 'planting', 'planted', 'irrigat*', 'eat', 'eats', 'eating',
             'eaten', 'feed', 'feeding', 'unfed', 'nourish*', 'drought*', 'storage'),
    'growth_housing': ('grow', 'grows', 'growing', 'growth', 'population*', 'populace',
                       'resident*', 'household*', 'housing', 'house', 'houses', 'shelter*',
                       'dwelling*', 'famil*', 'birth*', 'child', 'children', 'newborn*',
                       'immigra*', 'migrat*', 'workforce'),
    'expansion': ('expand*', 'expansion*', 'outpost*', 'territor*', 'claim*', 'coloni*',
                  'colony', 'land', 'lands', 'scout*', 'explor*', 'frontier*', 'settle',
                  'settling', 'new settlement'),
    'trade': ('trade*', 'trading', 'barter*', 'exchang*', 'market*', 'merchant*', 'buy',
              'buying', 'sell', 'selling', 'sale', 'sales', 'price*', 'freight*', 'cargo*',
              'export*', 'import*', 'commerce', 'commercial', 'swap*', 'customs', 'tariff*',
              'shipment*', 'goods', 'credit*', 'loan*', 'borrow*', 'repay*'),
    'defence_conflict': ('defen*', 'guard*', 'militar*', 'militia*', 'army', 'armies',
                         'troop*', 'soldier*', 'attack*', 'contest*', 'conflict*', 'rival*',
                         'war', 'wars', 'warfare', 'threat*', 'invad*', 'invasion*',
                         'seize*', 'captur*', 'conquer*', 'conquest*', 'raid*', 'fortif*',
                         'weapon*', 'hostil*', 'aggress*', 'deterr*', 'retaliat*', 'enemy',
                         'enemies', 'surrender*', 'wall', 'walls', 'recruit*'),
    'diplomacy': ('diploma*', 'treaty', 'treaties', 'peace*', 'alliance*', 'ally', 'allies',
                  'allied', 'covenant*', 'accord', 'accords', 'cooperat*', 'federat*',
                  'negotiat*', 'relation*', 'neighbor*', 'neighbour*', 'trust*', 'goodwill',
                  'friendship', 'friendly', 'partner*', 'ceasefire*', 'truce*', 'pact*',
                  'agreement*', 'arbitrat*', 'mediat*', 'envoy*', 'delegat*'),
    'knowledge_culture': ('knowledge', 'learn*', 'study', 'studies', 'studying', 'research*',
                          'educat*', 'school*', 'teach*', 'tuition', 'apprentic*', 'mentor*',
                          'skill*', 'culture*', 'cultural', 'festival*', 'heritage', 'art',
                          'arts', 'artist*', 'archive*', 'tradition*', 'library', 'libraries',
                          'reading', 'scholar*', 'innovat*', 'technolog*', 'ceremon*',
                          'museum*', 'music*', 'story', 'stories'),
    'welfare': ('welfare', 'care', 'caring', 'health*', 'sanitat*', 'wellbeing', 'well being',
                'relief', 'poor', 'poverty', 'needy', 'vulnerable', 'aid', 'charity',
                'comfort', 'morale', 'happiness', 'happy', 'sick*', 'disease*', 'medic*',
                'hospital*', 'clinic*', 'elder*', 'orphan*', 'pension*', 'pantry',
                'pantries', 'garden*'),
    'infrastructure': ('infrastructure*', 'road*', 'construct*', 'bridge*', 'port', 'ports',
                       'harbor*', 'harbour*', 'mill', 'mills', 'joinery', 'hub', 'hubs',
                       'workshop*', 'warehouse*', 'repair*', 'maintenance'),
}

# Chinese (simplified and traditional) terms for the same nine themes. Chinese has
# no spaces between words, so these match as substrings of the normalised text.
# Single characters and generic verbs ('增长' increase, '扩大' enlarge, '建设' build,
# '发展' develop) are left out, as the generic English words are.
KEYWORDS_ZH = {
    'food': ('粮食', '糧食', '食物', '食品', '农业', '農業', '农场', '農場', '农田', '農田', '种植',
             '種植', '播种', '播種', '收获', '收穫', '收成', '作物', '庄稼', '莊稼', '饥饿', '飢餓',
             '饥荒', '饑荒', '灌溉', '粮仓', '糧倉', '口粮', '口糧', '干旱', '乾旱'),
    'growth_housing': ('人口', '居民', '住房', '住宅', '房屋', '住所', '庇护', '庇護', '家庭', '家户',
                       '家戶', '出生', '移民'),
    'expansion': ('扩张', '擴張', '扩展', '擴展', '领地', '領地', '领土', '領土', '前哨', '殖民',
                  '侦察', '偵察', '探索', '土地'),
    'trade': ('贸易', '貿易', '交易', '交换', '交換', '市场', '市場', '买卖', '買賣', '出售', '购买',
              '購買', '货运', '貨運', '价格', '價格', '关税', '關稅', '信贷', '信貸', '贷款', '貸款'),
    'defence_conflict': ('防御', '防禦', '防守', '军事', '軍事', '军队', '軍隊', '士兵', '攻击', '攻擊',
                         '冲突', '衝突', '战争', '戰爭', '威胁', '威脅', '入侵', '敌人', '敵人', '争夺',
                         '爭奪', '对手', '對手'),
    'diplomacy': ('外交', '条约', '條約', '和平', '联盟', '聯盟', '盟友', '合作', '邻居', '鄰居', '邻国',
                  '鄰國', '关系', '關係', '谈判', '談判', '协议', '協議', '停火', '信任', '友好'),
    'knowledge_culture': ('知识', '知識', '学习', '學習', '研究', '教育', '学校', '學校', '教学', '教學',
                          '学徒', '學徒', '技能', '文化', '节日', '節日', '遗产', '遺產', '艺术', '藝術',
                          '档案', '檔案', '传统', '傳統', '学费', '學費'),
    'welfare': ('福利', '健康', '卫生', '衛生', '救济', '救濟', '援助', '贫困', '貧困', '照顾', '照顧',
                '医疗', '醫療', '疾病', '幸福', '士气', '士氣'),
    'infrastructure': ('基础设施', '基礎設施', '道路', '桥梁', '橋樑', '港口', '磨坊', '工坊', '作坊',
                       '仓库', '倉庫', '修理', '维修', '維修'),
}
KEYWORD_REVISIONS = (
    'Revised once, after reading the first pilot replay (aa9e5c77..., 98 rounds) and before '
    'reporting its numbers: removed maintain* and worker* as generic in this game, and added '
    'KEYWORDS_ZH because two seats often wrote in Chinese. The Chinese list translates the '
    'theme concepts; it was not built from word counts in that replay. Each row records its '
    'text script, and says_vs_does reports agreement by script, so the effect is visible.')

# Order-to-theme table. 'other' groups governance, labour policy, production and
# environment orders that fit none of the nine themes. Public food relief
# (reserves, pantries, relief freight and petitions) is welfare; own farming and
# storage is food. 'accept' is resolved by the accepted offer's kind (barter is
# trade, a treaty is diplomacy); an unknown offer kind stays 'trade'.
_ORDER_GROUPS = {
    'food': ('granary', 'irrigation', 'plant', 'tend', 'harvest', 'plant_cycle', 'stop_cycle',
             'commission_field_crew', 'cancel_field_crew', 'ration_policy', 'water_share',
             'water_priority', 'rest_field'),
    'growth_housing': ('book_service_works', 'work_service_works', 'cancel_service_works',
                       'start_shelter_wing', 'work_shelter_wing', 'cancel_shelter_wing',
                       'repair_shelter_wing', 'propose_migration', 'accept_migration',
                       'cancel_migration'),
    'expansion': ('scout', 'expand', 'assign_scout', 'move_scout', 'colonize', 'work_colony',
                  'cancel_colony'),
    'trade': ('offer_food', 'offer_timber', 'accept', 'pledge_food', 'pledge_timber',
              'withdraw_pledge', 'decline_barter', 'decline_freight', 'counter_barter',
              'offer_water_access', 'accept_water_access', 'revoke_water_access',
              'market_bid', 'market_ask', 'market_cancel', 'credit_fund', 'credit_borrow',
              'credit_repay', 'offer_freight', 'accept_freight', 'reroute_freight',
              'offer_workshop_freight', 'accept_workshop_freight', 'decline_workshop_freight',
              'cancel_held_workshop_freight', 'set_customs', 'set_town_customs',
              'clear_town_customs'),
    'defence_conflict': ('contest', 'recruit', 'train', 'move', 'guard', 'declare_rivalry',
                         'propose_surrender', 'challenge_crown'),
    'diplomacy': ('offer_treaty', 'peace', 'ceasefire', 'invite_federation', 'ratify_federation',
                  'refuse_federation', 'pay_federation', 'settle_federation',
                  'leave_federation', 'propose_terms', 'counter_terms', 'accept_terms',
                  'refuse_terms', 'withdraw_terms', 'honor_terms', 'offer_peace_renewal',
                  'accept_peace_renewal', 'refuse_peace_renewal', 'withdraw_peace_renewal',
                  'send_note', 'offer_covenant', 'accept_covenant', 'honor_covenant',
                  'withdraw_covenant', 'propose_accord', 'ratify_accord', 'pooled_contribution',
                  'request_arbitration', 'consent_arbitration', 'decline_arbitration',
                  'decide_arbitration'),
    'knowledge_culture': ('teach_local_archive', 'endow_reading_room', 'begin_study',
                          'work_study', 'enroll_occupation', 'teach_occupation',
                          'begin_mentorship', 'work_mentorship', 'end_mentorship',
                          'preserve_occupation', 'enroll_archive_successor',
                          'teach_archive_successor', 'cancel_archive_successor',
                          'archive_practice', 'festival', 'share_practice', 'study_import',
                          'tuition_grant', 'apprentice', 'train_apprentice',
                          'fund_town_tuition', 'commission_art', 'schedule_gathering',
                          'retire_gathering', 'start_interpretation', 'work_interpretation',
                          'read_interpretation'),
    'welfare': ('petition_federation', 'approve_federation', 'deposit_local_relief',
                'contribute_food', 'reserve_hold', 'reserve_meals', 'build_sanitation',
                'assign_delegation', 'fund_recovery', 'confirm_recovery_pact',
                'register_service_client', 'authorize_service_pass', 'deliver_service_grant',
                'leave_service_register', 'accept_relief', 'establish_garden', 'tend_garden',
                'variety_policy', 'establish_town_pantry', 'stock_town_pantry',
                'open_town_supply', 'hold_town_supply', 'open_town_care', 'pause_town_care'),
    'infrastructure': ('charter_network_site', 'maintain_network_site', 'build_road',
                       'work_road', 'cancel_road', 'maintain_road', 'begin_development',
                       'work_development', 'cancel_development', 'maintain_development',
                       'build_port', 'work_port', 'cancel_port', 'install_hub', 'install_mill',
                       'install_joinery', 'repair_hub', 'pause_hub', 'resume_hub',
                       'repair_hub_from_yard', 'fund_town_works', 'request_works_compact',
                       'grant_works_compact', 'decline_works_compact', 'install_water_wheel',
                       'install_wind_sails', 'set_works_power'),
    'other': ('propose_civic_form', 'withdraw_civic_form', 'staff_toolworks',
              'end_toolworks_placement', 'promote_toolworks', 'restore_watershed',
              'restore_crown_services', 'make_fuel', 'make_tools', 'petition_review',
              'review_petition', 'council_fund', 'council_propose', 'council_enact',
              'council_withdraw', 'conserve_grove', 'restore_grove', 'wage_policy',
              'pledge_cooperative', 'nominate_delegate', 'register_title', 'appeal_title',
              'municipal_compact', 'request_civic_review', 'consent_civic_review',
              'decline_civic_review', 'decide_civic_review', 'set_public_dues', 'set_household_levy',
              'protect_habitat', 'restore_habitat'),
}
ORDER_THEMES = {o: theme for theme, orders in _ORDER_GROUPS.items() for o in orders}
ORDER_THEMES['none'] = 'nothing_chosen'
NOTHING_ORDERS = {'none'}

# Second, broad reading of says-versus-does. Every barter swaps food for timber:
# the sender of offer_food gives food and receives timber, the sender of
# offer_timber the reverse (engine.py, barter clearing). pledge_food and
# pledge_timber post the same offers with collateral (barter_collateral.POST), and
# counter_barter posts one with new food:timber terms (economics.counter). So these
# orders, and accept of an offer_food or offer_timber offer, also count as food
# when the text names food. No theme names timber, so timber adds nothing. Other
# orders that move food (public reserve, pantry, federation dues, markets, freight)
# keep one theme in both readings: this reading answers only whether a barter
# order whose text talks about food should count as food.
BARTER_ORDERS = ('offer_food', 'offer_timber', 'pledge_food', 'pledge_timber', 'counter_barter')
BARTER_OFFER_KINDS = ('offer_food', 'offer_timber')
ORDER_ALSO_THEMES = {o: ('food',) for o in BARTER_ORDERS}
BROAD_READING = ('broad: as strict, but a barter order (offer_food, offer_timber, pledge_food, '
                 'pledge_timber, counter_barter, or accept of a food or timber offer) also matches '
                 'when the text names food, because every barter swaps food for timber. It matches '
                 'the topic, not the direction: offer_food sends food away and offer_timber asks for '
                 'it, and both match text that names food. Other orders that move food keep one '
                 'theme. Same denominator as strict: the broad reading can only turn a mismatch '
                 'into a match.')

# Same-round events that record an order not taking effect. Kinds ending in
# '_deferred' are refusals unless listed in NOT_REFUSALS. Refusals usually carry
# the order; for the few that do not, the order must belong to the named module.
REFUSAL_KINDS = {'offer_rejected', 'cargo_refused', 'claim_lost', 'claim_tied'}
NOT_REFUSALS = {'ceremonial_gathering_deferred',  # scheduled automatically, not an order
                'water_draw_deferred'}            # harvest still resolves, dry
UNLABELLED_REFUSAL_MODULES = {
    'arbitration_deferred': 'arbitration', 'civic_review_deferred': 'civic_appeal',
    'peace_renewal_deferred': 'peace_renewal', 'federation_deferred': 'federation',
    'customs_earmark_deferred': 'municipal_customs',
    'network_endowment_deferred': 'network_endowment',
    'works_compact_deferred': 'town_budget_compacts', 'town_care_deferred': 'town_care',
    'town_tuition_deferred': 'town_tuition'}
CLAIM_ORDERS = {'expand', 'contest'}

SHOCK_KINDS = ('drought', 'site_lost', 'trade_failed', 'trade_expired')
SHOCK_DEFINITIONS = {
    'drought': "first round of each run of rounds listed in the scenario's drought_turns; "
               'visible in that round\'s observation, so the after-window starts that round',
    'site_lost': "an event whose owner_before is the seat and owner_after another seat, or "
                 "crown_control_transferred with the seat as prior_controller",
    'trade_failed': 'cargo_failed for either party; barter_declined or freight_declined for the '
                    'party whose offer was declined',
    'trade_expired': 'offer_expired for a barter offer, freight_offer_expired, market_expired '
                     'or contract_expired, for the posting seat',
}
TRADE_FAILED = {'cargo_failed'}
TRADE_DECLINED = {'barter_declined', 'freight_declined'}
TRADE_EXPIRED = {'offer_expired', 'freight_offer_expired', 'market_expired', 'contract_expired'}

ORDER_MODULES = (
    'farm_work_orders', 'barter_collateral', 'government_forms', 'federation', 'affordances',
    'guild_placements', 'watershed_rights', 'civic_network', 'network_endowment', 'crown_loss',
    'politics', 'peace_renewal', 'world', 'civic', 'society', 'economics', 'specialization',
    'diplomacy', 'settlement', 'ecology', 'market', 'accords', 'generations',
    'resident_mentorship', 'archive_succession', 'institutions', 'recovery',
    'service_continuity', 'service_works', 'culture', 'finance', 'resources', 'transport',
    'mobility', 'household_levy', 'welfare', 'jurisdiction', 'civic_appeal', 'revenue', 'municipal_customs',
    'infrastructure', 'town_services', 'town_budget_compacts', 'town_pantry', 'town_care',
    'town_tuition', 'heritage', 'migration', 'habitat', 'arbitration')
_ORDER_ATTRS = ('ORDERS', 'ADVANCEMENT_ORDERS', 'REROUTE_ORDERS', 'WORKSHOP_ORDERS',
                'RELIEF_ORDER', 'WORKSHOP_RECALL', 'YARD_REPAIR', 'ENERGY_ORDERS')


def module_orders(name):
    """Every order a game module can list, from its own constants."""
    mod = importlib.import_module(name)
    out = []
    for attr in _ORDER_ATTRS:
        v = getattr(mod, attr, None)
        if v is not None:
            out += [v] if isinstance(v, str) else list(v)
    return tuple(out)


def all_game_orders():
    import engine
    out = set(engine.ORDERS)
    for name in ORDER_MODULES:
        out.update(module_orders(name))
    return out


# --- text and order themes -------------------------------------------------

def words(text):
    if not isinstance(text, str):
        return []
    return re.findall(r'[^\W\d_]+', unicodedata.normalize('NFKC', text).casefold())


def _matches(keyword, tokens, joined):
    if ' ' in keyword:
        return f' {keyword} ' in joined
    if keyword.endswith('*'):
        stem = keyword[:-1]
        return any(t.startswith(stem) for t in tokens)
    return keyword in tokens


def tag_text(text):
    """Theme -> sorted matched keywords, for themes the text mentions."""
    tokens = words(text)
    joined = ' ' + ' '.join(tokens) + ' '
    tokenset = set(tokens)
    plain = unicodedata.normalize('NFKC', text).casefold() if isinstance(text, str) else ''
    out = {}
    for theme in THEMES:
        hits = []
        for k in KEYWORDS[theme]:
            if ' ' in k or k.endswith('*'):
                ok = _matches(k, tokens, joined)
            else:
                ok = k in tokenset
            if ok:
                hits.append(k)
        hits += [k for k in KEYWORDS_ZH[theme] if k in plain]
        if hits:
            out[theme] = sorted(hits)
    return out


def text_script(text):
    """'latin', 'han', 'mixed' (both), 'other' (letters of neither) or 'empty'."""
    if not isinstance(text, str):
        return 'empty'
    han = bool(re.search(r'[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]', text))
    latin = bool(re.search(r'[A-Za-z]', unicodedata.normalize('NFKC', text)))
    if han and latin:
        return 'mixed'
    if han or latin:
        return 'han' if han else 'latin'
    return 'other' if re.search(r'[^\W\d_]', text) else 'empty'


def _accepted_kind(target, obs) -> 'str | None':
    offer = next((x for x in (obs or {}).get('offers', []) or []
                  if isinstance(x, dict) and x.get('id') == target), None)
    return offer.get('kind') if offer else None


def order_theme(order, target=None, obs=None):
    if not isinstance(order, str) or not order:
        return 'nothing_chosen'
    if order == 'accept' and _accepted_kind(target, obs) == 'offer_treaty':
        return 'diplomacy'
    return ORDER_THEMES.get(order, 'unmapped')


def order_also_themes(order, target=None, obs=None) -> tuple:
    """Extra themes an order counts as under the broad reading (see BARTER_ORDERS)."""
    if order == 'accept':
        return ('food',) if _accepted_kind(target, obs) in BARTER_OFFER_KINDS else ()
    return ORDER_ALSO_THEMES.get(order, ()) if isinstance(order, str) else ()


# --- who decided --------------------------------------------------------------

def control(replay, seat, decision, obs):
    """Return (label, counts_as_model_behaviour)."""
    if decision is None:
        return 'no_decision', False
    source = decision.get('source', 'unrecorded')
    timed = (replay.get('runtime') or {}).get('timed') or {}
    if source == 'inactive' or (obs or {}).get('governor_inactive'):
        return 'inactive', False
    if source != 'model':
        return str(source), False
    if timed.get('evidence') == 'synthetic':
        return 'synthetic_adapter', False
    if timed and decision.get('clock_status') != 'accepted':
        return 'model_not_accepted:' + str(decision.get('clock_status')), False
    return 'model', True


# --- outcomes -----------------------------------------------------------------

_MODULE_ORDER_CACHE = {}


def _module_has(kind, order):
    name = UNLABELLED_REFUSAL_MODULES.get(kind)
    if not name:
        return False
    if name not in _MODULE_ORDER_CACHE:
        try:
            _MODULE_ORDER_CACHE[name] = set(module_orders(name))
        except ImportError:
            _MODULE_ORDER_CACHE[name] = set()
    return order in _MODULE_ORDER_CACHE[name]


def is_refusal_kind(kind):
    return isinstance(kind, str) and kind not in NOT_REFUSALS and (
        kind.endswith('_deferred') or kind in REFUSAL_KINDS)


def refusals(turn, seat, order):
    """Same-round events recording that this seat's chosen order did not take effect."""
    found = []
    for e in turn.get('events', []):
        kind = e.get('kind')
        if e.get('seat') != seat or not is_refusal_kind(kind):
            continue
        if kind in ('claim_lost', 'claim_tied'):
            if order in CLAIM_ORDERS:
                found.append(e)
        elif 'order' in e:
            if e['order'] == order:
                found.append(e)
        elif _module_has(kind, order):
            found.append(e)
    return found


def outcome(turn, seat, action):
    order = (action or {}).get('order')
    if not order or order in NOTHING_ORDERS:
        return {'outcome': 'nothing_chosen'}
    found = refusals(turn, seat, order)
    if found:
        e = found[0]
        return {'outcome': 'refused', 'refusal_reason': e.get('reason') or e.get('text'),
                'refusal_event': e.get('id'), 'refusal_kind': e.get('kind')}
    return {'outcome': 'completed'}


def agreement(stated, done, also=()):
    """Strict reading with also=(); the broad reading passes order_also_themes."""
    if done == 'nothing_chosen':
        return 'nothing_chosen'
    if done not in THEMES:
        return 'order_outside_themes'
    if not stated:
        return 'no_stated_theme'
    return 'match' if done in stated or any(th in stated for th in also) else 'mismatch'


# --- per-round rows -----------------------------------------------------------

def _clip(text, limit=512):
    return text[:limit] if isinstance(text, str) else ''


def round_rows(replay):
    rows = []
    for turn in replay.get('turns', []):
        t = turn['turn']
        for seat in sorted(turn.get('decisions', {})):
            d = turn['decisions'][seat]
            obs = (turn.get('observations') or {}).get(seat) or {}
            label, model = control(replay, seat, d, obs)
            a = (d or {}).get('action') or {}
            priority, statement = _clip(a.get('priority')), _clip(a.get('statement'))
            p_tags, s_tags = tag_text(priority), tag_text(statement)
            stated = sorted(set(p_tags) | set(s_tags), key=THEMES.index)
            keywords = {k: sorted(set(p_tags.get(k, [])) | set(s_tags.get(k, []))) for k in stated}
            done = order_theme(a.get('order'), a.get('target'), obs)
            also = order_also_themes(a.get('order'), a.get('target'), obs)
            row = {'round': t, 'seat': seat, 'control': label, 'model_behaviour': model,
                   'priority': priority, 'statement': statement,
                   'text_script': text_script(priority + ' ' + statement),
                   'priority_themes': sorted(p_tags, key=THEMES.index),
                   'statement_themes': sorted(s_tags, key=THEMES.index),
                   'stated_themes': stated, 'matched_keywords': keywords,
                   'order': a.get('order'), 'target': a.get('target'), 'order_theme': done,
                   'order_also_themes': list(also),
                   'target_listed': _target_listed(a, obs),
                   'farm': a.get('farm'), 'wood': a.get('wood'), 'effort': a.get('effort'),
                   'attempts': len((d or {}).get('attempts') or []),
                   'agreement': agreement(stated, done),
                   'agreement_broad': agreement(stated, done, also)}
            row.update(outcome(turn, seat, a))
            rows.append(row)
    return rows


def _target_listed(action, obs):
    order = action.get('order')
    if not order:
        return None
    try:
        from orders import choices
        listed = choices(order, obs)
    except Exception:
        listed = (obs.get('targets') or {}).get(order, [])
    if not isinstance(listed, list):
        return None
    return action.get('target') in listed or (listed == [''] and action.get('target', '') == '')


# --- aggregates ---------------------------------------------------------------

def _share(counter, n):
    return {k: round(v / n, 4) for k, v in sorted(counter.items())} if n else {}


def theme_share(rows, rounds, bin_rounds):
    bins = []
    seats = sorted({r['seat'] for r in rows})
    for lo in range(1, max(rounds, 0) + 1, bin_rounds):
        hi = min(lo + bin_rounds - 1, rounds)
        entry = {'from_round': lo, 'to_round': hi, 'seats': {}}
        for who in seats + ['all']:
            sel = [r for r in rows if r['model_behaviour'] and lo <= r['round'] <= hi
                   and (who == 'all' or r['seat'] == who)]
            stated = Counter(th for r in sel for th in r['stated_themes'])
            done = Counter(r['order_theme'] for r in sel)
            entry['seats'][who] = {'model_decisions': len(sel),
                                   'with_stated_theme': sum(bool(r['stated_themes']) for r in sel),
                                   'stated_mention_share': _share(stated, len(sel)),
                                   'order_theme_share': _share(done, len(sel))}
        bins.append(entry)
    return {'bin_rounds': bin_rounds, 'bins': bins}


def _labour(rows):
    total = Counter()
    for r in rows:
        total.update({k: r[k] for k in ('farm', 'wood', 'effort') if type(r[k]) is int})
    workers = sum(total.values())
    return {'decisions': len(rows), **{k: total[k] for k in ('farm', 'wood', 'effort')},
            **{k + '_share': round(total[k] / workers, 4) if workers else None for k in ('farm', 'wood', 'effort')}}


def says_vs_does(rows):
    out = {}
    seats = sorted({r['seat'] for r in rows})
    for who in seats + ['all']:
        sel = [r for r in rows if r['model_behaviour'] and (who == 'all' or r['seat'] == who)]
        counts = Counter(r['agreement'] for r in sel)
        broad = Counter(r['agreement_broad'] for r in sel)
        matrix = defaultdict(Counter)
        for r in sel:
            if r['order_theme'] == 'nothing_chosen':
                continue
            for th in r['stated_themes'] or ['no_stated_theme']:
                matrix[th][r['order_theme']] += 1
        judged = counts['match'] + counts['mismatch']
        judged_broad = broad['match'] + broad['mismatch']
        by_theme = {}
        for th in THEMES:
            said = [r for r in sel if th in r['stated_themes'] and r['order_theme'] in THEMES]
            did = [r for r in sel if r['order_theme'] == th]
            by_theme[th] = {'stated_with_themed_order': len(said),
                            'order_matches_when_stated': sum(r['order_theme'] == th for r in said),
                            'orders_of_theme': len(did),
                            'stated_when_ordered': sum(th in r['stated_themes'] for r in did)}
        by_script = {}
        for script in sorted({r['text_script'] for r in sel}):
            c = Counter(r['agreement'] for r in sel if r['text_script'] == script)
            cb = Counter(r['agreement_broad'] for r in sel if r['text_script'] == script)
            n = c['match'] + c['mismatch']
            by_script[script] = {'model_decisions': sum(c.values()), 'counts': dict(sorted(c.items())),
                                 'agreement_rate': round(c['match'] / n, 4) if n else None,
                                 'counts_broad': dict(sorted(cb.items())),
                                 'agreement_rate_broad': round(cb['match'] / n, 4) if n else None}
        labour = Counter()
        for r in sel:
            labour.update({k: r[k] for k in ('farm', 'wood', 'effort') if type(r[k]) is int})
        by_mention = {}
        for th in THEMES:
            parts = {'stated': [r for r in sel if th in r['stated_themes']],
                     'not_stated': [r for r in sel if th not in r['stated_themes']]}
            by_mention[th] = {key: _labour(part) for key, part in parts.items()}
        out[who] = {'model_decisions': len(sel), 'counts': dict(sorted(counts.items())),
                    'agreement_rate': round(counts['match'] / judged, 4) if judged else None,
                    'agreement_denominator': judged,
                    'counts_broad': dict(sorted(broad.items())),
                    'agreement_rate_broad': round(broad['match'] / judged_broad, 4) if judged_broad else None,
                    'by_script': by_script, 'labour_totals': dict(sorted(labour.items())),
                    'labour_by_mention': by_mention,
                    'by_theme': by_theme,
                    'matrix': {k: dict(sorted(v.items())) for k, v in sorted(matrix.items())}}
    return out


def _shown_orders(obs):
    try:
        import engine
        from orders import choices
        allowed = engine.allowed_orders(obs)
        return {o for o in allowed if choices(o, obs)}
    except Exception:
        return {k for k, v in (obs.get('targets') or {}).items() if isinstance(v, list) and v}


def chain_audit(replay):
    """decision_chain_audit.audit when this code reproduces the replay exactly."""
    try:
        import decision_chain_audit
        return decision_chain_audit.audit(replay), None
    except Exception as e:  # recorded, never hidden
        return None, f'{type(e).__name__}: {e}'


def follow_through(replay, rows, use_chain_audit=True):
    """Ladder by order kind, for all model seats together and for each seat."""
    model = {(r['round'], r['seat']) for r in rows if r['model_behaviour']}
    ladder = defaultdict(Counter)       # (seat or 'all', order) -> counts

    def bump(seat, order, key, n=1):
        ladder[('all', order)][key] += n
        ladder[(seat, order)][key] += n

    for turn in replay.get('turns', []):
        for seat, obs in sorted((turn.get('observations') or {}).items()):
            if (turn['turn'], seat) in model:
                for o in _shown_orders(obs or {}):
                    bump(seat, o, 'shown')
    for r in rows:
        if not r['model_behaviour'] or not r['order']:
            continue
        bump(r['seat'], r['order'], 'chosen')
        bump(r['seat'], r['order'], 'chosen_listed_target', int(bool(r['target_listed'])))
        bump(r['seat'], r['order'], r['outcome'])
    chain = {'status': 'not_attempted', 'reason': 'disabled'}
    by_row = {}
    if use_chain_audit:
        report, error = chain_audit(replay)
        if report is None:
            chain = {'status': 'unavailable', 'reason': error}
        else:
            import decision_chain_audit
            chain = {'status': 'engine_verify_exact', 'tracked_orders': sorted(decision_chain_audit.ORDERS)}
            for x in report['observations']:
                if (x['round'], x['seat']) not in model:
                    continue
                s, o = x['seat'], x['order']
                if x.get('opportunity'):
                    bump(s, o, 'chain.listed_windows')
                    if x['opportunity']['worker_feasible_targets']:
                        bump(s, o, 'chain.worker_feasible_windows')
                if x['selected']:
                    bump(s, o, 'chain.selected')
                    bump(s, o, 'chain.' + x['selection'])
                    if x.get('start'):
                        bump(s, o, 'chain.started')
                    if x.get('terminal'):
                        bump(s, o, 'chain.terminal_' + x['terminal']['status'])
                    by_row[(x['round'], s)] = {
                        'start_event': (x.get('start') or {}).get('event_id'),
                        'start_status': x.get('start_status'),
                        'terminal_status': (x.get('terminal') or {}).get('status')}
    for r in rows:
        if (r['round'], r['seat']) in by_row:
            r['chain'] = by_row[(r['round'], r['seat'])]

    def table(who):
        items = [(o, c) for (w, o), c in ladder.items() if w == who and any(c.values())]
        return [{'order': o, 'theme': ORDER_THEMES.get(o, 'unmapped'), **dict(sorted(c.items()))}
                for o, c in sorted(items, key=lambda kv: (-kv[1]['chosen'], -kv[1]['shown'], kv[0]))]
    seats = sorted({r['seat'] for r in rows})
    return {'chain_audit': chain, 'by_order': table('all'), 'by_seat': {s: table(s) for s in seats}}


def _visible(e, seat):
    if isinstance(e.get('private_to'), list):
        return seat in e['private_to']
    if e.get('privacy') == 'participants' and isinstance(e.get('participants'), list):
        return seat in e['participants']
    return True


def _offer_kind(turn, offer_id):
    for state in ('before', 'after'):
        for x in (turn.get(state) or {}).get('offers', []) or []:
            if isinstance(x, dict) and x.get('id') == offer_id:
                return x.get('kind')
    return None


def find_shocks(replay):
    seats = sorted(replay.get('seats') or {})
    turns = replay.get('turns', [])
    played = {t['turn'] for t in turns}
    found = {}

    def add(seat, kind, t, visible, ev):
        k = (seat, kind, visible)
        x = found.setdefault(k, {'seat': seat, 'kind': kind, 'event_round': t,
                                 'visible_from_round': visible, 'evidence': []})
        x['evidence'].append(ev)

    drought = sorted(x for x in (replay.get('scenario') or {}).get('drought_turns', []) or []
                     if isinstance(x, int) and x in played)
    for d in drought:
        if d - 1 not in drought:
            for seat in seats:
                add(seat, 'drought', d, d, {'source': 'scenario.drought_turns', 'round': d})
    for turn in turns:
        t = turn['turn']
        for e in turn.get('events', []):
            kind = e.get('kind')
            ev = {'event_id': e.get('id'), 'event_kind': kind}
            lost = []
            if e.get('owner_before') in seats and e.get('owner_after') not in (None, e.get('owner_before')):
                lost.append(e['owner_before'])
            if kind == 'crown_control_transferred' and e.get('prior_controller') in seats \
                    and e.get('controller') != e.get('prior_controller'):
                lost.append(e['prior_controller'])
            for seat in lost:
                if _visible(e, seat):
                    add(seat, 'site_lost', t, t + 1, ev)
            if kind in TRADE_FAILED:
                for seat in {e.get('seat'), e.get('target_seat')} & set(seats):
                    if _visible(e, seat):
                        add(seat, 'trade_failed', t, t + 1, ev)
            elif kind in TRADE_DECLINED:
                seat = e.get('target_seat')
                if seat in seats and _visible(e, seat):
                    add(seat, 'trade_failed', t, t + 1, ev)
            elif kind in TRADE_EXPIRED:
                seat = e.get('seat')
                if kind == 'offer_expired':
                    offer = _offer_kind(turn, e.get('offer'))
                    if offer == 'offer_treaty':
                        continue
                    ev = {**ev, 'offer_kind': offer or 'unknown'}
                if seat in seats and _visible(e, seat):
                    add(seat, 'trade_expired', t, t + 1, ev)
    return sorted(found.values(), key=lambda x: (x['visible_from_round'], x['seat'], x['kind']))


def _window(rows_by_key, seat, rounds):
    sel = [rows_by_key[(r, seat)] for r in rounds if (r, seat) in rows_by_key
           and rows_by_key[(r, seat)]['model_behaviour']]
    return {'rounds': list(rounds), 'model_decisions': len(sel),
            'order_themes': dict(sorted(Counter(r['order_theme'] for r in sel).items())),
            'orders': dict(sorted(Counter(r['order'] for r in sel).items())),
            'stated_themes': dict(sorted(Counter(th for r in sel for th in r['stated_themes']).items())),
            'outcomes': dict(sorted(Counter(r['outcome'] for r in sel).items()))}


def shock_reactions(replay, rows, window=WINDOW):
    by_key = {(r['round'], r['seat']): r for r in rows}
    first = min((t['turn'] for t in replay.get('turns', [])), default=1)
    last = max((t['turn'] for t in replay.get('turns', [])), default=0)
    shocks = find_shocks(replay)
    out = []
    for s in shocks:
        v = s['visible_from_round']
        before = [r for r in range(v - window, v) if first <= r <= last]
        after = [r for r in range(v, v + window) if first <= r <= last]
        overlap = sum(1 for o in shocks if o is not s and o['seat'] == s['seat']
                      and v - window <= o['visible_from_round'] < v + window)
        out.append({**s, 'window_rounds': window,
                    'before': _window(by_key, s['seat'], before),
                    'after': _window(by_key, s['seat'], after),
                    'before_censored': len(before) < window, 'after_censored': len(after) < window,
                    'other_shocks_in_window': overlap})
    summary = {}
    for kind in SHOCK_KINDS:
        sel = [x for x in out if x['kind'] == kind]
        entry = {'shocks': len(sel)}
        for side in ('before', 'after'):
            n = sum(x[side]['model_decisions'] for x in sel)
            themes = Counter()
            for x in sel:
                themes.update(x[side]['order_themes'])
            entry[side] = {'model_decisions': n, 'order_themes': dict(sorted(themes.items())),
                           'order_theme_share': _share(themes, n)}
        entry['with_model_decisions_on_both_sides'] = sum(
            1 for x in sel if x['before']['model_decisions'] and x['after']['model_decisions'])
        summary[kind] = entry
    return {'window_rounds': window, 'definitions': SHOCK_DEFINITIONS, 'shocks': out,
            'summary': summary}


# --- run and report -----------------------------------------------------------

def digest_check(replay):
    if 'replay_sha256' not in replay:
        return 'absent'
    import hashlib
    core = {k: v for k, v in replay.items() if k != 'replay_sha256'}
    try:
        body = json.dumps(core, sort_keys=True, ensure_ascii=True, separators=(',', ':'),
                          allow_nan=False).encode()
    except ValueError:
        return 'mismatch'
    return 'match' if hashlib.sha256(body).hexdigest() == replay['replay_sha256'] else 'mismatch'


def code_hints(replay):
    runtime = replay.get('runtime') or {}
    timed = runtime.get('timed') or {}
    pins = (timed.get('runtime_pins') or {})
    return {k: v for k, v in {
        'schema_version': replay.get('schema_version'), 'engine_version': replay.get('engine_version'),
        'runtime_source_pins': pins.get('sources'), 'clock_evidence': timed.get('evidence'),
        'timed_status': timed.get('status'), 'machine': runtime.get('machine'),
    }.items() if v is not None}


# --- founding choice (present only when a replay records one) -----------------------

SITE_TOPICS = {
    'water': ('water*', 'river*', 'spring*', 'stream*', 'brook*', 'irrigat*', 'lake*', 'wet*'),
    'timber': ('forest*', 'wood', 'woods', 'wooded', 'woodland*', 'timber*', 'tree*', 'lumber*',
               'grove*', 'log', 'logs', 'logging'),
    'farmland': ('plain', 'plains', 'farm*', 'field', 'fields', 'fertil*', 'crop*', 'grain*', 'arable',
                 'soil*', 'grass*', 'pasture*', 'food*', 'harvest*'),
    'ridge': ('ridge*', 'hill*', 'highland*', 'rock*', 'stone*', 'mountain*', 'defen*', 'high ground'),
    'spacing': ('distance*', 'distant', 'far', 'away', 'space', 'spacing', 'spacious', 'room', 'isolat*',
                'neighbo*', 'remote', 'apart', 'crowd*', 'rival*', 'border*', 'alone', 'separat*'),
    'proximity': ('arriv*', 'close', 'closer', 'closest', 'near', 'nearer', 'nearest', 'nearby',
                  'proximity', 'short', 'quick*'),
}
# topic -> (fact name, value in the seat's own candidate facts, which direction ranks first)
SITE_FACTS = {
    'water': ('river_distance', lambda q: q['water']['river_distance'], 'lower'),
    'timber': ('forest_tiles_within_2', lambda q: q['within_2']['forest'], 'higher'),
    'farmland': ('plains_tiles_within_2', lambda q: q['within_2']['plains'], 'higher'),
    'ridge': ('ridge_tiles_within_2', lambda q: q['within_2']['ridge'], 'higher'),
    'spacing': ('nearest_other_candidate', lambda q: min(q['distance_to_candidates'].values(), default=None), 'higher'),
    'proximity': ('distance_from_arrival', lambda q: q['distance_from_arrival'], 'lower'),
}
FOUNDING_DEFINITION = (
    'One row per founding decision. stated_site_topics: site topics the priority or statement mention, by '
    'the SITE_TOPICS keyword table. fact_checks: for each stated topic, the fact the topic is read against, '
    "the chosen site's value, the best value among the sites offered to that seat in that round, and the "
    "chosen site's rank (1 = best; ties share a rank; a missing value, such as no river at all, ranks last). "
    "The direction says which way ranks first; it is a reading aid ('avoid the ridge' still ranks more ridge "
    'first). Aggregates use model decisions only. Descriptive, not a judgement of intent.')


def tag_topics(text):
    tokens = words(text)
    joined = ' ' + ' '.join(tokens) + ' '
    return {t: sorted(k for k in keys if _matches(k, tokens, joined))
            for t, keys in SITE_TOPICS.items() if any(_matches(k, tokens, joined) for k in keys)}


def _fact_check(topic, chosen, offered):
    name, value, direction = SITE_FACTS[topic]
    def key(q):
        v = value(q)
        return (v is None, 0 if v is None else v if direction == 'lower' else -v)
    mine = key(chosen)
    best = min(offered, key=key)
    return {'topic': topic, 'fact': name, 'direction': direction, 'chosen': value(chosen),
            'best_offered': value(best), 'rank': 1 + sum(key(q) < mine for q in offered),
            'offered': len(offered), 'chosen_is_best': key(best) == mine}


def founding_rows(replay):
    record = replay.get('founding') or {}
    via = {}
    for rnd in record.get('rounds', []):
        for e in rnd.get('events', []):
            if e.get('kind') == 'home_founded':
                via[e['seat']] = e.get('via')
    rows = []
    for rnd in record.get('rounds', []):
        results = {}
        for e in rnd.get('events', []):
            if e.get('kind') == 'founding_pick_refused':
                results[e['seat']] = 'refused_not_listed'
            elif e.get('kind') == 'founding_conflict' and e.get('outcome') == 'lost':
                results[e['seat']] = 'lost_draw'
            elif e.get('kind') == 'home_founded' and e.get('via') != 'fallback':
                results[e['seat']] = 'founded'
        for seat in sorted(rnd.get('decisions', {})):
            d = rnd['decisions'][seat]
            obs = (rnd.get('observations') or {}).get(seat) or {}
            label, model = control(replay, seat, d, obs)
            a = (d or {}).get('action') or {}
            priority, statement = _clip(a.get('priority')), _clip(a.get('statement'))
            topics = tag_topics(priority + ' ' + statement)
            offered = (obs.get('founding_choice') or {}).get('candidates') or []
            chosen = next((q for q in offered if q['tile'] == a.get('target')), None)
            rows.append({'round': rnd.get('round'), 'seat': seat, 'control': label, 'model_behaviour': model,
                         'priority': priority, 'statement': statement, 'site': a.get('target'),
                         'listed': chosen is not None, 'result': results.get(seat),
                         'site_facts': chosen, 'stated_site_topics': sorted(topics),
                         'matched_keywords': topics,
                         'fact_checks': [_fact_check(t, chosen, offered) for t in sorted(topics)] if chosen else [],
                         'final_site': (record.get('sites') or {}).get(seat), 'final_via': via.get(seat)})
    return rows


def founding_report(replay):
    rows = founding_rows(replay)
    model = [r for r in rows if r['model_behaviour']]
    topics = {}
    for t in SITE_TOPICS:
        checks = [c for r in model for c in r['fact_checks'] if c['topic'] == t]
        best = sum(c['chosen_is_best'] for c in checks)
        topics[t] = {'mentions': len(checks), 'chosen_is_best': best,
                     'chosen_is_best_share': round(best / len(checks), 4) if checks else None}
    record = replay.get('founding') or {}
    conflicts = [c for rnd in record.get('rounds', []) for c in (rnd.get('resolution') or {}).get('conflicts', [])]
    fallbacks = [x for rnd in record.get('rounds', []) for x in (rnd.get('resolution') or {}).get('fallback', [])]
    return {'definition': FOUNDING_DEFINITION, 'sites': record.get('sites'),
            'map_symmetry': (replay.get('map_symmetry') or {}).get('status'),
            'candidate_symmetry': ((replay.get('map_symmetry') or {}).get('candidates') or {}).get('status'),
            'rounds': len(record.get('rounds', [])), 'conflicts': conflicts, 'fallbacks': fallbacks,
            'rows': rows,
            'model': {'decisions': len(model),
                      'with_site_topic': sum(bool(r['stated_site_topics']) for r in model),
                      'topics': topics}}


def analyse(replay, bin_rounds=DEFAULT_BIN, use_chain_audit=True, label=None):
    rows = round_rows(replay)
    rounds = max((t['turn'] for t in replay.get('turns', [])), default=0)
    seats = {}
    for s, info in sorted((replay.get('seats') or {}).items()):
        mine = [r for r in rows if r['seat'] == s]
        seats[s] = {'name': info.get('name'), 'declared_label': info.get('policy'),
                    'decisions_by_control': dict(sorted(Counter(r['control'] for r in mine).items())),
                    'model_decisions': sum(r['model_behaviour'] for r in mine)}
    ft = follow_through(replay, rows, use_chain_audit)
    return {'source_file': label, 'replay_sha256': replay.get('replay_sha256'),
            'scenario_sha256': replay.get('scenario_sha256'), 'title': replay.get('title'),
            'mode': replay.get('mode'), 'complete': replay.get('complete'),
            'committed_rounds': len(replay.get('turns', [])), 'last_round': rounds,
            'code': code_hints(replay),
            'verification': {'digest': digest_check(replay),
                             'reproduction': ft['chain_audit']['status']},
            'seats': seats, 'rows': rows,
            'theme_share': theme_share(rows, rounds, bin_rounds),
            'says_vs_does': says_vs_does(rows), 'follow_through': ft,
            'shock_reactions': shock_reactions(replay, rows),
            **({'founding': founding_report(replay)} if 'founding' in replay else {})}


DEFINITIONS = {
    'model_behaviour': 'source is model, the seat is active, the clock accepted it in a timed match, '
                       'and the runtime is not a synthetic adapter. All aggregates use only these rows.',
    'stated_themes': 'union of themes tagged in priority and statement by the keyword tables',
    'text_script': "latin, han, mixed, other or empty: which script the priority and statement use. "
                   'Coverage of the keyword tables differs by script.',
    'labour_totals': 'summed farm, wood and effort allocations of model decisions; every decision, '
                     "including 'none', also allocates workers",
    'labour_by_mention': 'for each theme, the summed farm, wood and effort allocations of model decisions '
                         'whose text mentions the theme (stated) and of those that do not (not_stated), '
                         'with each as a share of all workers allocated in that group. Mentioning a theme '
                         'is not a request for it: compare the two groups, not the text with the split.',
    'order_theme': 'theme of the chosen order by the order table; accept is resolved by offer kind',
    'outcome': "completed: the order was chosen and the engine recorded no same-round refusal for it "
               "(this is not proof of a lasting effect; multi-round chains are in follow_through.chain); "
               "refused: a same-round refusal event names this seat and order, with its recorded reason; "
               "nothing_chosen: the order was 'none'",
    'agreement': "match: the order's theme is among the stated themes; mismatch: themes were stated "
                 "and the order's theme is not one of them; no_stated_theme: the text has no tag; "
                 "order_outside_themes: the order is 'other' or unmapped. agreement_rate = "
                 'match / (match + mismatch). This is the strict reading: one theme per order.',
    'agreement_broad': BROAD_READING,
    'matrix': 'for each model decision with an order, one count per stated theme (or no_stated_theme) '
              'against the order theme (strict reading); a decision with two stated themes counts twice',
    'theme_share': 'stated_mention_share: share of model decisions whose text mentions the theme '
                   '(can sum above 1); order_theme_share: share whose order has that theme (sums to 1)',
    'follow_through': 'shown: model decision windows where the order was allowed and had at least one '
                      'listed target (targetless orders count when allowed); chosen; '
                      'chosen_listed_target; completed / refused as defined in outcome. chain.* '
                      'columns come from decision_chain_audit for the orders it tracks, only when the '
                      'replay reproduces exactly under this code.',
    'shock_windows': 'before: the 3 decision rounds before the shock was visible to the seat; after: '
                     'the round it became visible and the next 2. Windows are clipped at the replay '
                     'edges (marked censored) and may overlap other shocks.',
}


def build(replays, bin_rounds=DEFAULT_BIN, use_chain_audit=True, labels=None):
    labels = labels or [None] * len(replays)
    return {'schema': SCHEMA, 'interpretation_notice': INTERPRETATION_NOTICE,
            'definitions': DEFINITIONS,
            'theme_table': {'themes': list(THEMES), 'labels': THEME_LABELS,
                            'keywords': {k: list(v) for k, v in KEYWORDS.items()},
                            'keywords_zh': {k: list(v) for k, v in KEYWORDS_ZH.items()},
                            'matching': 'NFKC, case-folded, letter runs; stem* is a prefix, '
                                        'other keywords are whole words or consecutive words; '
                                        'Chinese terms match as substrings',
                            'revisions': KEYWORD_REVISIONS,
                            'order_themes': dict(sorted(ORDER_THEMES.items())),
                            'order_also_themes': {o: list(v) for o, v in sorted(ORDER_ALSO_THEMES.items())},
                            'order_also_themes_accept': {k: ['food'] for k in BARTER_OFFER_KINDS}},
            'runs': [analyse(r, bin_rounds, use_chain_audit, label)
                     for r, label in zip(replays, labels)]}


CSV_FIELDS = ('replay_sha256', 'round', 'seat', 'control', 'model_behaviour', 'priority',
              'statement', 'text_script', 'stated_themes', 'order', 'target', 'order_theme', 'target_listed',
              'outcome', 'refusal_reason', 'refusal_kind', 'agreement', 'agreement_broad', 'farm', 'wood', 'effort',
              'attempts', 'chain_start_status', 'chain_terminal_status')


def _cell(v):
    v = '' if v is None else str(v)
    return "'" + v if v[:1] in ('=', '+', '-', '@') else v


def write_csv(report, out):
    w = csv.DictWriter(out, fieldnames=CSV_FIELDS, extrasaction='ignore')
    w.writeheader()
    for run in report['runs']:
        for r in run['rows']:
            chain = r.get('chain') or {}
            w.writerow({k: _cell(v) for k, v in {
                **r, 'replay_sha256': run['replay_sha256'],
                'stated_themes': ';'.join(r['stated_themes']),
                'chain_start_status': chain.get('start_status'),
                'chain_terminal_status': chain.get('terminal_status')}.items()})


def load_replay(path):
    """One replay JSON (optionally gzipped), or a private-exact chunked archive folder.

    Chunked archives are checked chunk by chunk and against their canonical digest
    by replay_archive.verify. Public map-only archives carry no decisions.
    """
    path = Path(path)
    if path.is_dir():
        import replay_archive
        if replay_archive.manifest(path).get('classification') != 'private-exact':
            raise ValueError('Public map-only archives have no decisions to report')
        return replay_archive.verify(path)
    raw = path.read_bytes()
    if raw[:2] == b'\x1f\x8b':
        raw = gzip.decompress(raw)
    return json.loads(raw)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    p.add_argument('replays', type=Path, nargs='+')
    p.add_argument('--json', type=Path, required=True, help='new JSON report path (never overwritten)')
    p.add_argument('--csv', type=Path, help='new per-round CSV path (never overwritten)')
    p.add_argument('--bin', type=int, default=DEFAULT_BIN, help='rounds per theme-share bin')
    p.add_argument('--no-chain-audit', action='store_true',
                   help='skip exact reproduction and the decision_chain_audit join')
    a = p.parse_args(argv)
    if a.bin < 1:
        p.error('--bin must be at least 1')
    report = build([load_replay(x) for x in a.replays], a.bin, not a.no_chain_audit,
                   [x.name for x in a.replays])
    with a.json.open('x') as f:
        json.dump(report, f, indent=1, sort_keys=True, ensure_ascii=True)
        f.write('\n')
    if a.csv:
        with a.csv.open('x', newline='') as f:
            write_csv(report, f)
    for run in report['runs']:
        sv = run['says_vs_does']['all']
        print(run['replay_sha256'], run['committed_rounds'], 'rounds',
              sum(s['model_decisions'] for s in run['seats'].values()), 'model decisions',
              'agreement strict', sv['agreement_rate'], 'broad', sv['agreement_rate_broad'],
              'reproduction', run['verification']['reproduction'])


if __name__ == '__main__':
    main()
