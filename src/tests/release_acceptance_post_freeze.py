"""Verify named authored post-freeze artifacts against current source, not timed inference."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import engine
from government_forms_fixture import fixture as government_fixture
from test_freight_reroute import run as freight_fixture, scenario as freight_scenario


def check(ok, why):
    if not ok:raise ValueError(why)


def open_exact(path):
    r=json.loads(path.read_text())
    check(r['mode']=='scripted' and r['complete'] and engine.verify(r), f'{path}: not complete authored replay')
    return r


def event(r,n,kind,s=None):
    t=r['turns'][n-1]
    hit=[e for e in t['events'] if e['kind']==kind and (s is None or e['seat']==s)]
    check(len(hit)==1,f'Amiguous/missing {kind}@{n}:{s}')
    return hit[0]


def tr(r,n):return r['turns'][n-1]
def menu(r,turn,seat,order):return tr(r,turn)['observations'][seat]['targets'].get(order,[])
def before(r,n):return tr(r,n)['before']
def after(r,n):return tr(r,n)['after']


def persist(r,i):
    cfg=engine.prepare(r['scenario'])
    w=json.loads(json.dumps(engine.resume(cfg,r['turns'][:i])))
    check(w==after(r,i),'Serialized active checkpoint changed')
    for n in range(i,len(r['turns'])):
        t=engine.record(cfg,w,r['turns'][n]['decisions'],n)
        check(t==r['turns'][n],f'Continuation diverged after state restore at {n+1}')
        w=t['after']
    return engine.digest(w)


def government(r):
    other=government_fixture(withdrawn=True)
    check(r['turns'][:5]==other['turns'][:5], 'Constitution treatment changed its common prefix')
    check('equal_wards' in menu(r,5,'a','propose_civic_form'), 'Authorized proposal missing')
    check('equal_wards' not in menu(r,10,'c','propose_civic_form') and event(r,10,'government_form_deferred','c')['private_to']==['c'], 'Unauthorized polity enacted an amendment')
    proposal=event(r,5,'government_form_proposed','a')
    vote=event(r,7,'government_form_vote','a')
    newly=event(r,8,'government_form_enacted','a')
    key=newly['amendment']
    check(vote['ballot']['mode']=='resident_weighted' and vote['ballot']['supporting_weight']==16 and vote['ballot']['total_weight']==16 and vote['ballot']['passed'], 'Before-effective ratification data wrong')
    check(tr(r,7)['observations']['a']['government_forms']['active_form']=='resident_weighted' and tr(r,8)['observations']['a']['government_forms']['active_form']=='equal_wards', 'New weights applied too early/late')
    for turn in r['turns']:
        for s in 'bcd':
            o=turn['observations'][s]['government_forms']
            check(key not in json.dumps(o) and not any(w.startswith('a-') for w in o['current_weights']), 'Foreign amendment or ballot leaked')
    check(all(e['private_to']==['a'] for e in (proposal,vote,newly)),'Private internal change audience expanded')
    left=event(r,19,'municipal_election','a')['ballot'];right=event(other,19,'municipal_election','a')['ballot']
    assert next(iter(left['totals'].values()))==1
    check(left['population']==right['population']==14 and left['totals']=={'a-hearth':1,'a-river':1} and left['delegate'] is None and right['delegate']=='a-hearth' and right['totals']=={'a-hearth':8,'a-river':6}, 'Paired substantive electorate outcome differs')
    tile='t-06-05'
    check(tile+'@commons' not in menu(r,20,'a','register_title') and tile+'@commons' in menu(other,20,'a','register_title'), 'Election consequences not reflected in observable affordances')
    check(event(r,20,'order_deferred','a')['order']=='register_title' and event(other,20,'title_registered','a')['tile']==tile, 'Rejected versus accepted title not recorded')
    check(event(r,21,'field_planted','a')['tile']==tile and event(other,21,'field_deferred','a')['order']=='plant' and tile not in menu(other,21,'a','plant'), 'Inherited cultivation vs commons not exercised')
    return {'restored_mid_ballot_after':7,'paired_control_replay_sha256':other['replay_sha256'],'terminal_sha256':persist(r,7),'election':{'enacted':left,'withdrawn':right}}


def federation(r):
    key='fed-009-abcd'; p='fed-aid-012-a'
    check(key in menu(r,10,'b','ratify_federation') and key in menu(r,10,'d','ratify_federation'), 'Invited parties lacked explicit consent affordance')
    check(after(r,10)['federation']['charters'][key]['ratified']==list('abcd'), 'Charter launched without all four assents')
    check(event(r,11,'federation_dues_breached','d')['deltas']=={},'Unpaid debt charged')
    d=event(r,12,'federation_standing_restored','d')
    check(d['deltas']=={'food':-2,'federation_pool':2},'Restored standing without exact arrears')
    q=event(r,14,'federation_relief_paid','a')
    pool=lambda state: state['federation']['charters'][key]['pool']
    check(pool(before(r,14))==16 and pool(after(r,14))==13 and q['deltas']=={'food':3,'federation_pool':-3},'Funded relief did not transfer once')
    check(sorted(e['seat'] for e in tr(r,14)['events'] if e['kind']=='federation_relief_approved')==['b','d'], 'Missing independent approvals')
    check(tr(r,14)['observations']['a']['federation']['petitions'][p]['approvals']==[], 'Same-turn approvals visible too early')
    outsider=tr(r,17)['observations']['d']['federation']
    check(not outsider['charters'] and not outsider['petitions'] and event(r,17,'federation_deferred','d')['private_to']==['d'], 'Former member receives private ongoing business')
    check(event(r,20,'federation_closed','a')['private_to']==['a'] and pool(after(r,20))==0, 'Undistributed winding-down pool')
    return {'restored_pending_relief_after':13,'terminal_sha256':persist(r,13),'closed_round':20}


def water(r):
    permit='water-009-a'; spring='spring-a'
    check(permit in menu(r,10,'c','accept_water_access'), 'Directed water consent unavailable')
    check(permit not in str(tr(r,10)['observations']['b']['watershed']), 'Private permit leaked')
    check(event(r,10,'water_access_ratified','c')['private_to']==['a','c'], 'Water access audience too broad')
    for n in range(1,len(r['turns'])+1):
        qty=after(r,n)['watershed']['springs'][spring]['storage'];check(0<=qty<=2,'Finite spring overdrawn')
    check(event(r,13,'field_harvested','c')['food']==9,'Consented draw failed to irrigate a real crop')
    check(event(r,15,'water_access_expired','a')['private_to']==['a','c'],'Expired permit scope widened')
    restore=event(r,18,'watershed_restored','a')
    check(restore['deltas']=={'timber':-3} and restore['ready_turn']==19 and restore['protected_until']==21, 'Unpaid or immediate dry-source recovery')
    check(before(r,18)['watershed']['springs'][spring]['storage']==after(r,18)['watershed']['springs'][spring]['storage']==0,
          'Booking restoration should not refill spring in the same turn')
    check(event(r,22,'field_harvested','a')['food']==9,'Recorded recovered spring did not supply a later crop')
    return {'restored_depleted_checkpoint_after':18,'terminal_sha256':persist(r,18),'restoration_event':restore['id']}


def freight(r):
    key='freight-008-a'
    e=event(r,12,'freight_rerouted','a')
    x=before(r,12)['transport']['freight'][key]
    y=after(r,12)['transport']['freight'][key]
    check(menu(r,12,'a','reroute_freight')==[key] and not menu(r,12,'b','reroute_freight'),'Sender and receiver have wrong legal authority')
    check(e['private_to']==['a','b'] and key not in tr(r,12)['observations']['d']['transport']['freight'], 'Reroute revealed to outsider')
    check(x['tile']==y['tile']==e['tile'] and x['food_reserved']==y['food_reserved']==4 and e['effort']==1, 'Reroute teleported or double charged held cargo')
    check(y['eta_turn']==12+sum(step['turns'] for step in y['route']['steps'])==25, 'ETA not derived from booked route')
    check(e['avoided_edge'] not in [step['id'] for step in y['route']['steps']], 'Closure not avoided by approved route')
    counts=Counter(e['kind'] for t in r['turns'] for e in t['events'] if e.get('freight')==key)
    check(counts['freight_dispatched']==counts['freight_rerouted']==counts['freight_delivered']==1, 'Duplicate freight accounting')
    check(event(r,25,'freight_delivered','b')['deltas']=={'food':4,'freight_food':-4},'Cargo did not credit exactly once')
    no_chart=freight_fixture(freight_scenario(public_detour=False))
    defer=event(no_chart,12,'transport_deferred','a')
    check(defer['reason_code']=='no_shared_alternative' and after(no_chart,12)['transport']['freight'][key]['food_reserved']==4,
          'Private geographic facts or state mutation leaked into forbidden detour')
    long=freight_fixture(freight_scenario(),reroute=False)
    short=freight_fixture(freight_scenario(closure_end=18),reroute=False)
    check(event(long,27,'freight_delivered','b') and event(short,22,'freight_delivered','b'), 'Wait counterfactual missing')
    return {'restored_in_transit_after':12,'terminal_sha256':persist(r,12),'deliveries':{'detour':25,'short_wait':22,'long_wait':27},'paired_no_chart_sha256':no_chart['replay_sha256']}


def service_continuity(r):
    from service_continuity_fixture import fixture, SITE, KEY
    control=fixture(one_sided=True)
    current=lambda rr,n:after(rr,n)['recovery']['sites'][SITE]
    check(current(r,10)['owner']==current(r,10)['administration']=='a', 'No prior civic office to interrupt')
    check(current(r,11)['owner']=='c' and current(r,11)['administration'] is None and current(r,11)['status']=='suspended',
          'Fictional map control improperly confers civil administration')
    check(KEY not in menu(r,12,'c','deliver_service_grant') and KEY in menu(r,16,'c','authorize_service_pass'),
          'Service pass not controlled by actual restored authority')
    permitted=event(r,16,'service_pass_authorized','c')
    grant=event(r,17,'service_grant_delivered','c')
    check(permitted['private_to']==grant['private_to']==['a','c'] and not tr(r,17)['observations']['d']['service_continuity']['clients'],
          'Sensitive displaced client information leaked')
    check(grant['transfers']=={'c':{'timber':-2},'a':{'shelter':1}},'Service improperly moves or duplicates stocks')
    origins=before(r,17)['society']['a']['cohorts']['a-hearth']; now=after(r,17)['society']['a']['cohorts']['a-hearth']
    check(now['shelter']==origins['shelter']+1 and after(r,17)['seats']['c']['population']==before(r,17)['seats']['c']['population'],
          'Civic service misclassified as transfers of people')
    check(KEY not in menu(control,17,'c','deliver_service_grant') and event(control,17,'service_continuity_deferred','c')['private_to']==['c'],
          'One-sided board negotiation supplied civil access')
    check(event(r,18,'service_client_withdrawn','a')['private_to']==['a','c'] and
          KEY not in tr(r,19)['observations']['c']['service_continuity']['clients'], 'Consented service persisted after withdrawal')
    return {'restored_suspended_site_after':11,'terminal_sha256':persist(r,11),'paired_no_joint_consent_sha256':control['replay_sha256'],
            'grant_round':17,'withdrawn_round':18}


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('government',type=Path);p.add_argument('federation',type=Path)
    p.add_argument('water',type=Path);p.add_argument('freight',type=Path);p.add_argument('--service',type=Path)
    a=p.parse_args();out={}
    cases=[('government',government),('federation',federation),('water',water),('freight',freight)]
    if a.service:cases.append(('service',service_continuity))
    for key,fn in cases:
        file=getattr(a,key);r=open_exact(file)
        out[key]={'artifact':file.name,'mode':'authored','replay_sha256':r['replay_sha256'],**fn(r)}
    print(json.dumps(out,indent=2,sort_keys=True))
