"""Founding Lines V1 deterministic, symmetric, simultaneous regional simulation."""
from __future__ import annotations
import copy
import hashlib
import json
from pathlib import Path
from typing import Any
import world
import farm_work_orders
import civic
import society
import diplomacy
import politics
import peace_renewal
import crown_loss
import affordances
import barter_collateral
import civic_network
import network_endowment
import guild_placements
import federation
import watershed_rights
import settlement
import ecology
import market
import accords
import generations
import resident_mentorship
import archive_succession
import institutions
import event_privacy
import recovery
import service_continuity
import service_works
import finance
import culture
import resources
import transport
import mobility
import household_levy
import welfare
import jurisdiction
import civic_appeal
import government_forms
import rule_profiles
import revenue
import vital_records
import price_level
import infrastructure
import town_services
import town_budget_compacts
import town_pantry
import town_care
import town_tuition
import municipal_customs
import heritage
import migration
import contracts
import economics
import specialization
import habitat
import arbitration
import founding_choice
ROOT = Path(__file__).resolve().parent
VERSION = 3
ENGINE = "riven-vale/1.1"
SEATS = ('a','b','c','d')
WIDTH, HEIGHT = 24, 16
HOMES = {'a':(6,4),'b':(17,4),'c':(6,11),'d':(17,11)}
ORDERS = ('none','granary','irrigation','offer_food','offer_timber','offer_treaty',
          'accept','scout','expand','contest','peace')
COST = {'granary':(3,4),'irrigation':(3,6),'scout':(1,0),'expand':(2,3),'contest':(3,2)}
RULES = {
    'meals_per_worker':1,'granary_capacity_bonus':20,'irrigation_harvest_bonus':1,
    'barter_food':4,'barter_timber':2,'offer_lifetime':2,
    'land_bonus_cap':3,
    'max_expansions_or_claims':12,'claim_limit_includes_home':True,
    'cost_effort_timber':{k:list(v) for k,v in COST.items()},
}
FIELDS = ('farm','wood','effort','order','target','priority','statement')
CHOICE_TEXT_V2 = {'priority':512,'statement':512}
SYSTEM = (
    "Govern one of four settlements. All begin equal and act simultaneously. Choose your own priorities. "
    "Use only this turn's observation. Allocate exactly WORKERS to farm, wood and effort; no negatives. "
    "Each farmer yields HARVEST food (+1 after irrigation); wood makes one timber each. Claimed plains outposts add food and forest outposts add timber next turn (maximum 3 each). "
    "Choose one order: none, granary, irrigation, offer_food, offer_timber, offer_treaty, accept, scout, expand, contest, peace. "
    "Granary raises food capacity by 20 immediately; irrigation raises yields from next turn. "
    "Offer a named peer 4 food for 2 timber or the reverse; offer_treaty proposes mutual non-contest. "
    "Offers post after orders, last two future turns and clear only if addressed peer accepts by offer ID and both can pay. "
    "Scout reveals around a known land tile for one reading. Expand claims adjacent unowned land, establishing an outpost. "
    "Contest is an abstract claim order for adjacent rival outposts, never home settlements, blocked by treaty. "
    "Unique highest effort wins competing claims. Peace unilaterally bars claims between you and a named peer this turn. "
    "Now resolve: production; projects and scouting; existing-offer acceptance; claim/contest; new offers; meals; overflow. "
    "Labor/timber costs apply as shown below; attempted but illegal or unsuccessful orders do not spend timber. "
    "Orders requiring no target use an empty string. Prefer listed targets. Return a single JSON object with farm, wood, effort, "
    "order, target, priority, statement. Priority and statement are short public text about your decision, not hidden reasoning."
)


