"""Independent legality, authority, census and exact checkpoint proof for a dated return."""
import json
import unittest

from a03_roundtrip_fixture import fixture, SEEDS, MIGRANT, OUTBOUND, RETURN, PROPOSAL
from completion_contract_audit import check_inventory
import engine
import generations


class RoundTrip(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.runs={(seed,refused):fixture(seed,refused) for seed in SEEDS for refused in (False,True)}

    def test_one_host_choice_changes_custody_fees_and_future_lifespan_location(self):
        for seed in SEEDS:
            yes,no=(self.runs[seed,b] for b in (False,True))
            due=PROPOSAL+2
            self.assertEqual(yes['turns'][:due-1],no['turns'][:due-1])
            y,n=(x['turns'][due-1]['decisions'] for x in (yes,no))
            self.assertEqual([s for s in engine.SEATS if y[s]!=n[s]],['a'])
            self.assertEqual(y['a']['action']['order'],'none')
            self.assertEqual(n['a']['action']['order'],'cancel_migration')
            for refused,r in ((False,yes),(True,no)):
                outgoing,proposed,accepted,last=(r['turns'][n-1] for n in (8,PROPOSAL,PROPOSAL+1,due))
                shock=r['turns'][20]
                exits=[x for x in shock['events'] if x['seat']=='a' and x['kind']=='resident_departed']
                self.assertEqual(len(exits),2)
                self.assertTrue(all(x['destination']=='outside-map' and x['resident']!=MIGRANT for x in exits))
                before=accepted['before']
                self.assertEqual(before['seats']['a']['open_lodging'],2)
                self.assertTrue(all(x['missing']==0 and x['strain']<=1 for x in before['society']['a']['cohorts'].values()))
                first=outgoing['after']['generations']['c']['residents'][MIGRANT]
                self.assertEqual((first['origin_seat'],first['birth_index'],first['place']),('a',-5,'home-c'))
                self.assertIn(MIGRANT+'@a',proposed['observations']['c']['targets']['propose_migration'])
                self.assertIn(RETURN+'@a-hearth',accepted['observations']['a']['targets']['accept_migration'])
                self.assertTrue(any(ev['kind']=='migration_deferred' and ev['seat']=='b' and ev['private_to']==['b']
                                    for ev in accepted['events']))
                self.assertEqual(accepted['after']['migration']['requests'][RETURN]['due_turn'],due)
                self.assertIn(RETURN,last['observations']['a']['targets']['cancel_migration'])
                host='c' if refused else 'a'
                person=last['after']['generations'][host]['residents'][MIGRANT]
                self.assertEqual(generations.age_group(person,due),'adult')
                self.assertEqual((person['origin_seat'],person['origin_cohort'],person['origin_site'],person['birth_index']),
                                 ('a','a-hearth','home-a',-5))
                self.assertEqual([(x['from'],x['to']) for x in person['migration_lineage']],
                                 [('a','c')] if refused else [('a','c'),('c','a')])
                q=last['after']['migration']['requests'][RETURN]
                self.assertEqual((q['status'],q['timber_escrow'],q.get('timber_spent',0),q.get('host_food_paid',0)),
                                 ('cancelled',0,0,0) if refused else ('completed',0,1,2))
                ev=[x for x in last['events'] if x.get('request')==RETURN]
                if refused:
                    self.assertEqual([(x['kind'],x['seat'],x['deltas'],x['private_to']) for x in ev],
                                     [('migration_cancelled','c',{'timber':1},['a','c'])])
                else:
                    self.assertEqual([(x['kind'],x['seat'],x['deltas']['population'],x['deltas'].get('food',0),x['private_to']) for x in ev],
                                     [('migration_departed','c',-1,0,['a','c']),('migration_arrived','a',1,-2,['a','c'])])
                terminal=[(t['turn'],x['kind'],x['seat']) for t in r['turns'][due:] for x in t['events']
                          if x.get('resident')==MIGRANT and x['kind'] in ('resident_aged','vital_lifespan_ended')]
                self.assertEqual(terminal,[(27,'resident_aged',host),(51,'vital_lifespan_ended',host)])

    def test_identity_accounting_audience_and_restart(self):
        for r in self.runs.values():
            c=engine.prepare(r['scenario'])
            births,exits=set(),set()
            for t in r['turns']:
                before,after=t['before'],t['after']
                check_inventory(t,engine.SEATS,c['rules'])
                def people(w):
                    out={}
                    for s in engine.SEATS:
                        p=w['generations'][s]['residents']
                        self.assertFalse(set(p)&out.keys())
                        self.assertEqual(len(p),w['seats'][s]['population'])
                        for cohort,g in w['society'][s]['cohorts'].items():
                            self.assertEqual(g['population'],sum(x['cohort']==cohort for x in p.values()))
                        out.update({key:s for key in p})
                    return out
                a,b=people(before),people(after)
                arrived=set();departed=set();moved={}
                for ev in t['events']:
                    eid,kind=ev.get('resident'),ev['kind']
                    if kind=='vital_birth':
                        self.assertNotIn(eid,births)
                        births.add(eid)
                    if kind=='vital_lifespan_ended':
                        self.assertNotIn(eid,exits)
                        exits.add(eid)
                    if kind in ('resident_arrived','vital_birth'):
                        arrived.add(eid)
                    if kind in ('resident_departed','vital_lifespan_ended'):
                        departed.add(eid)
                    if kind=='migration_arrived':
                        moved[eid]=ev['seat']
                    if ev.get('request') in (OUTBOUND,RETURN):
                        self.assertEqual(ev['private_to'],['a','c'])
                self.assertEqual(b.keys()-a.keys(),arrived-departed)
                self.assertEqual(a.keys()-b.keys(),departed-arrived)
                self.assertEqual({pid:b[pid] for pid in a.keys()&b.keys() if a[pid]!=b[pid]},moved)
                for s,obs in t['observations'].items():
                    for q in obs['migration']['requests'].values():
                        self.assertIn(s,(q['source'],q['host']))
                    if s in ('b','d'):
                        self.assertNotIn(MIGRANT,json.dumps(obs['migration']))
                        self.assertFalse(any(RETURN in str(obs['targets'][k]) for k in ('accept_migration','cancel_migration')))
            self.assertGreater(len(births),0)
            self.assertGreater(len(exits),0)
            for n in (7,PROPOSAL+1,50):
                w=json.loads(json.dumps(engine.resume(c,r['turns'][:n])))
                self.assertEqual(engine.digest(w),r['turns'][n-1]['checkpoint_sha256'])
                for old in r['turns'][n:]:
                    replay=engine.record(c,w,old['decisions'],old['turn']-1)
                    self.assertEqual(replay,old)
                    w=replay['after']


if __name__=='__main__':
    unittest.main()