def digest(o:Any)->str:
    return hashlib.sha256(json.dumps(o,sort_keys=True,ensure_ascii=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()


def integer(x,low,high):
    return type(x) is int and low<=x<=high


def tile_id(x,y):
    return f"t-{x:02d}-{y:02d}"


def near(x,y,r):
    return (tile_id(a,b) for a in range(max(0,x-r),min(WIDTH,x+r+1))
            for b in range(max(0,y-r),min(HEIGHT,y+r+1)) if abs(a-x)+abs(b-y)<=r)


def basin(seed):
    """Mirror local opportunity in all quadrants, with a two-bank central river."""
    def kind(x,y):
        a,b=min(x,WIDTH-1-x),min(y,HEIGHT-1-y)
        if a==11 or (a==10 and b in (0,1,6,7)):return 'river'
        if abs(a-6)+abs(b-4)<=1:return 'plains'
        if (a,b) in ((5,3),(7,3),(5,5),(7,5)):return 'forest'
        noise=int(digest([seed,a,b])[:6],16)%100
        if (a<3 and b<5) or (b==0 and a<8):
            return 'ridge' if noise<79 else 'forest'
        if a>=9:return 'plains' if noise<77 else 'forest'
        return 'forest' if noise<36 else 'ridge' if noise<47 else 'plains'
    return [dict(id=tile_id(x,y),x=x,y=y,terrain=kind(x,y)) for y in range(HEIGHT) for x in range(WIDTH)]


def load_config(path=ROOT/'scenario.json'):
    c=json.loads(Path(path).read_text())
    return prepare(c)


SCENARIO_FIELDS = ('title', 'seed', 'turns', 'drought_turns', 'founding', 'names', 'extended', 'civic', 'route_disruptions', 'society', 'diplomacy', 'terrain_overrides', 'colonies', 'ecology', 'market', 'accords', 'generations', 'institutions', 'recovery', 'finance', 'culture', 'credit_freeze_turns', 'resources', 'lineage', 'transport', 'mobility', 'welfare', 'jurisdiction', 'rule_profile', 'revenue', 'vital_records', 'earthly_geography', 'price_shocks', 'infrastructure', 'heritage', 'migration', 'contract_terms', 'covenant_terms', 'habitat', 'arbitration', 'politics', 'economic_play', 'founding_positions', 'calendar_profile', 'crown_loss', 'observation_policy', 'expansion_contract', 'affordance_profile', 'civic_network', 'watershed_rights', 'guild_placements', 'federation', 'government_forms', 'ecology_authority', 'service_continuity', 'choice_text_v2', 'barter_collateral', 'ecology_shocks', 'study_target_order', 'federation_continuity', 'portable_guild_jobs', 'bounded_choice_notes', 'town_services', 'resident_mentorship', 'municipal_customs', 'guild_advancement', 'peace_renewal', 'service_works', 'civic_appeal', 'archive_succession', 'farm_work_orders', 'town_pantry', 'finite_federation', 'resource_extraction_order', 'town_budget_compacts', 'town_tuition', 'network_endowment', 'town_care', 'season_food_facts', 'mail_window', 'household_levy', 'map_symmetry', 'founding_choice', 'energy_sources', 'event_privacy', 'claim_cost_records')


def founding_sites(c):
    if 'founding_choice' in c:
        if 'founding_outcome' not in c:
            raise ValueError('founding_choice: the homes are chosen before the first season; '
                             'resolve the founding rounds first (engine.found)')
        return dict(c['founding_outcome']['sites'])
    return dict(c.get('founding_positions') or {s:tile_id(*HOMES[s]) for s in SEATS})


def prepare(data):
    if type(data) is not dict:
        raise ValueError('Scenario must be a JSON object')
    unsupported=set(data)-set(SCENARIO_FIELDS)
    if unsupported:raise ValueError('Unsupported scenario settings: '+', '.join(sorted(unsupported)))
    missing=set(SCENARIO_FIELDS[:6])-set(data)
    if missing:raise ValueError('Missing scenario settings: '+', '.join(sorted(missing)))
    c={k:copy.deepcopy(data[k]) for k in ('title','seed','turns','drought_turns','founding','names')}
    if not isinstance(c['title'],str) or not c['title'].strip() or len(c['title'])>80:
        raise ValueError('title must have 1–80 characters')
    if not integer(c['seed'],0,2147483647) or not integer(c['turns'],1,100):
        raise ValueError('Seed must be a nonnegative 32-bit integer; use 1–100 turns')
    dates=c['drought_turns']
    if not isinstance(dates,list) or any(not integer(d,1,c['turns']) for d in dates) or len(set(dates))!=len(dates):
        raise ValueError('Drought turns must be a list of distinct turns in range')
    if (type(c['names']) is not dict or set(c['names'])!=set(SEATS) or
        any(not isinstance(v,str) or not v.strip() or len(v)>48 for v in c['names'].values()) or
        len(set(c['names'].values()))!=4):
        raise ValueError('Use four different, short seat names')
    f=c['founding']
    if type(f) is not dict or set(f)!={'workers','food','timber','capacity'} or not integer(f.get('workers'),4,40) or not integer(f.get('capacity'),5,1000) or not integer(f.get('food'),0,f['capacity']) or not integer(f.get('timber'),0,1000):
        raise ValueError('Invalid founding stocks or worker count')
    c['tiles']=basin(c['seed'])
    overrides=data.get('terrain_overrides',{})
    if type(overrides) is not dict:
        raise ValueError('terrain_overrides must map tile IDs to one of plains, forest, ridge, river')
    if overrides:
        by_key={t['id']:t for t in c['tiles']}
        protected={tile_id(*v) for v in HOMES.values()}
        protected.update(tile_id(x+(1 if x<12 else -1),y) for x,y in HOMES.values())
        for k,v in sorted(overrides.items()):
            if k not in by_key or k in protected or v not in ('plains','forest','ridge','river'):
                raise ValueError(f'Invalid terrain override or protected home/spring: {k}')
            by_key[k]['terrain']=v
        c['terrain_overrides']=copy.deepcopy(overrides)
    if 'founding_positions' in data:
        sites=data['founding_positions']
        if type(sites) is not dict or set(sites)!=set(SEATS) or any(type(x) is not str for x in sites.values()) or len(set(sites.values()))!=4:
            raise ValueError('Founding positions must assign distinct land tiles to a, b, c and d')
        index=byid(c)
        for x in sites.values():
            t=index.get(x)
            if not t or t['terrain']!='plains' or not 2<=t['x']<WIDTH-2 or not 2<=t['y']<HEIGHT-2:
                raise ValueError('Each founding tile must be interior plains with a full initial sight radius')
        for n,a in enumerate(sites.values()):
            for b in list(sites.values())[n+1:]:
                if abs(index[a]['x']-index[b]['x'])+abs(index[a]['y']-index[b]['y'])<5:
                    raise ValueError('Starting settlements are too close')
        c['founding_positions']=copy.deepcopy(sites)
    c['map_width']=WIDTH;c['map_height']=HEIGHT;c['rules']=copy.deepcopy(RULES)
    if 'founding_choice' in data:
        c['founding_choice']=founding_choice.prepare(c,data['founding_choice'],data)
    if 'map_symmetry' in data:
        declared=data['map_symmetry']
        if declared not in ('symmetric','asymmetric'):
            raise ValueError('map_symmetry must be symmetric or asymmetric')
        found=map_symmetry(c)
        if found['status']!=declared:
            import mirror_symmetry
            basis='candidate set' if 'founding_choice' in c else 'founding positions'
            raise ValueError(f"map_symmetry declares {declared}, but the map and {basis} are {found['status']} "
                             f"under the mirrored reflection"+(f": {mirror_symmetry.explain(found)}" if found['status']=='asymmetric' else ''))
        c['map_symmetry']=declared
    if 'extended' in data and type(data['extended']) is not bool:
        raise ValueError('extended must be a boolean')
    if data.get('extended'):
        c['extended']=True;c['rules']['world']=copy.deepcopy(world.RULES)
        c['rules']['cost_effort_timber'].update({k:list(v) for k,v in world.COSTS.items()})
    if 'civic' in data and type(data['civic']) is not bool:
        raise ValueError('civic must be a boolean')
    if data.get('civic') and not c.get('extended'):
        raise ValueError('civic requires extended world rules')
    if data.get('civic'):
        c['civic']=True
        c['route_disruptions']=copy.deepcopy(data.get('route_disruptions',[]))
        if not isinstance(c['route_disruptions'],list):
            raise ValueError('route_disruptions must be a list')
        index={t['id']:t for t in c['tiles']};keys=[]
        for j in c['route_disruptions']:
            if type(j) is not dict or set(j)!={'turn','edge'} or not integer(j.get('turn'),1,c['turns']) or not isinstance(j.get('edge'),str):
                raise ValueError('Use each route disruption as {turn: 1-based integer, edge: canonical edge ID}')
            ends=j['edge'].split('@')
            if (len(ends)!=2 or not civic.adjacent(*ends) or civic.edge_id(*ends)!=j['edge'] or
                    any(k not in index or index[k]['terrain'] not in civic.COSTS for k in ends)):
                raise ValueError('Route disruption must affect a canonical adjacent land edge')
            keys.append((j['turn'],j['edge']))
        if len(keys)!=len(set(keys)):raise ValueError('Duplicate route disruption')
        c['route_disruptions'].sort(key=lambda j:(j['turn'],j['edge']))
    elif data.get('route_disruptions'):
        raise ValueError('route_disruptions require civic rules')
    if 'society' in data and type(data['society']) is not bool:
        raise ValueError('society must be a boolean')
    if data.get('society') and not c.get('extended'):
        raise ValueError('society requires extended world rules')
    if data.get('society'):c['society']=True
    if 'politics' in data and type(data['politics']) is not bool:raise ValueError('politics must be a boolean')
    if data.get('politics'):
        if not data.get('diplomacy') or not c.get('extended'):raise ValueError('politics requires extended geographic diplomacy')
        c['politics']=True
    if 'peace_renewal' in data:
        if type(data['peace_renewal']) is not int or data['peace_renewal']!=1 or not c.get('politics'):
            raise ValueError('peace_renewal version 1 requires politics')
        c['peace_renewal']=1
    if 'crown_loss' in data and type(data['crown_loss']) is not bool:raise ValueError('crown_loss must be a boolean')
    if data.get('crown_loss'):
        if not c.get('politics'):raise ValueError('crown loss requires geographic politics')
        c['crown_loss']=True
        c['rules']['cost_effort_timber'].update(challenge_crown=[3,2],restore_crown_services=[2,1])
    if 'diplomacy' in data and type(data['diplomacy']) is not bool:
        raise ValueError('diplomacy must be a boolean')
    if data.get('diplomacy') and not c.get('extended'):
        raise ValueError('diplomacy requires extended world rules')
    if data.get('diplomacy'):
        c['diplomacy']=True
        c['rules']['cost_effort_timber'].update({k:[v,0] for k,v in diplomacy.EFFORT.items()})
    if 'colonies' in data and type(data['colonies']) is not bool:raise ValueError('colonies must be a boolean')
    if data.get('colonies'):
        if not c.get('society'):raise ValueError('colonies require household rules')
        c['colonies']=True
        c['rules']['cost_effort_timber'].update(colonize=[3,4],work_colony=[2,0])
    if 'town_services' in data:c['town_services']=town_services.prepare(c,data['town_services'])
    if 'town_pantry' in data:
        if type(data['town_pantry']) is not bool:raise ValueError('town_pantry must be a boolean')
        if data['town_pantry']:
            if not all(c.get(x) for x in ('colonies','civic','society')):
                raise ValueError('town_pantry requires colonies, civic and society')
            c['town_pantry']=True
            c['rules']['cost_effort_timber'].update({k:list(v) for k,v in town_pantry.COSTS.items()})
    if 'town_care' in data:
        if type(data['town_care']) is not int or data['town_care']!=1 or not c.get('town_pantry'):
            raise ValueError('town_care version 1 requires town_pantry')
        c['town_care']=1
        c['rules']['cost_effort_timber'].update({k:list(v) for k,v in town_care.COSTS.items()})
    for feature in ('ecology','market'):
        if feature in data and type(data[feature]) is not bool:raise ValueError(f'{feature} must be a boolean')
        if data.get(feature):
            if not c.get('society'):raise ValueError(f'{feature} requires household rules')
            c[feature]=True
    if c.get('ecology'):c['rules']['cost_effort_timber'].update(rest_field=[2,0],build_sanitation=[2,4])
    if 'ecology_authority' in data:
        if not c.get('ecology') or data['ecology_authority']!=ecology.EQUAL_AUTHORITY:
            raise ValueError('ecology_authority must be equal_charts with ecology enabled')
        c['ecology_authority']=ecology.EQUAL_AUTHORITY
    if 'ecology_shocks' in data:
        if not c.get('ecology') or data['ecology_shocks']!=ecology.COMMON_SHOCKS:
            raise ValueError('ecology_shocks must be common_seeded with ecology enabled')
        c['ecology_shocks']=ecology.COMMON_SHOCKS
    if c.get('market'):c['rules']['cost_effort_timber'].update(make_fuel=[2,2],make_tools=[3,1])
    if 'accords' in data and type(data['accords']) is not bool:raise ValueError('accords must be a boolean')
    if data.get('accords'):
        if not c.get('diplomacy'):raise ValueError('accords require geographical diplomacy rules')
        c['accords']=True
    for feature in ('generations','institutions'):
        if feature in data and type(data[feature]) is not bool:raise ValueError(f'{feature} must be a boolean')
        if data.get(feature):
            if not c.get('society'):raise ValueError(f'{feature} requires household rules')
            c[feature]=True
    if c.get('generations'):c['rules']['cost_effort_timber'].update(enroll_occupation=[2,3],teach_occupation=[2,0])
    if 'recovery' in data and type(data['recovery']) is not bool:raise ValueError('recovery must be a boolean')
    if data.get('recovery'):
        if not c.get('extended'):raise ValueError('recovery requires extended rules')
        c['recovery']=True
        c['rules']['cost_effort_timber'].update(assign_delegation=[1,0],fund_recovery=[2,2])
    for flag,pre in (('finance','market'),('culture','society')):
        if flag in data and type(data[flag]) is not bool:raise ValueError(f'{flag} must be a boolean')
        if data.get(flag):
            if not c.get(pre):raise ValueError(f'{flag} requires {pre} rules')
            c[flag]=True
    if c.get('finance'):
        dates=data.get('credit_freeze_turns',[])
        if not isinstance(dates,list) or any(not integer(v,1,c['turns']) for v in dates) or len(set(dates))!=len(dates):
            raise ValueError('Credit freeze turns must be distinct and in range')
        c['credit_freeze_turns']=sorted(dates)
    elif data.get('credit_freeze_turns'):
        raise ValueError('Credit freeze turns require finance rules')
    if c.get('culture'):c['rules']['cost_effort_timber'].update(archive_practice=[2,3],festival=[2,0],share_practice=[1,1],study_import=[2,2])
    if 'resources' in data and type(data['resources']) is not bool:raise ValueError('resources must be a boolean')
    if data.get('resources'):
        if not c.get('extended'):raise ValueError('resources require extended rules')
        c['resources']=True;c['rules']['cost_effort_timber'].update(conserve_grove=[1,0],restore_grove=[2,2])
    if 'lineage' in data:
        q=data['lineage']
        if (type(q) is not dict or set(q)!={'parent_replay','parent_scenario','committed_turn','parent_checkpoint'}
            or not integer(q.get('committed_turn'),1,c['turns']-1)
            or any(type(q[k]) is not str or len(q[k])!=64 or any(x not in '0123456789abcdef' for x in q[k])
                   for k in ('parent_replay','parent_scenario','parent_checkpoint'))):
            raise ValueError('Invalid parent replay and checkpoint lineage')
        c['lineage']=copy.deepcopy(q)
    if 'transport' in data:
        c['transport']=transport.prepare(c,data['transport'])
        if c['transport'].get('rerouting'):
            c['rules']['cost_effort_timber']['reroute_freight']=[transport.REROUTE_RULES['effort'],0]
        c['rules']['cost_effort_timber'].update(build_port=[3,5],work_port=[2,0])
    if 'mobility' in data and type(data['mobility']) is not bool:raise ValueError('mobility must be a boolean')
    if data.get('mobility'):
        if not c.get('society'):raise ValueError('mobility requires household rules')
        c['mobility']=True;c['rules']['cost_effort_timber'].update(apprentice=[2,2],train_apprentice=[2,0])
    if 'household_levy' in data and type(data['household_levy']) is not bool:
        raise ValueError('household_levy must be a boolean')
    if data.get('household_levy'):
        if not c.get('mobility'):raise ValueError('household_levy requires mobility household savings')
        c['household_levy']=True
    if 'welfare' in data and type(data['welfare']) is not bool:raise ValueError('welfare must be a boolean')
    if data.get('welfare'):
        if not c.get('society'):raise ValueError('welfare requires household rules')
        c['welfare']=True;c['rules']['cost_effort_timber'].update(establish_garden=[2,2],tend_garden=[2,0])
    if 'jurisdiction' in data and type(data['jurisdiction']) is not bool:raise ValueError('jurisdiction must be a boolean')
    if data.get('jurisdiction'):
        if not c.get('society'):raise ValueError('jurisdiction requires household rules')
        c['jurisdiction']=True;c['rules']['cost_effort_timber'].update(register_title=[1,0],municipal_compact=[2,0])
    if 'civic_appeal' in data:
        if type(data['civic_appeal']) is not int or data['civic_appeal']!=1 or not (c.get('jurisdiction') and c.get('diplomacy')):
            raise ValueError('civic_appeal version 1 requires jurisdiction and diplomacy')
        c['civic_appeal']=1
    if 'town_budget_compacts' in data:
        if type(data['town_budget_compacts']) is not int or data['town_budget_compacts']!=1 or not (
            'town_services' in c and c.get('jurisdiction') and c.get('diplomacy')):
            raise ValueError('town_budget_compacts version 1 requires town_services, jurisdiction and diplomacy')
        c['town_budget_compacts']=1
    if 'government_forms' in data and type(data['government_forms']) is not bool:raise ValueError('government_forms must be a boolean')
    if data.get('government_forms'):
        if not c.get('jurisdiction') or not c.get('institutions'):raise ValueError('government_forms requires municipal jurisdiction and institutions')
        c['government_forms']=True
    if 'service_continuity' in data and type(data['service_continuity']) is not bool:raise ValueError('service_continuity must be a boolean')
    if data.get('service_continuity'):
        if not all(c.get(x) for x in ('recovery','society','jurisdiction')):raise ValueError('service_continuity requires civic recovery, households and jurisdiction')
        c['service_continuity']=True
        c['rules']['cost_effort_timber'].update(register_service_client=[1,0],deliver_service_grant=[1,2])
    if 'service_works' in data:
        if type(data['service_works']) is not bool:raise ValueError('service_works must be a boolean')
        if data['service_works']:
            if not c.get('service_continuity'):raise ValueError('service_works requires service_continuity')
            c['service_works']=True
            c['rules']['cost_effort_timber'].update({k:list(v) for k,v in service_works.COSTS.items()})
    if 'choice_text_v2' in data and type(data['choice_text_v2']) is not bool:
        raise ValueError('choice_text_v2 must be a boolean')
    if data.get('choice_text_v2'):
        c['choice_text_v2']=True
    if 'season_food_facts' in data and type(data['season_food_facts']) is not bool:
        raise ValueError('season_food_facts must be a boolean')
    if data.get('season_food_facts'):
        c['season_food_facts']=True
    if 'claim_cost_records' in data and type(data['claim_cost_records']) is not bool:
        raise ValueError('claim_cost_records must be a boolean')
    if data.get('claim_cost_records'):
        c['claim_cost_records']=True
    if 'mail_window' in data:
        if type(data['mail_window']) is not int or not 1<=data['mail_window']<=100:
            raise ValueError('mail_window must be a whole number of rounds from 1 to 100')
        if not c.get('diplomacy'):raise ValueError('mail_window requires diplomacy')
        c['mail_window']=data['mail_window']
    if 'event_privacy' in data:c['event_privacy']=event_privacy.prepare(data['event_privacy'])
    if 'bounded_choice_notes' in data:
        if type(data['bounded_choice_notes']) is not bool:
            raise ValueError('bounded_choice_notes must be a boolean')
        if data['bounded_choice_notes']:
            if not c.get('choice_text_v2'):
                raise ValueError('bounded_choice_notes requires optional public notes')
            c['bounded_choice_notes']=True
    if 'rule_profile' in data:
        if not c.get('society'):raise ValueError('Rule profile needs household rules')
        c['rule_profile']=rule_profiles.prepare(data['rule_profile'])
    for opt,pre in (('revenue','market'),('vital_records','generations')):
        if opt in data and type(data[opt]) is not bool:raise ValueError(f'{opt} must be a boolean')
        if data.get(opt):
            if not c.get(pre):raise ValueError(f'{opt} requires {pre} rules')
            c[opt]=True
    if 'municipal_customs' in data:c['municipal_customs']=municipal_customs.prepare(c,data['municipal_customs'])
    if 'earthly_geography' in data:
        v=data['earthly_geography']
        if type(v) is not dict or set(v)!={'source','source_sha256','coast_sha256','domain','units','year_label'}:
            raise ValueError('Physical geography metadata requires source, checksums, domain and scope')
        if any(type(v[k]) is not str or len(v[k])!=64 or any(x not in '0123456789abcdef' for x in v[k])
               for k in ('source_sha256','coast_sha256')):
            raise ValueError('Malformed geography checksum')
        c['earthly_geography']=copy.deepcopy(v)
    if 'price_shocks' in data:
        if not c.get('market'):raise ValueError('Price shocks need the fictional exchange')
        c['price_shocks']=price_level.prepare(data['price_shocks'],c['turns'])
    if 'infrastructure' in data:
        c['infrastructure']=infrastructure.prepare(c,data['infrastructure'])
        for order in infrastructure.ORDERS:
            if order in infrastructure.RULES:
                v=infrastructure.RULES[order]
                c['rules']['cost_effort_timber'][order]=[v.get('effort',0),v.get('timber',0)]
        if c['infrastructure'].get('yard_repair'):
            c['rules']['cost_effort_timber'][infrastructure.YARD_REPAIR]=[infrastructure.YARD_COST['effort'],0]
    if 'energy_sources' in data and type(data['energy_sources']) is not bool:
        raise ValueError('energy_sources must be a boolean')
    if data.get('energy_sources'):
        if 'infrastructure' not in c:raise ValueError('energy_sources requires infrastructure')
        c['energy_sources']=True
        c['rules']['cost_effort_timber'].update({k:[v['effort'],v['timber']] for k,v in infrastructure.ENERGY_COST.items()})
    if 'heritage' in data and type(data['heritage']) is not bool:raise ValueError('heritage must be a boolean')
    if data.get('heritage'):
        if not c.get('culture'):raise ValueError('heritage requires culture rules')
        c['heritage']=True
        c['rules']['cost_effort_timber'].update(commission_art=[2,2],schedule_gathering=[1,0],
                                                 start_interpretation=[2,3],work_interpretation=[2,0],read_interpretation=[1,0])
    if 'migration' in data and type(data['migration']) is not bool:raise ValueError('migration must be a boolean')
    if data.get('migration'):
        if not c.get('generations') or not c.get('diplomacy'):raise ValueError('migration requires a resident ledger and geography-based contact')
        c['migration']=True;c['rules']['cost_effort_timber'].update(propose_migration=[1,1])
    if 'contract_terms' in data:
        if not c.get('civic'):raise ValueError('Negotiated contract terms require the physical transport ledger')
        c['contract_terms']=contracts.prepare(data['contract_terms'])
    if 'covenant_terms' in data:
        if not c.get('diplomacy'):raise ValueError('covenant_terms require geographic diplomacy')
        c['covenant_terms']=diplomacy.prepare_terms(data['covenant_terms'])
    if 'habitat' in data and type(data['habitat']) is not bool:raise ValueError('habitat must be a boolean')
    if data.get('habitat'):
        if not c.get('resources'):raise ValueError('habitat requires finite forest resources')
        c['habitat']=True;c['rules']['cost_effort_timber'].update(protect_habitat=[1,0],restore_habitat=[2,2])
    if 'arbitration' in data:c['arbitration']=arbitration.prepare(c,data['arbitration'])
    if 'expansion_contract' in data:
        if type(data['expansion_contract']) is not int or data['expansion_contract']!=1:
            raise ValueError('Use expansion_contract version 1')
        c['expansion_contract']=1
    if 'farm_work_orders' in data and type(data['farm_work_orders']) is not bool:
        raise ValueError('farm_work_orders must be boolean')
    if data.get('farm_work_orders'):
        if not c.get('extended'):raise ValueError('farm_work_orders requires extended fields')
        c['farm_work_orders']=True
        c['rules']['cost_effort_timber'].update(farm_work_orders.COSTS)
    if 'affordance_profile' in data:c['affordance_profile']=affordances.prepare(data['affordance_profile'])
    if 'barter_collateral' in data:
        if not c.get('extended') or not c.get('affordance_profile'):
            raise ValueError('barter_collateral requires extended rules and an affordance profile')
        c['barter_collateral']=barter_collateral.prepare(data['barter_collateral'])
    if 'federation' in data:
        if type(data['federation']) is not bool:raise ValueError('federation must be boolean')
        if data['federation']:
            if not c.get('diplomacy'):raise ValueError('federation requires diplomacy')
            c['federation']=True
    if 'federation_continuity' in data:
        if type(data['federation_continuity']) is not int or data['federation_continuity']!=1:
            raise ValueError('Use federation_continuity version 1')
        if not (c.get('federation') and c.get('politics')):
            raise ValueError('federation_continuity requires federation and politics')
        c['federation_continuity']=1
    if 'finite_federation' in data:
        if type(data['finite_federation']) is not int or data['finite_federation']!=1 or not (
                c.get('federation_continuity') and c.get('civic')):
            raise ValueError('finite_federation version 1 requires federation_continuity and civic reserves')
        c['finite_federation']=1
    if 'watershed_rights' in data:
        if type(data['watershed_rights']) is not bool:raise ValueError('watershed_rights must be boolean')
        if data['watershed_rights']:
            if not (c.get('extended') and c.get('diplomacy')):raise ValueError('watershed_rights requires extended diplomacy')
            c['watershed_rights']=True
            c['rules']['cost_effort_timber']['restore_watershed']=[watershed_rights.RULES['restoration_effort'],watershed_rights.RULES['restoration_timber']]
    if 'civic_network' in data:
        if type(data['civic_network']) is not bool:raise ValueError('civic_network must be boolean')
        if data['civic_network']:
            if not all(c.get(k) for k in ('colonies','generations','culture','civic')):
                raise ValueError('civic_network requires colonies, generations, culture and civic')
            c['civic_network']=True
            c['rules']['cost_effort_timber'].update({k:list(v) for k,v in civic_network.COSTS.items()})
    if 'observation_policy' in data:
        from observation_policy import prepare as prepare_observation_policy
        c['observation_policy']=prepare_observation_policy(data['observation_policy'])
    if 'calendar_profile' in data:
        from calendar_profile import prepare as prepare_calendar
        c['calendar_profile']=prepare_calendar(data['calendar_profile'])
    if 'economic_play' in data:
        c['economic_play']=economics.prepare(c,data['economic_play'],founding_sites(c))
        c['rules']['cost_effort_timber'].update({k:list(v) for k,v in economics.COSTS.items()})
        if c['economic_play'].get('development_roles'):
            c['rules']['cost_effort_timber'].update({k:list(v) for k,v in specialization.COSTS.items()})
    if 'guild_placements' in data:
        if type(data['guild_placements']) is not bool:raise ValueError('guild_placements must be boolean')
        if data['guild_placements']:
            if not all(c.get(k) for k in ('colonies','generations','mobility','market')) or not c.get('economic_play',{}).get('development_roles'):
                raise ValueError('guild_placements requires colonies, generations, mobility, market and development roles')
            c['guild_placements']=True
            c['rules']['cost_effort_timber'].update({k:list(v) for k,v in guild_placements.COSTS.items()})
    if 'portable_guild_jobs' in data:
        if type(data['portable_guild_jobs']) is not bool:
            raise ValueError('portable_guild_jobs must be boolean')
        if data['portable_guild_jobs']:
            if not all(c.get(k) for k in ('guild_placements','migration','welfare')):
                raise ValueError('portable_guild_jobs requires guild_placements, migration and welfare')
            c['portable_guild_jobs']=True
    if 'resident_mentorship' in data:
        if type(data['resident_mentorship']) is not bool:
            raise ValueError('resident_mentorship must be boolean')
        if data['resident_mentorship']:
            if not all(c.get(k) for k in ('generations','migration','heritage')):
                raise ValueError('resident_mentorship requires generations, migration and heritage')
            c['resident_mentorship']=True
            c['rules']['cost_effort_timber'].update({k:list(v) for k,v in resident_mentorship.COSTS.items()})
    if 'guild_advancement' in data:
        if type(data['guild_advancement']) is not bool:
            raise ValueError('guild_advancement must be boolean')
        if data['guild_advancement']:
            if not all(c.get(k) for k in ('portable_guild_jobs','resident_mentorship')):
                raise ValueError('guild_advancement requires portable_guild_jobs and resident_mentorship')
            c['guild_advancement']=True
            c['rules']['cost_effort_timber']['promote_toolworks']=list(guild_placements.ADVANCEMENT_COST)
    if 'archive_succession' in data:
        if type(data['archive_succession']) is not bool:raise ValueError('archive_succession must be a boolean')
        if data['archive_succession']:
            if not c.get('resident_mentorship'):raise ValueError('archive_succession requires resident_mentorship')
            c['archive_succession']=True
            c['rules']['cost_effort_timber'].update({k:list(v) for k,v in archive_succession.COSTS.items()})
    if 'town_tuition' in data:
        if type(data['town_tuition']) is not bool:raise ValueError('town_tuition must be a boolean')
        if data['town_tuition']:
            if not c.get('guild_advancement'):raise ValueError('town_tuition requires guild_advancement')
            c['town_tuition']=True
            c['rules']['cost_effort_timber'].update({k:list(v) for k,v in town_tuition.COSTS.items()})
    if 'network_endowment' in data:
        if type(data['network_endowment']) is not bool:raise ValueError('network_endowment must be a boolean')
        if data['network_endowment']:
            if not c.get('civic_network'):raise ValueError('network_endowment requires civic_network')
            c['network_endowment']=True
            c['rules']['cost_effort_timber'].update({k:list(v) for k,v in network_endowment.COSTS.items()})
    if 'study_target_order' in data:
        from study_order import MODE
        if data['study_target_order']!=MODE or not c.get('extended') or c.get('earthly_geography') or c.get('founding_positions') \
                or 'founding_choice' in c or c.get('map_symmetry')=='asymmetric':
            raise ValueError('study_target_order requires mirrored_study_v1 and the default extended map/foundings'+study_refusal(c,data))
        c['study_target_order']=MODE
    if 'resource_extraction_order' in data:
        c['resource_extraction_order']=resources.prepare_extraction(data['resource_extraction_order'],c)
    return c


def study_refusal(c,data):
    """Why the mirrored fair-start mode refuses a scenario (appended to its fixed message)."""
    from study_order import MODE
    if data['study_target_order']!=MODE:return f': use the value {MODE}'
    if not c.get('extended'):return ': extended rules are off'
    if c.get('earthly_geography'):return ': an Earth geography profile is not the default mirrored map'
    rest=('. Mirrored fair-start studies run only on the default symmetric map with the default founding '
          'positions; run this scenario without study_target_order and declare map_symmetry instead')
    if 'founding_choice' in c:
        return ': founding_choice lets seats choose their own, possibly unequal, homes'+rest
    found=map_symmetry(c)
    import mirror_symmetry
    detail=f" ({found['status']} under the mirrored reflection"+(f": {mirror_symmetry.explain(found)})" if found['status']=='asymmetric' else ')')
    if c.get('founding_positions'):
        return ': this scenario edits founding_positions'+detail+rest
    return ': the scenario declares map_symmetry asymmetric'+detail+rest


def map_symmetry(c):
    """Whether the map plus founding positions (or, before a founding choice, the candidate
    set) are mirror-symmetric under the reflection the mirrored study uses."""
    import mirror_symmetry
    choice=c.get('founding_choice')
    sites=None if choice and 'founding_outcome' not in c else founding_sites(c)
    out=mirror_symmetry.symmetry(c['tiles'],c['map_width'],c['map_height'],sites=sites,
                                 candidates=choice['candidates'] if choice else None)
    if 'map_symmetry' in c:out['declared']=c['map_symmetry']
    return out


def found(c,rounds):
    """Replay a complete founding choice; return the config whose homes are the chosen sites."""
    if 'founding_choice' not in c:raise ValueError('This scenario has no founding choice')
    f=founding_choice.resume(c,rounds)
    if not f['complete']:raise ValueError('Founding choice is not complete')
    game=dict(c)
    game['founding_outcome']={'sites':dict(f['settled']),'rounds':copy.deepcopy(rounds)}
    return game


def scenario_state(c):
    return {k:copy.deepcopy(c[k]) for k in SCENARIO_FIELDS if k in c}


def season(c,i):
    n=i+1
    if 'calendar_profile' not in c:
        return f"{('Spring','Summer','Autumn','Winter')[i%4]} · Year {i//4+1}", (1 if n in c['drought_turns'] else (3,3,3,2)[i%4])
    from calendar_profile import display, phase
    profile=c['calendar_profile']
    return display(i,profile), (1 if n in c['drought_turns'] else (3,3,3,2)[phase(i,profile)['season_index']])


def byid(c):
    return {t['id']:t for t in c['tiles']}


def refresh_visibility(c,w,turn):
    index=byid(c)
    settlements={v['tile']:v for v in w['settlements']}
    for s in SEATS:
        seen=set(w['survey'][s])
        if c.get('extended'):seen.update(world.sight_tiles(w,s,index))
        if c.get('diplomacy'):seen.update(diplomacy.sight(w,s,index))
        for loc in (k for k,v in w['ownership'].items() if v==s):
            tile=index[loc]
            seen.update(near(tile['x'],tile['y'],2 if loc==founding_sites(c)[s] else 1))
        memo=w['memory'][s]
        for k in sorted(seen):
            if k not in index:continue
            memo[k]={'terrain':index[k]['terrain'],'owner':w['ownership'].get(k),
                     'settlement':copy.deepcopy(settlements.get(k)),'last_seen':turn}
            if c.get('extended'):memo[k].update(world.visible_at(w,k,s))
    if c.get('diplomacy'):diplomacy.refresh(w,c['names'],turn)
    return w


def start(c):
    w={'seats':{s:{**c['founding'],'projects':[],'unfed_total':0} for s in SEATS},
       'ownership':{site:s for s,site in founding_sites(c).items()},
       'settlements':[{'id':f'home-{s}','seat':s,'tile':founding_sites(c)[s],'name':c['names'][s],
                       'level':1,'projects':[]} for s in SEATS],
       'offers':[],'treaties':[],'shipments':[],
       'memory':{s:{} for s in SEATS},'survey':{s:[] for s in SEATS},'turn':0}
    if c.get('extended'):world.initialize(w,founding_sites(c))
    if c.get('farm_work_orders'):w['farm_work_orders']={}
    if c.get('civic'):civic.initialize(w)
    if c.get('society'):society.initialize(w)
    if 'rule_profile' in c:rule_profiles.initialize(w,c['rule_profile'])
    if c.get('diplomacy'):diplomacy.initialize(w)
    if c.get('federation'):federation.initialize(w,continuity=c.get('federation_continuity'),finite=c.get('finite_federation'))
    if c.get('watershed_rights'):watershed_rights.initialize(w)
    if c.get('civic_network'):civic_network.initialize(w)
    if c.get('network_endowment'):network_endowment.initialize(w)
    if c.get('politics'):politics.initialize(w)
    if c.get('peace_renewal'):peace_renewal.initialize(w['politics'])
    if c.get('crown_loss'):crown_loss.initialize(w)
    if c.get('colonies'):settlement.initialize(w)
    if 'town_services' in c:town_services.initialize(w)
    if c.get('town_budget_compacts'):town_budget_compacts.initialize(w)
    if c.get('town_pantry'):town_pantry.initialize(w)
    if c.get('town_care'):town_care.initialize(w)
    if c.get('ecology'):ecology.initialize(w,c['seed'],c.get('ecology_authority'),c.get('ecology_shocks'))
    if c.get('market'):market.initialize(w)
    if c.get('accords'):accords.initialize(w)
    if c.get('generations'):generations.initialize(w)
    if c.get('resident_mentorship'):resident_mentorship.initialize(w)
    if c.get('archive_succession'):archive_succession.initialize(w)
    if c.get('institutions'):institutions.initialize(w)
    if c.get('recovery'):recovery.initialize(w)
    if c.get('service_continuity'):service_continuity.initialize(w)
    if c.get('service_works'):service_works.initialize(w)
    if c.get('finance'):finance.initialize(w)
    if c.get('culture'):culture.initialize(w)
    if c.get('resources'):resources.initialize(w,c)
    if 'transport' in c:transport.initialize(w)
    if c.get('transport',{}).get('workshop_freight'):
        for ws in w['market']['workshops'].values():ws['yard_timber']=0
    if c.get('mobility'):mobility.initialize(w)
    if c.get('household_levy'):household_levy.initialize(w)
    if c.get('welfare'):welfare.initialize(w)
    if c.get('jurisdiction'):jurisdiction.initialize(w)
    if c.get('civic_appeal'):civic_appeal.initialize(w)
    if c.get('government_forms'):government_forms.initialize(w)
    if c.get('revenue'):revenue.initialize(w)
    if c.get('municipal_customs'):municipal_customs.initialize(w)
    if c.get('vital_records'):vital_records.initialize(w)
    if 'infrastructure' in c:infrastructure.initialize(w)
    if c.get('energy_sources'):infrastructure.initialize_energy(w)
    if c.get('heritage'):heritage.initialize(w)
    if c.get('migration'):migration.initialize(w)
    if c.get('habitat'):habitat.initialize(w)
    if 'arbitration' in c:arbitration.initialize(w)
    if c.get('economic_play',{}).get('development_roles'):specialization.initialize(w)
    if c.get('guild_placements'):guild_placements.initialize(w,portable=c.get('portable_guild_jobs',False),advancement=c.get('guild_advancement',False))
    if c.get('town_tuition'):town_tuition.initialize(w)
    return refresh_visibility(c,w,0)


def pair(s,t):
    return sorted([s,t])


def adjacency(c,w,s):
    index=byid(c)
    fringe=set()
    for k,v in w['ownership'].items():
        if v==s:
            t=index[k];fringe.update(near(t['x'],t['y'],1))
    return sorted(fringe)


def observe(c,w,s,i):
    assert w['turn']==i
    name,h=season(c,i)
    vis={k:{**copy.deepcopy(v),'status':'known' if v['last_seen']==i else 'stale'} for k,v in sorted(w['memory'][s].items())}
    adj=adjacency(c,w,s)
    nonhome=set(founding_sites(c).values())
    contacts={x:c['names'][x] for x in SEATS if x!=s}
    offers=[copy.deepcopy(o) for o in w['offers'] if s in (o['from'],o['to'])
            and (not c.get('affordance_profile') or o['expires']>=i+1)]
    own_tiles=sorted(k for k,v in w['ownership'].items() if v==s)
    targets={'contact':list(contacts),'accept':[o['id'] for o in offers if o['to']==s],
             'expand':[k for k in adj if k in vis and vis[k]['terrain']!='river' and not vis[k]['owner']],
             'contest':[k for k in adj if k in vis and k not in nonhome and vis[k]['owner'] not in (None,s)],
             'scout':[k for k in vis if vis[k]['status']=='known' and vis[k]['terrain']!='river']}
    obs={'seat':s,'turn':i+1,'season':name,'harvest':h,'own':copy.deepcopy(w['seats'][s]),
            'home':founding_sites(c)[s],'own_tiles':own_tiles,'contacts':contacts,'offers':offers,
            'treaties':[copy.deepcopy(t) for t in w['treaties'] if s in t['parties']],
            'targets':targets,'tiles':vis,'rules':copy.deepcopy(c['rules'])}
    if 'calendar_profile' in c:
        from calendar_profile import phase
        obs['calendar']=phase(i,c['calendar_profile'])
        obs['calendar']['timing_units']='Costs, deadlines and shock triggers are in rounds, not display seasons.'
    if c.get('extended'):
        obs['order_targets_version']=1
        world.observe(w,obs,s,i,byid(c),founding_sites(c))
        obs['targets']['offer_food']=[x for x in contacts if not any(q['from']==s and q['to']==x and q['kind']=='offer_food' for q in offers)]
        obs['targets']['offer_timber']=[x for x in contacts if not any(q['from']==s and q['to']==x and q['kind']=='offer_timber' for q in offers)]
        obs['targets']['offer_treaty']=[x for x in contacts if not any(q['from']==s and q['to']==x and q['kind']=='offer_treaty' for q in offers)]
        obs['targets']['peace']=list(contacts)
        if len(own_tiles)>=c['rules']['max_expansions_or_claims']:
            obs['targets']['expand']=[];obs['targets']['contest']=[]
    if c.get('civic'):
        ob,extra=civic.observation(c,w,s,obs)
        obs['civic']=ob;obs['targets'].update(extra)
        obs['public_disruptions']=[x['edge'] for x in c['route_disruptions'] if x['turn']==i+1]
    if c.get('society'):society.observation(w,s,obs)
    if c.get('diplomacy'):
        diplomacy.observe(w,obs,s,i,byid(c),c.get('covenant_terms'),c.get('mail_window'))
        for kind in ('offer_food','offer_timber','offer_treaty','ceasefire','peace'):
            obs['targets'][kind]=[x for x in obs['targets'][kind] if x in obs['contacts']]
    if c.get('colonies'):
        settlement.observation(w,s,obs)
        obs['targets']['contest']=[x for x in obs['targets']['contest']
            if (vis[x.rsplit('@',1)[1]].get('settlement') or {}).get('development')!='inhabited']
    if c.get('ecology'):ecology.observation(w,s,obs)
    if c.get('market'):
        ob,targets=market.observation(w,s,obs,price_floor=price_level.floor(c['price_shocks'],i+1) if 'price_shocks' in c else None)
        obs['market']=ob;obs['targets'].update(targets)
    if c.get('accords'):accords.observation(w,obs,s,i)
    if c.get('generations'):generations.observation(w,s,obs)
    if c.get('resident_mentorship'):resident_mentorship.observation(w,s,obs)
    if c.get('archive_succession'):archive_succession.observation(w,s,obs)
    if c.get('institutions'):
        room,targets=institutions.observation(w,s,obs)
        obs['institutions']=room;obs['targets'].update(targets)
    if c.get('recovery'):recovery.observation(w,s,obs,i)
    if c.get('service_continuity'):service_continuity.observation(w,s,obs)
    if c.get('service_works'):service_works.observation(w,s,obs)
    if c.get('choice_text_v2'):obs['choice_text_v2']=copy.deepcopy(CHOICE_TEXT_V2)
    if c.get('bounded_choice_notes'):obs['bounded_choice_notes']=True
    if c.get('culture'):culture.observation(w,s,obs)
    if c.get('finance'):
        local,more=finance.observation(w,s,obs,frozen=i+1 in c['credit_freeze_turns'])
        obs['finance']=local;obs['targets'].update(more)
    if c.get('resources'):
        geometry=(c['map_width'],c['map_height']) if c.get('resource_extraction_order') else None
        resources.observe(w,s,obs,byid(c),i,geometry)
    if 'transport' in c:transport.observation(c,w,s,obs)
    if c.get('mobility'):mobility.observation(w,s,obs)
    if c.get('household_levy'):household_levy.observation(w,s,obs)
    if c.get('welfare'):welfare.observation(w,s,obs)
    if c.get('jurisdiction'):
        view,targets=jurisdiction.observation(w,s,obs)
        obs['municipal']=view;obs['targets'].update(targets)
        jurisdiction.filter_targets(w,s,obs)
    if c.get('civic_appeal'):civic_appeal.observe(w,s,obs)
    if c.get('revenue'):
        book,targets=revenue.observation(w,s,obs)
        obs['revenue']=book;obs['targets'].update(targets)
    if c.get('vital_records'):vital_records.observation(w,s,obs)
    if 'infrastructure' in c:infrastructure.observation(c,w,s,obs)
    if 'town_services' in c:town_services.observation(c,w,s,obs)
    if c.get('town_budget_compacts'):town_budget_compacts.observe(w,s,obs)
    if c.get('town_pantry'):town_pantry.observation(w,s,obs)
    if c.get('town_care'):town_care.observation(w,s,obs)
    if c.get('town_tuition'):town_tuition.observation(w,s,obs)
    if c.get('municipal_customs'):municipal_customs.observation(w,s,obs)
    if c.get('heritage'):heritage.observation(w,s,obs)
    if c.get('migration'):migration.observation(w,s,obs)
    if 'contract_terms' in c:contracts.observe(c,obs)
    if c.get('habitat'):habitat.observe(w,s,obs)
    if 'arbitration' in c:arbitration.observation(c,w,s,obs)
    if 'economic_play' in c:economics.observation(c,w,obs)
    if c.get('economic_play',{}).get('development_roles'):specialization.observation(w,s,obs)
    if c.get('crown_loss'):crown_loss.observation(w,s,obs)
    if c.get('federation'):federation.observation(w,s,obs)
    if c.get('government_forms'):government_forms.observation(w,s,obs)
    if c.get('watershed_rights'):watershed_rights.observation(w,s,obs)
    if c.get('civic_network'):civic_network.observation(w,s,obs)
    if c.get('network_endowment'):network_endowment.observation(w,s,obs)
    if c.get('guild_placements'):guild_placements.observation(w,s,obs)
    if c.get('politics'):politics.observation(w,s,obs)
    if c.get('peace_renewal'):peace_renewal.observation(w['politics'],s,obs)
    if c.get('expansion_contract'):
        from orders import describe_expansion
        obs['targets']['expand']=[k for k in obs['targets']['expand'] if vis[k]['status']=='known']
        obs['expansion_contract']=describe_expansion(obs)
    if c.get('farm_work_orders'):farm_work_orders.observation(w,s,obs)
    if c.get('affordance_profile'):affordances.observe(c,w,obs)
    if c.get('barter_collateral'):barter_collateral.observation(obs)
    if 'observation_policy' in c:
        from observation_policy import apply as apply_observation_policy
        apply_observation_policy(obs,c['observation_policy'])
    if c.get('study_target_order'):
        from study_order import relative_order
        relative_order(obs,c['map_width'],c['map_height'])
    if c.get('season_food_facts'):obs['season_food_facts']=season_food_facts(obs)
    return obs


def season_food_facts(obs):
    """This season's food arithmetic, built only from the seat's own final observation.

    Facts, not advice: it repeats recorded rules (harvest, meals, outpost food, group upkeep)
    as one sum so small models do not have to assemble it from scattered fields.
    """
    own=obs['own']; r=obs['rules']
    per_farmer=obs['harvest']+(r['irrigation_harvest_bonus'] if 'irrigation' in own['projects'] else 0)
    plains=sum(1 for k in obs['own_tiles'] if k!=obs['home'] and obs['tiles'].get(k,{}).get('terrain')=='plains')
    outpost_food=min(r['land_bonus_cap'],plains)
    if 'society' in obs:meals=sum(g['population'] for g in obs['society']['cohorts'].values())
    else:meals=own.get('population',own['workers'])*r['meals_per_worker']
    groups=sum(1 for u in obs.get('units',{}).values() if u.get('seat')==obs['seat'] and u.get('status')!='training')
    upkeep=groups*world.RULES['group_upkeep']
    short=max(0,meals+upkeep-outpost_food)
    return {'version':1,'food':own['food'],'capacity':own['capacity'],'household_meals':meals,
            'group_upkeep':upkeep,'food_per_farm_worker':per_farmer,'outpost_food':outpost_food,
            'farm_workers_to_cover':(-(-short//per_farmer) if per_farmer else None),'workers':own['workers']}


def food_facts_text(f):
    need=('Ordinary farming makes no food this season.' if f['farm_workers_to_cover'] is None else
          f"Ordinary farming covers that with {f['farm_workers_to_cover']} of your {f['workers']} workers on farm.")
    upkeep=f" and ready groups eat {f['group_upkeep']}" if f['group_upkeep'] else ''
    return (f"Season food facts (arithmetic from your observation, not a recommendation): you hold {f['food']} food "
            f"(storage {f['capacity']}). This season households eat {f['household_meals']} meals, one per resident{upkeep}. "
            f"Each ordinary farm worker makes {f['food_per_farm_worker']} food and your plains outposts add {f['outpost_food']}. "
            f"{need} Any shortfall is taken from stock; repeated unfed meals cut labor and can make residents leave.\n")


def allowed_orders(obs):
    if obs.get('governor_inactive'):return ('none',)
    if 'founding_choice' in obs:return founding_choice.ORDERS
    return ((farm_work_orders.ORDERS if 'farm_work_orders' in obs else ())+(barter_collateral.ORDERS if 'barter_collateral' in obs else ())+(government_forms.ORDERS if 'government_forms' in obs else ())+(federation.ORDERS if 'federation' in obs else ())+(affordances.ORDERS if 'affordances' in obs else ())+(guild_placements.ORDERS if 'guild_placements' in obs else ())+(guild_placements.ADVANCEMENT_ORDERS if obs.get('guild_placements',{}).get('advancement') else ())+(watershed_rights.ORDERS if 'watershed' in obs else ())+(civic_network.ORDERS if 'civic_network' in obs else ())+(network_endowment.ORDERS if 'network_endowment' in obs else ())+(crown_loss.ORDERS if 'crowns' in obs else ())+(politics.ORDERS if 'politics' in obs else ())+(peace_renewal.ORDERS if 'peace_renewal' in obs else ())+ORDERS+(world.ORDERS if obs.get('order_targets_version') else ())+
            (civic.ORDERS if 'civic' in obs else ())+(society.ORDERS if 'society' in obs else ())+
            (economics.ORDERS if 'economy' in obs else ())+
            (specialization.ORDERS if 'development' in obs else ())+
            (diplomacy.ORDERS if 'diplomacy' in obs else ())+
            (settlement.ORDERS if 'settlement_development' in obs else ())+
            (ecology.ORDERS if 'ecology' in obs else ())+(market.ORDERS if 'market' in obs else ())+
            (accords.ORDERS if 'accords' in obs else ())+
            (generations.ORDERS if 'generations' in obs else ())+(resident_mentorship.ORDERS if 'resident_mentorship' in obs else ())+(archive_succession.ORDERS if 'archive_succession' in obs else ())+(institutions.ORDERS if 'institutions' in obs else ())+
            (recovery.ORDERS if 'recovery' in obs else ())+
            (service_continuity.ORDERS if 'service_continuity' in obs else ())+(service_works.ORDERS if 'service_works' in obs else ())+
            (culture.ORDERS if 'culture' in obs else ())+(finance.ORDERS if 'finance' in obs else ())+(resources.ORDERS if 'resources' in obs else ())+
            (transport.ORDERS+(transport.REROUTE_ORDERS if obs['transport'].get('rerouting') else ())+
             ((transport.RELIEF_ORDER,) if obs['transport'].get('reserve_freight') else ())+
             (transport.WORKSHOP_ORDERS if obs['transport'].get('workshop_freight') else ())+
             ((transport.WORKSHOP_RECALL,) if obs['transport'].get('workshop_recall') else ()) if 'transport' in obs else ()) +
            (mobility.ORDERS if 'mobility' in obs else ())+(household_levy.ORDERS if 'household_levy' in obs else ())+(welfare.ORDERS if 'welfare' in obs else ())+(jurisdiction.ORDERS if 'municipal' in obs else ())+(civic_appeal.ORDERS if 'civic_appeal' in obs else ())+(revenue.ORDERS if 'revenue' in obs else ())+(municipal_customs.ORDERS if 'municipal_customs' in obs else ())+(infrastructure.ORDERS if 'infrastructure' in obs else ())+
            ((infrastructure.YARD_REPAIR,) if obs.get('infrastructure',{}).get('yard_repair') else ())+(infrastructure.ENERGY_ORDERS if obs.get('infrastructure',{}).get('energy') else ())+(town_services.ORDERS if 'town_services' in obs else ())+(town_budget_compacts.ORDERS if 'town_budget_compacts' in obs else ())+(town_pantry.ORDERS if 'town_pantry' in obs else ())+(town_care.ORDERS if 'town_care' in obs else ())+(town_tuition.ORDERS if 'town_tuition' in obs else ())+(heritage.ORDERS if 'heritage' in obs else ())+(migration.ORDERS if 'migration' in obs else ())+(habitat.ORDERS if 'habitat' in obs else ())+(arbitration.ORDERS if 'arbitration' in obs else ()))


TEXT_LIMITS={'target':40,'priority':100,'statement':300}


def validate(action,obs):
    if type(action) is not dict or set(action)!=set(FIELDS):raise ValueError('Use exactly seven action fields')
    labor=obs['own']['workers']
    if any(not integer(action[k],0,labor) for k in ('farm','wood','effort')) or sum(action[k] for k in ('farm','wood','effort'))!=labor:
        raise ValueError(f'Allocate exactly {labor} workers among farm, wood, and effort')
    if type(action['order']) is not str or action['order'] not in allowed_orders(obs):
        raise ValueError('Order must be one of the listed choices')
    explicit=obs.get('choice_text_v2')
    for k,limit in TEXT_LIMITS.items():
        x=action[k]
        optional=explicit is not None and k in explicit
        if type(x) is not str or not ((0 if k=='target' or optional else 1)<=len(x.strip())<=(explicit[k] if optional else limit)):
            raise ValueError(f'Invalid {k} field')
    return copy.deepcopy(action)


def action_schema(obs):
    n=obs['own']['workers']
    optional=obs.get('choice_text_v2') or {}
    return {'type':'object','additionalProperties':False,'required':list(FIELDS),
            'properties':{**{k:{'type':'integer','minimum':0,'maximum':n} for k in ('farm','wood','effort')},
                'order':{'type':'string','enum':list(allowed_orders(obs))},'target':{'type':'string'},
                'priority':{'type':'string','minLength':0 if 'priority' in optional else 1,'maxLength':optional.get('priority',100)},
                'statement':{'type':'string','minLength':0 if 'statement' in optional else 1,'maxLength':optional.get('statement',300)}}}


def prompt(obs):
    """Lossless compact visibility table: the model receives the recorded data, not the truth behind it."""
    if 'founding_choice' in obs:return founding_choice.prompt(obs)
    # Season food facts are rendered as one sentence at the top instead of repeated in the table.
    compact={k:v for k,v in obs.items() if k not in ('tiles','season_food_facts')}
    compact['tiles']=[(k,v['status'],v['terrain'],v['owner'],v['last_seen'],
                        ([v['settlement'][f] for f in ('id','seat','tile','name','level','projects')] if v['settlement'] else None))
                       for k,v in sorted(obs['tiles'].items())]
    instructions=SYSTEM
    if 'choice_text_v2' in obs:
        instructions=instructions.replace('Priority and statement are short public text about your decision, not hidden reasoning.',
            'Priority and statement can each be empty when you have nothing to say. They are public text, not hidden reasoning; up to 512 characters each.')
    if obs.get('order_targets_version'):
        baseline_contest=("Contest is an abstract claim order for adjacent rival outposts, never home settlements, blocked by treaty. "
                          "Unique highest effort wins competing claims. ")
        instructions=instructions.replace(baseline_contest,"Unique highest effort wins competing expansions. ")+ "\n"+world.PROMPT
        # Tile observations duplicate the full field and unit snapshots recorded separately.
        # Preserve exactly visible entity IDs at each tile while avoiding duplicate prompt data.
        compact['tile_entity_ids']={k:{'fields':[f['id'] for f in v.get('fields',[])],
                                   'units':[u['id'] for u in v.get('units',[])],
                                   'water':(v.get('water_source') or {}).get('id')}
                                   for k,v in sorted(obs['tiles'].items())
                                   if v.get('fields') or v.get('units') or v.get('water_source')}
    if 'civic' in obs:
        rules=(" Civic rules: barter requires a mutually charted land route; matching acceptance reserves both goods for a real dated journey, not instant trade. "
               "Each edge has terrain duration, reduced by an open built road known to both parties. "
               "A recorded edge closure can cancel in-transit delivery and return goods. "
               "Road orders build_road, work_road, cancel_road, maintain_road use listed canonical edge IDs. "
               "Starting reserves timber, working advances the queue, and maintenance keeps the road open. "
               "contribute_food, reserve_hold, reserve_meals target your home. A public reserve is separate; supplement policy covers private food shortfalls. ")
        instructions=instructions.replace('and clear only if addressed peer accepts by offer ID and both can pay.',
                                          'and dispatch only if the addressed peer accepts by offer ID and both can pay.')+rules
    if 'society' in obs:
        explanation=society.PROMPT
        if 'profile' in obs['society']:
            explanation=explanation.replace('holds eight private food','holds the recorded reserve floor in private food')
            explanation+=" Follow recorded scenario-specific technology costs, time and prerequisites."
        instructions+=" "+explanation
    if 'diplomacy' in obs:
        instructions+=" "+diplomacy.PROMPT
        if 'offered_terms' in obs['diplomacy']:
            instructions= instructions.replace('The proposer promises one food each turn for four turns after acceptance;',
              'The proposer chooses a listed peer@food:seasons schedule. Per-turn amounts and duration are recorded;')
        window=obs['diplomacy'].get('rules',{}).get('mail_window')
        if window is not None:instructions+=' '+diplomacy.window_prompt(window)

    if 'politics' in obs:instructions+=' '+politics.PROMPT
    if 'peace_renewal' in obs:instructions+=' '+peace_renewal.PROMPT
    if 'crowns' in obs:instructions+=' '+crown_loss.PROMPT
    if 'federation' in obs:instructions+=' '+federation.PROMPT
    if 'government_forms' in obs:instructions+=' '+government_forms.PROMPT
    if 'watershed' in obs:instructions+=' '+watershed_rights.PROMPT
    if 'civic_network' in obs:instructions+=' '+civic_network.PROMPT
    if 'network_endowment' in obs:instructions+=' '+network_endowment.PROMPT
    if 'guild_placements' in obs:instructions+=' '+guild_placements.PROMPT
    if obs.get('guild_placements',{}).get('home_jobs'):instructions+=' '+guild_placements.HOME_PROMPT
    if obs.get('guild_placements',{}).get('advancement'):instructions+=' '+guild_placements.ADVANCEMENT_PROMPT
    if 'barter_collateral' in obs:instructions+=' '+barter_collateral.PROMPT
    if 'affordances' in obs and obs['affordances']['version']!=3:
        instructions+=' '+(affordances.PROMPT_V2 if obs['affordances']['version']==2 else affordances.PROMPT)

    if 'settlement_development' in obs:
        instructions+=" "+settlement.PROMPT
        compact['town_details']={k:{f:v['settlement'][f] for f in ('population','development','stability') if f in v['settlement']}
            for k,v in sorted(obs['tiles'].items()) if v.get('settlement')}
    if 'ecology' in obs:
        instructions+=" "+(ecology.EQUAL_PROMPT if obs['ecology']['basin'].get('authority') else ecology.PROMPT)
        if obs['ecology'].get('shock_profile')==ecology.COMMON_SHOCKS:
            instructions+=" Seeded service shocks are shared this match; jurisdictions can still respond differently."
    if 'market' in obs:
        instructions+=" Workshops craft fuel and tools from listed inputs. The local exchange matches priced offers against escrow; inspect your own stocks, limits and public prices. Civic cargo is a different system."
    if 'accords' in obs:instructions+=' '+accords.PROMPT
    if 'generations' in obs:instructions+=' '+generations.PROMPT
    if 'resident_mentorship' in obs:instructions+=' '+resident_mentorship.PROMPT
    if 'civic_appeal' in obs:instructions+=' '+civic_appeal.PROMPT
    if 'archive_succession' in obs:instructions+=' '+archive_succession.PROMPT
    if 'institutions' in obs:instructions+=" Meet jurisdiction and household voting rules before using public timber to build shelter. The pending program and exact costs are recorded."
    if 'recovery' in obs:instructions+=' '+recovery.PROMPT
    if 'service_continuity' in obs:instructions+=' '+service_continuity.PROMPT
    if 'service_works' in obs:instructions+=' '+service_works.PROMPT
    if 'culture' in obs:instructions+=' '+culture.PROMPT
    if 'finance' in obs:instructions+=" This is a fictional shared token pool. Funding is voluntary; each listed loan has an exact principal, fee and deadline. A recorded freeze affects new loans only."
    if 'resources' in obs:instructions+=' '+resources.PROMPT
    if obs.get('resources',{}).get('extraction_order'):instructions+=resources.MIRRORED_PROMPT
    if 'transport' in obs:instructions+=' '+transport.PROMPT
    if obs.get('transport',{}).get('rerouting'):instructions+=' '+transport.REROUTE_PROMPT
    if obs.get('transport',{}).get('reserve_freight'):instructions+=' '+transport.RELIEF_PROMPT
    if obs.get('transport',{}).get('workshop_freight'):instructions+=' '+transport.WORKSHOP_PROMPT
    if obs.get('transport',{}).get('workshop_recall'):instructions+=' '+transport.RECALL_PROMPT
    if 'mobility' in obs:instructions+=' '+mobility.PROMPT
    if 'household_levy' in obs:instructions+=' '+household_levy.PROMPT
    if 'welfare' in obs:instructions+=' '+welfare.PROMPT
    if 'municipal' in obs:
        instructions+=" Land-use titles and municipal compacts change actual work rights. Only a currently elected delegate can register a title. Households can nominate eligible delegates and file local appeals against recorded titles."
    if 'revenue' in obs:
        instructions+=" Announced public dues and freight customs take effect the following turn; use local treasury and dated rates. Customs never applies to cargo that has not arrived."
    if 'vital_records' in obs:
        instructions+=" Vital records distinguish modeled births and lifespan exits from migration; these are fictional seasons and approximate labor and shelter effects."
    if 'infrastructure' in obs:instructions+=' '+infrastructure.PROMPT
    if obs.get('infrastructure',{}).get('yard_repair'):instructions+=' '+infrastructure.YARD_PROMPT
    if obs.get('infrastructure',{}).get('energy'):instructions+=' '+infrastructure.ENERGY_PROMPT
    if 'town_services' in obs:instructions+=' '+town_services.PROMPT
    if 'town_budget_compacts' in obs:instructions+=' '+town_budget_compacts.PROMPT
    if 'town_pantry' in obs:instructions+=' '+town_pantry.PROMPT
    if 'town_care' in obs:instructions+=' '+town_care.PROMPT
    if 'town_tuition' in obs:instructions+=' '+town_tuition.PROMPT
    if 'municipal_customs' in obs:instructions+=' '+municipal_customs.PROMPT
    if 'heritage' in obs:instructions+=' '+heritage.PROMPT
    if 'migration' in obs:instructions+=' '+migration.PROMPT
    if 'contract_terms' in obs:
        instructions=instructions.replace('Offer a named peer 4 food for 2 timber or the reverse;',
            'Offer negotiated food and timber terms to a known peer, using its listed peer@food:timber combination;')
        instructions+=' A different quoted goods pair is a counteroffer; the accepted offer ID fixes both payloads before reservation.'
    if 'habitat' in obs:instructions+=' '+habitat.PROMPT
    if 'arbitration' in obs:instructions+=' '+arbitration.PROMPT
    if 'economy' in obs:instructions+=' '+economics.PROMPT
    if 'farm_work_orders' in obs:instructions+=' '+farm_work_orders.PROMPT
    if 'expansion_contract' in obs:
        x=obs['expansion_contract']
        instructions+=(f" Expansion: target is a currently listed targets.expand tile ID; assign at least "
                       f"{x['minimum_effort']} effort and pay {x['timber_cost']} timber at claim resolution. "
                       f"A listed tile does not guarantee timber. Current timber is {x['opening_timber']}; "
                       "same-round wood can add timber before the charge. The choice to expand is yours.")
    if 'development' in obs:
        instructions+=' '+specialization.PROMPT
        compact['observed_specializations']={k:[v['settlement']['specialization'],v['settlement']['specialization_status']]
             for k,v in sorted(obs['tiles'].items()) if v.get('settlement') and 'specialization' in v['settlement']}
    prefix=(instructions+f"\nWORKERS={obs['own']['workers']}. HARVEST={obs['harvest']}. "
            "Tiles rows are [ID, sight, terrain, owner, last_seen_turn, settlement]. "
            "Settlement rows are [ID, seat, tile, name, level, projects]. Unlisted tiles are unknown.\n")
    if obs.get('affordances',{}).get('version')==3:
        facts=compact.pop('affordances')
        prefix=(affordances.CHOICE_REFERENCE+
                json.dumps(facts,sort_keys=True,ensure_ascii=True,separators=(',',':'))+'\n'+prefix)
    text=prefix+json.dumps(compact,sort_keys=True,ensure_ascii=True,separators=(',',':'))
    return (food_facts_text(obs['season_food_facts'])+text) if 'season_food_facts' in obs else text


def fallback(obs):
    if 'founding_choice' in obs:return founding_choice.fallback(obs)
    own=obs['own']; y=obs['harvest']+('irrigation' in own['projects'])
    farm=min(own['workers'],max(own['workers']//2,(own['workers']+y-1)//y)) if y else 0
    return {'farm':farm,'wood':own['workers']-farm,'effort':0,'order':'none','target':'',
            'priority':'Engine fallback','statement':'No valid policy order; protect meals and gather timber.'}


def resolve(c,w,actions,i):
    """Price actions from the starting state and settle with deterministic neutral tie rules."""
    out=copy.deepcopy(w); out['turn']=i+1; out['survey']={s:[] for s in SEATS}; out['shipments']=[]
    events=[]; r=c['rules']; _,h=season(c,i); towns={q['tile']:q for q in out['settlements']}; index=byid(c)
    homes=founding_sites(c)
    obs={s:observe(c,w,s,i) for s in SEATS}
    active={s:validate(actions[s],obs[s]) for s in SEATS}
    if c.get('politics'):
        for s in SEATS:
            if not politics.is_active(w,s) and active[s]!=politics.inactive_decision(obs[s])['action']:
                raise ValueError('Inactive charter accepts only the civilian caretaker action')
    def ev(kind,s,message,where=None,peer=None,target_tile=None,**kw):
        events.append({'id':f"evt-{i+1:03d}-{len(events)+1:03d}",'kind':kind,'seat':s,
                       'tile':where or homes.get(s),'target_tile':target_tile,'text':message,'target_seat':peer,**kw})
    def fail(s,why,**detail):
        order=active[s]['order']
        ev('project_deferred' if order in ('granary','irrigation') else 'order_deferred',
           s,f"{order.replace('_',' ').capitalize()}: {why}.",order=order,reason=why,**detail)
    def spendable(s,order):
        effort,wood=r['cost_effort_timber'][order]
        return active[s]['effort']>=effort and out['seats'][s]['timber']>=wood
    temporary=set()
    forest=resources.resolve_initial(w,out,active,obs,i,ev) if c.get('resources') else None
    cycle={s:economics.cycle_work(w,active[s],s) for s in SEATS} if 'economic_play' in c else {}
    crew=farm_work_orders.assignments(w,active,obs,cycle) if c.get('farm_work_orders') else {}
    for s in SEATS:
        a=active[s];seat=out['seats'][s]
        work={**a,'farm':a['farm']-int(bool(cycle.get(s) or crew.get(s)))}
        food=work['farm']*(h+r['irrigation_harvest_bonus']*('irrigation' in w['seats'][s]['projects']))
        holdings=[index[k]['terrain'] for k in obs[s]['own_tiles'] if k!=homes[s]]
        land_food=min(r['land_bonus_cap'],holdings.count('plains'))
        land_wood=min(r['land_bonus_cap'],holdings.count('forest'))
        expertise=society.production_bonus(w,s) if c.get('society') and work['farm'] else 0
        shared=accords.production_bonus(w,s) if c.get('accords') and work['farm'] else 0
        f_bonus,w_bonus=generations.production_bonuses(w,s,work) if c.get('generations') else (0,0)
        k_food,k_wood=culture.production_bonus(w,s,work) if c.get('culture') else (0,0)
        food+=land_food+expertise+shared+f_bonus+k_food
        wood=a['wood']+land_wood+w_bonus+k_wood if forest is None else forest[s]
        if forest is not None:land_wood=0
        seat['food']+=food;seat['timber']+=wood
        ev('production',s,f"Produced {food} food and {wood} timber.",food=food,timber=wood,
           farm=a['farm'],food_from_land=land_food,timber_from_land=land_wood,
           **({'crew_workers':1,'direct_farm_workers':work['farm']} if s in crew else {}),
           **({'standing_field':cycle[s],'direct_farm_workers':a['farm']-1} if cycle.get(s) else {}),
           **({'food_from_study':expertise} if c.get('society') else {}))
        if c.get('mobility'):mobility.wages(w,out,s,work,food,wood,ev)
        if a['order']=='peace':
            t=a['target']
            if t in SEATS and t!=s and (not c.get('diplomacy') or t in obs[s]['contacts']):
                temporary.add(tuple(pair(s,t)));ev('peace',s,f"Called a one-season pause in contesting claims with {c['names'][t]}.",peer=t)
            else:fail(s,'choose another seat')
    for s in SEATS:
        a=active[s];order=a['order'];target=a['target'];seat=out['seats'][s]
        if order in ('granary','irrigation'):
            if order in seat['projects']:fail(s,'already completed')
            elif not spendable(s,order):fail(s,'not enough effort or timber')
            else:
                seat['timber']-=r['cost_effort_timber'][order][1]
                seat['projects'].append(order)
                towns[homes[s]]['projects'].append(order)
                towns[homes[s]]['level']=1+len(seat['projects'])
                if order=='granary':seat['capacity']+=r['granary_capacity_bonus']
                ev('project_completed',s,f"Completed {order}.",project=order,timber=r['cost_effort_timber'][order][1])
        elif order=='scout':
            if target not in obs[s]['targets']['scout'] or not spendable(s,order):fail(s,'choose visible land and assign scouting effort')
            else:
                t=index[target];out['survey'][s]=sorted(near(t['x'],t['y'],3))
                ev('scouted',s,f"Surveyed {len(out['survey'][s])} map tiles near {target}.",target_tile=target,
                   revealed=out['survey'][s])
    if c.get('ecology'):ecology.advance(w,out,active,obs,i,ev,standing=cycle)
    if c.get('watershed_rights'):watershed_rights.advance(w,out,active,obs,i,ev)
    if c.get('extended'):world.before_trade(c,w,out,active,obs,i,index,homes,ev,standing=cycle)
    if c.get('farm_work_orders'):farm_work_orders.advance(w,out,active,obs,i+1,index,homes,ev,crew)
    if c.get('market'):
        floor=price_level.floor(c['price_shocks'],i+1) if 'price_shocks' in c else None
        if floor is not None and floor!=price_level.floor(c['price_shocks'],i):
            ev('price_level_changed',None,'The public fictional shock changed permitted nominal exchange prices.',
               minimum_price=floor,deltas={})
        market.advance(w,out,active,obs,i,ev,fail,price_floor=floor,
                       toolworks={s:specialization.toolworks(w,s,i+1) for s in SEATS} if 'development' in w else None)
    if c.get('finance'):finance.advance(w,out,active,obs,i,ev,fail,frozen=i+1 in c['credit_freeze_turns'])
    if c.get('accords'):accords.advance(w,out,active,obs,i,ev,fail)
    if c.get('civic'):
        blocked=tuple(x['edge'] for x in c['route_disruptions'] if x['turn']==i+1)
        for edge in blocked:
            t1,t2=edge.split('@')
            # Public scenario bulletin, not attributable to a governor.
            ev('route_disruption',None,'Scenario closed this land edge for the current turn.',where=t1,target_tile=t2,edge=edge)
        civic.advance(c,w,out,active,obs,i,ev,fail,disrupted=blocked)
    # Offers are accepted at most once and only by their recipient; newly posted offers are invisible until next turn.
    orders_by_offer={o['id']:o for o in w['offers']}
    consumed=set()
    declined=set()
    withdrawals={}
    trades=[]
    for s in SEATS:
        a=active[s]
        if a['order']=='withdraw_pledge' and c.get('barter_collateral'):
            if a['target'] not in obs[s]['targets'].get('withdraw_pledge',[]):
                fail(s,'pledge is not listed for withdrawal',private_to=[s],reason_code='pledge_unavailable')
            else:withdrawals[a['target']]=s
            continue
        if a['order']=='decline_barter' and c.get('affordance_profile'):
            o=orders_by_offer.get(a['target'])
            if not o or o['id'] not in obs[s]['targets'].get('decline_barter',[]):
                fail(s,'barter offer is not listed for refusal',
                     **affordances.denial(obs[s],a['target'],'offer_unavailable',channel='land_barter',order='decline_barter'))
                continue
            consumed.add(o['id']);declined.add(o['id'])
            text=('The recipient declined the funded barter; no exchange occurred.' if o.get('collateral')
                  else 'The recipient declined the barter offer without moving inventory.')
            ev('barter_declined',s,text,peer=o['from'],offer=o['id'],private_to=sorted((s,o['from'])),deltas={})
            continue
        if a['order']!='accept':continue
        o=orders_by_offer.get(a['target'])
        if not o or o['to']!=s or o['expires']<i+1:
            fail(s,'offer is not available to you',**affordances.barter_denial(obs[s],a['target'],'offer_expired' if o and o['to']==s else 'offer_unavailable'));continue
        source=o['from']
        if o['kind']=='offer_treaty':
            parties=pair(source,s)
            if not any(t['parties']==parties for t in out['treaties']):
                out['treaties'].append({'id':o['id'],'parties':parties,'start_turn':i+1})
            consumed.add(o['id']);ev('treaty_signed',s,f"Accepted a non-contest treaty with {c['names'][source]}.",peer=source,offer=o['id'])
            continue
        seller,buyer=(source,s) if o['kind']=='offer_food' else (s,source)
        f,t=barter_collateral.debits(r,o)
        if out['seats'][seller]['food']<f or out['seats'][buyer]['timber']<t:
            fail(s,'one party cannot afford the barter',**affordances.barter_denial(obs[s],o['id'],'private_stock_shortfall'));continue
        if c.get('affordance_profile') and c.get('civic') and civic.quote_barter(c,out,obs,homes,seller,buyer)[0] is None:
            fail(s,'no mutually charted land route between the settlements',
                 **affordances.barter_denial(obs[s],o['id'],'no_shared_route'));continue
        trades.append((s,o,seller,buyer))
    # Price simultaneous exchanges against reserved starting balances; incoming goods cannot
    # fund another exchange in the same phase. Reject overlapping oversubscribed exchanges
    # symmetrically, rather than granting the lowest seat ID first pick.
    f,t=r['barter_food'],r['barter_timber']
    blocked_sellers={s for s in SEATS if sum(barter_collateral.debits(r,k[1])[0] for k in trades if k[2]==s)>out['seats'][s]['food']}
    blocked_buyers={s for s in SEATS if sum(barter_collateral.debits(r,k[1])[1] for k in trades if k[3]==s)>out['seats'][s]['timber']}
    affordable=[]
    for s,o,seller,buyer in trades:
        debit_food,debit_timber=barter_collateral.debits(r,o)
        if (debit_food and seller in blocked_sellers) or (debit_timber and buyer in blocked_buyers):
            fail(s,'simultaneous acceptances oversubscribed available goods',
                 **affordances.barter_denial(obs[s],o['id'],'competing_reservations'));continue
        affordable.append((s,o,seller,buyer))
    if c.get('civic'):
        consumed.update(civic.dispatch(c,out,affordable,obs,homes,i,ev,fail))
        affordable=[]
    for s,o,seller,buyer in affordable:
        f,t=contracts.values(r,o)
        f_now,t_now=barter_collateral.debits(r,o)
        out['seats'][seller]['food']-=f_now;out['seats'][buyer]['food']+=f
        out['seats'][buyer]['timber']-=t_now;out['seats'][seller]['timber']+=t
        consumed.add(o['id'])
        out['shipments'].append({'id':o['id'],'from':homes[seller],'to':homes[buyer],'food':f,'timber':t,'cleared_turn':i+1,'kind':'instant_exchange'})
        ev('trade_cleared',s,f"Exchange cleared: {c['names'][seller]} sent {f} food, {c['names'][buyer]} sent {t} timber.",
           where=homes[seller],peer=o['from'],target_tile=homes[buyer],food=f,timber=t,offer=o['id'],food_from=seller,food_to=buyer,
           **({'private_to':sorted((seller,buyer))} if c.get('affordance_profile') else {}),
           **({'prebooked':copy.deepcopy(o['collateral']),'debit_now':{'food':f_now,'timber':t_now}} if o.get('collateral') else {}))
    still=[]
    for o in w['offers']:
        oid=o['id']
        if oid in consumed:
            if oid in declined:barter_collateral.release(out,o,'declined',ev)
            if oid in withdrawals:
                ev('barter_withdrawal_superseded',o['from'],'The pledge had already resolved this round.',
                   peer=o['to'],offer=oid,private_to=barter_collateral.audience(o),deltas={})
            continue
        if oid in withdrawals:
            barter_collateral.release(out,o,'withdrawn',ev)
            ev('barter_pledge_withdrawn',o['from'],'The sender withdrew its unused pledge.',
               peer=o['to'],offer=oid,private_to=barter_collateral.audience(o),deltas={})
            continue
        if o['expires']<=i+1:
            barter_collateral.release(out,o,'expired',ev)
            ev('offer_expired',o['from'],f"An offer to {c['names'][o['to']]} expired.",peer=o['to'],offer=o['id'],
               **({'private_to':sorted((o['from'],o['to']))} if c.get('affordance_profile') and o['kind']!='offer_treaty' else {}))
        else:still.append(copy.deepcopy(o))
    out['offers']=still
    if c.get('politics'):politics.advance(c,w,out,active,obs,i,ev,fail)
    if c.get('peace_renewal'):peace_renewal.advance(out['politics'],active,obs,i+1,ev)
    # All claim eligibility and ownership comparisons use the same pre-order snapshot.
    claims={}
    final_peace={tuple(t['parties']) for t in out['treaties']}|temporary
    if c.get('extended'):final_peace.update(tuple(t['parties']) for t in out['ceasefires'] if t['until']>=i+1)
    if c.get('politics'):final_peace.update(politics.blocking(out,i+1))
    for s in SEATS:
        a=active[s];k=a['target'];order=a['order']
        if order not in ('expand','contest'):continue
        if not politics.is_active(out,s):fail(s,'the charter retired during resolution');continue
        full_target=k
        group_id=None
        if c.get('extended') and order=='contest' and '@' in k:
            group_id,k=k.split('@',1)
        own_before=w['ownership'].get(k)
        if order=='expand' and c.get('expansion_contract'):
            from orders import expansion_deferral
            why,details=expansion_deferral(obs[s],a,out['seats'][s]['timber'])
            if why:
                fail(s,why,**details);continue
        else:
            if len(obs[s]['own_tiles'])>=r['max_expansions_or_claims']:fail(s,'seat is at the claim limit');continue
            if full_target not in obs[s]['targets'][order] or not spendable(s,order):
                fail(s,'target is not eligible or lacks allocated effort or timber');continue
        if order=='expand' and own_before:
            fail(s,'tile was already claimed at the start of this turn',
                 **({'reason_code':'target_already_claimed','binding_reasons':['target_already_claimed'],
                     'private_to':[s]} if c.get('expansion_contract') else {}));continue
        if order=='contest' and (own_before in (None,s) or tuple(pair(own_before,s)) in final_peace):
            fail(s,'target was protected by peace or changed ownership');continue
        if order=='contest' and c.get('colonies') and settlement.is_protected(w,k):
            fail(s,'chartered inhabited towns are protected under this scenario');continue
        score=a['effort']
        if group_id:
            score,threshold=world.contest_score(w,out,s,k,group_id,a['effort'])
            if score<=threshold:
                ev('contest_defended',s,'Board score did not exceed the abstract defence threshold; no territory or treasury change.',
                   target_tile=k,peer=own_before,unit=group_id,score=score,defense=threshold,deltas={})
                continue
        claims.setdefault(k,[]).append((score,s,order))
    for k,choices in sorted(claims.items()):
        best=max(item[0] for item in choices)
        leaders=[(s,order) for effort,s,order in choices if effort==best]
        if len(leaders)!=1:
            for _,s,_ in choices:ev('claim_tied',s,'Competing claim tied; ownership did not change.',target_tile=k)
            continue
        s,order=leaders[0];old=w['ownership'].get(k)
        out['seats'][s]['timber']-=r['cost_effort_timber'][order][1]
        out['ownership'][k]=s
        if c.get('extended'):world.on_transfer(out,k,s)
        if c.get('colonies'):settlement.on_transfer(out,k,s,ev)
        if c.get('recovery'):recovery.on_transfer(out,k,s,ev,i+1)
        if k in towns:
            towns[k]['seat']=s
        else:
            town={'id':f'post-{k}','seat':s,'tile':k,'name':f"{index[k]['terrain'].title()} Outpost {index[k]['x']+1:02d}.{index[k]['y']+1:02d}",
                  'level':1,'projects':[]}
            out['settlements'].append(town);towns[k]=town
        ev('expanded' if order=='expand' else 'contested',s,f"{'Established an outpost' if order=='expand' else 'Won the abstract claim'} at {k}.",
           where=k,peer=old,target_tile=k,owner_before=old,owner_after=s,
           # Optional: the record states the timber the claim charged, so stock ledgers close from records alone.
           **({'deltas':{'timber':-r['cost_effort_timber'][order][1]}} if c.get('claim_cost_records') else {}),
           **({'unit':active[s]['target'].split('@',1)[0]} if c.get('extended') and order=='contest' else {}))
        for _,failed,_ in choices:
            if failed!=s:ev('claim_lost',failed,'Another claim had more effort; your timber was not spent.',target_tile=k,peer=s)
    for s in SEATS:
        a=active[s];order=a['order'];t=a['target']
        funded=order in barter_collateral.POST
        if funded:
            if not c.get('barter_collateral') or t not in obs[s]['targets'].get(order,[]):
                fail(s,'funded offer target is not listed',private_to=[s],reason_code='target_unavailable');continue
            order=barter_collateral.POST[order]
        if order not in ('offer_food','offer_timber','offer_treaty','counter_barter'):continue
        term=None;counter=None
        if order=='counter_barter':
            if t not in obs[s]['targets'].get('counter_barter',[]):
                fail(s,'choose an addressed live offer and recorded alternative terms');continue
            t,order,term,counter=economics.counter(c,w,a,obs[s])
        elif 'contract_terms' in c and order in ('offer_food','offer_timber'):
            t,term=contracts.decode({**a,'order':order} if funded else a,obs[s])
            if not t:fail(s,'choose a visible peer and recorded goods pair');continue
        if t not in SEATS or s==t:fail(s,'choose another seat');continue
        if c.get('diplomacy') and t not in obs[s]['contacts']:fail(s,'choose a known peer');continue
        if any(o['from']==s and o['to']==t and o['kind']==order and o.get('terms')==term for o in out['offers']):
            fail(s,'an identical offer remains open');continue
        oid=f'offer-{i+1:03d}-{s}'
        offer={'id':oid,'from':s,'to':t,'kind':order,'posted':i+1,'expires':i+1+r['offer_lifetime']}
        if term:offer['terms']=term
        if counter:offer['counter_of']=counter
        if funded:
            locked=barter_collateral.lock(r,out,offer)
            if locked is None:
                fail(s,'sender stock at posting cannot cover the pledge',private_to=[s],
                     reason_code='insufficient_collateral');continue
            ev('barter_collateral_reserved',s,'Reserved the exact promised sender good; no exchange occurred.',
               peer=t,offer=oid,private_to=barter_collateral.audience(offer),
               good=locked['good'],units=locked['amount'],deltas={locked['good']:-locked['amount']})
        out['offers'].append(offer)
        ev('offer_posted',s,f"Posted {order.replace('_',' ')} to {c['names'][t]}.",peer=t,target_tile=homes[t],offer=oid,offer_kind=order,
           **({'terms':term} if term else {}),**({'counter_of':counter} if counter else {}),
           **({'private_to':sorted((s,t))} if c.get('affordance_profile') and order!='offer_treaty' else {}))
    if c.get('recovery'):recovery.advance(w,out,active,obs,i+1,ev,fail)
    if c.get('service_continuity'):service_continuity.advance(w,out,active,obs,i,ev)
    if c.get('service_works'):service_works.advance(w,out,active,obs,i,ev)
    if c.get('colonies'):settlement.advance(w,out,active,obs,i,ev)
    if c.get('diplomacy'):diplomacy.advance(c,w,out,active,obs,i,ev,fail)
    if 'arbitration' in c:arbitration.advance(c,w,out,active,obs,i,ev)
    if c.get('culture'):culture.advance(w,out,active,obs,i,ev)
    if c.get('network_endowment'):network_endowment.advance(c,w,out,active,obs,i,ev)
    if c.get('civic_network'):civic_network.advance(w,out,active,obs,i,ev)
    if c.get('heritage'):heritage.advance(w,out,active,obs,i,ev)
    if c.get('society'):society.advance(w,out,active,obs,i,ev)
    if c.get('government_forms'):government_forms.advance(w,out,active,obs,i,ev)
    if c.get('institutions'):institutions.advance(w,out,active,obs,i,ev,fail)
    if c.get('generations'):generations.advance(w,out,active,obs,i,ev)
    if c.get('resident_mentorship'):resident_mentorship.advance(out,active,obs,i,ev)
    if c.get('archive_succession'):archive_succession.advance(out,active,obs,i,ev)
    if c.get('migration'):migration.advance(w,out,active,obs,i,ev)
    if 'transport' in c:transport.advance(c,w,out,active,obs,i,ev)
    if c.get('mobility'):mobility.advance(w,out,active,obs,i,ev)
    if c.get('welfare'):welfare.advance(w,out,active,obs,i,ev)
    if c.get('jurisdiction'):jurisdiction.advance(w,out,active,obs,i,ev,fail)
    if c.get('revenue'):revenue.advance(w,out,active,obs,i,ev,fail)
    if c.get('transport',{}).get('reserve_freight'):transport.admit_relief(w,out,i+1,ev)
    if c.get('transport',{}).get('workshop_freight'):transport.admit_workshop(w,out,i+1,ev)
    if 'infrastructure' in c:infrastructure.advance(c,w,out,active,obs,i,ev)
    if 'development' in w:specialization.advance(w,out,active,obs,i,ev)
    if c.get('guild_placements'):guild_placements.advance(w,out,active,obs,i,events,ev)
    if c.get('town_tuition'):town_tuition.advance(w,out,active,obs,i,events,ev)
    if c.get('federation') and not c.get('federation_continuity'):federation.advance(w,out,active,obs,i,ev)
    if c.get('crown_loss'):crown_loss.advance(w,out,active,obs,i,ev,fail,same_turn_peace=temporary)
    if c.get('crown_loss') and c.get('peace_renewal'):
        peace_renewal.close_retired(out['politics'],i+1,ev)
    if c.get('federation_continuity'):federation.advance(w,out,active,obs,i,ev)
    if c.get('civic_appeal'):civic_appeal.advance(w,out,active,obs,i,ev)
    if c.get('municipal_customs'):municipal_customs.advance(w,out,active,obs,i,ev)
    if c.get('town_budget_compacts'):town_budget_compacts.advance(w,out,active,obs,i,ev)
    if 'town_services' in c:town_services.advance(c,w,out,active,obs,i,ev)
    if c.get('town_pantry'):town_pantry.advance(c,w,out,active,obs,i,ev)
    if c.get('town_care'):town_care.advance(w,out,active,obs,i,ev)
    if c.get('household_levy'):household_levy.advance(w,out,active,obs,i,ev)
    if c.get('farm_work_orders'):farm_work_orders.reconcile(out,i+1,ev)
    for s in SEATS:
        seat=out['seats'][s]
        if c.get('extended'):world.upkeep(out,s,i+1,ev)
        if c.get('society'):
            society.feed(out,s,i,ev)
            if c.get('ecology'):ecology.welfare(out,s,i,ev)
            if c.get('welfare'):welfare.after_feed(out,s,i+1,ev)
            if c.get('colonies'):settlement.after_feed(out,s,i+1,ev)
            if c.get('generations'):generations.reconcile(out,s,i+1,ev)
            if c.get('vital_records'):vital_records.advance(out,s,i+1,ev)
            if c.get('heritage'):heritage.after_feed(out,s,i+1,ev)
        else:
            demand=seat.get('population',seat['workers'])*r['meals_per_worker']
            public=civic.feed(out,s,demand,ev) if c.get('civic') else 0
            supplied=min(demand-public,seat['food']);missing=demand-supplied-public
            seat['food']-=supplied;seat['unfed_total']+=missing
            if c.get('civic'):
                ev('meals',s,f"Served {supplied+public}/{demand} meals.",food=supplied,
                   private_food=supplied,public_food=public,served_total=supplied+public,unfed=missing)
            else:ev('meals',s,f"Served {supplied}/{demand} meals.",food=supplied,unfed=missing)
        excess=max(0,seat['food']-seat['capacity'])
        if excess:
            seat['food']-=excess;ev('overflow',s,f"Lost {excess} food above storage capacity.",food_lost=excess)
        if c.get('extended'):world.spoilage(out,s,ev)
    if c.get('migration'):migration.resolve(out,i+1,ev)
    if c.get('resident_mentorship'):resident_mentorship.settle_presence(out,i+1,ev)
    if c.get('archive_succession'):archive_succession.settle_presence(out,i+1,ev)
    if c.get('habitat'):habitat.apply(c,w,out,active,obs,i,events,ev,fail)
    if c.get('resources'):resources.finish(out,active,obs,i,ev,fail)
    # Audience tags only: events never feed observe(), and tagging changes no state.
    if c.get('event_privacy'):event_privacy.tag(events,w)
    return refresh_visibility(c,out,i+1), events


def record(c,w,decisions,i):
    if set(decisions)!=set(SEATS):raise ValueError('Exactly four decisions are required')
    o={s:observe(c,w,s,i) for s in SEATS}
    for s in SEATS:
        if o[s].get('governor_inactive') and decisions[s]!=politics.inactive_decision(o[s]):
            raise ValueError('Inactive seat must use the recorded civilian caretaker without a model call')
        if not o[s].get('governor_inactive') and decisions[s]['source']=='inactive':
            raise ValueError('An active seat cannot be attributed to a retired caretaker')
    a={s:validate(decisions[s]['action'],o[s]) for s in SEATS}
    after,events=resolve(c,w,a,i)
    n,h=season(c,i)
    return {'turn':i+1,'season':n,'harvest':h,'before':copy.deepcopy(w),'after':after,
            'observations':o,'decisions':copy.deepcopy(decisions),'events':events,'checkpoint_sha256':digest(after)}


def make_replay(c,labels,records,mode,runtime=None):
    r={'schema_version':VERSION,'engine_version':ENGINE,'title':c['title'],'mode':mode,
       'scenario':scenario_state(c),'scenario_sha256':digest(scenario_state(c)),
       'seats':{s:{'name':c['names'][s],'policy':labels[s],'home':founding_sites(c)[s]} for s in SEATS},
       'tiles':c['tiles'],'initial':start(c),'turns':records,'complete':len(records)==c['turns']}
    if 'founding_choice' in c:
        r['founding']={'version':founding_choice.VERSION,'sites':founding_sites(c),
                       'rounds':copy.deepcopy(c['founding_outcome']['rounds'])}
    if 'founding_choice' in c or 'map_symmetry' in c:r['map_symmetry']=map_symmetry(c)
    if runtime is not None:r['runtime']=runtime
    r['replay_sha256']=digest(r)
    return r


def resume(c,records):
    if len(records)>c['turns']:raise ValueError('Checkpoint has more than the configured turns')
    w=start(c)
    for i,old in enumerate(records):
        new=record(c,w,old['decisions'],i)
        if new!=old:raise ValueError(f'Checkpoint differs from deterministic resolution at turn {i+1}')
        w=new['after']
    return w


def verify(r):
    core={k:v for k,v in r.items() if k!='replay_sha256'}
    if r.get('schema_version')!=VERSION or r.get('engine_version')!=ENGINE or digest(core)!=r.get('replay_sha256'):
        raise ValueError('Replay digest or version mismatch')
    c=prepare(r['scenario'])
    game=c
    if 'founding_choice' in c:
        if r.get('mode')=='timed-models':raise ValueError('founding_choice is not supported in timed matches')
        rec=r.get('founding')
        if type(rec) is not dict or set(rec)!={'version','sites','rounds'} or rec['version']!=founding_choice.VERSION:
            raise ValueError('Replay lacks its founding-choice record')
        game=found(c,rec['rounds'])
        if rec['sites']!=founding_sites(game) or any(r['seats'][s].get('home')!=founding_sites(game)[s] for s in SEATS):
            raise ValueError('Recorded homes differ from the founding choice')
    elif 'founding' in r:raise ValueError('Founding record without founding_choice')
    if ('founding_choice' in c or 'map_symmetry' in c or 'map_symmetry' in r) and r.get('map_symmetry')!=map_symmetry(game):
        raise ValueError('Recorded map symmetry differs from the map and founding positions')
    if r.get('scenario_sha256')!=digest(r['scenario']) or r['tiles']!=c['tiles'] or r['initial']!=start(game) or r['complete']!=(len(r['turns'])==c['turns']):
        raise ValueError('Scenario, map or initial snapshot mismatch')
    if r.get('mode')=='timed-models':
        from timed_match import verify_trace
        verify_trace(r)
        resume(c,r['turns'])
        return True
    if r.get('mode') not in ('local-models','scripted','manual-relay'):raise ValueError('Unknown replay mode')
    plan=None
    if r['mode']=='manual-relay':
        from seat_plan import normalize
        plan=normalize(r['runtime']['seat_plan'])
    for t in r.get('founding',{}).get('rounds',[]):
        for s in sorted(t['decisions']):
            check_decision(r['mode'],plan,s,t['decisions'][s],t['observations'][s])
    for t in r['turns']:
        for s in SEATS:
            check_decision(r['mode'],plan,s,t['decisions'][s],t['observations'][s])
    resume(game,r['turns'])
    return True


def check_decision(mode,plan,s,d,o):
    """A committed decision is attributed and evidenced as its replay mode requires."""
    a=d['action'];logs=d.get('attempts',[]);src=d['source']
    if o.get('governor_inactive'):
        if d!=politics.inactive_decision(o):raise ValueError('Unexpected action at an inactive charter')
        return
    allowed=('scripted',) if mode=='scripted' else (
        ('manual-external',) if plan and plan['seats'][s]['mode']=='manual' else ('model','fallback'))
    if src not in allowed:
        raise ValueError('Unexpected decision attribution')
    if src=='scripted' and logs:raise ValueError('Scripted turns must not claim inference')
    if src=='manual-external':
        from seat_plan import parse_pasted_reply
        from orders import interpret
        if (d.get('assignment')!=plan['seats'][s] or not logs or
            any(x.get('input')!=prompt(o) or x.get('transport')!='user-pasted' for x in logs) or
            any(not x.get('error') for x in logs[:-1]) or logs[-1].get('error')):
            raise ValueError('Manual relay is missing its assignment, submitted text or observed prompt')
        raw=parse_pasted_reply(logs[-1]['output'])
        candidate=validate(raw,o)
        candidate=interpret(candidate,o) if o.get('order_targets_version') else candidate
        if d.get('raw_action')!=raw or candidate!=a:raise ValueError('Pasted action differs from committed decision')
    if src in ('model','fallback'):
        if not logs or logs[0]['input']!=prompt(o) or any('error' not in log for log in logs[:-1]):
            raise ValueError('Missing or mismatched model evidence')
        if src=='model':
            from orders import interpret
            raw=json.loads(logs[-1]['output'])
            parsed=validate(raw,o)
            expected=interpret(parsed,o) if o.get('order_targets_version') else parsed
            if logs[-1].get('error') or d.get('raw_action',raw)!=raw or expected!=a:
                raise ValueError('Action is not the accepted model response')
        if src=='fallback' and (not logs[-1].get('error') or a!=fallback(o)):
            raise ValueError('Missing fallback justification')


def write(obj,path):
    p=Path(path);p.parent.mkdir(exist_ok=True,parents=True)
    tmp=p.with_suffix(p.suffix+'.tmp')
    tmp.write_text(json.dumps(obj,ensure_ascii=True,separators=(',',':'))+'\n')
    tmp.replace(p)
