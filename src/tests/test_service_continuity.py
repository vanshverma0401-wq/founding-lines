from copy import deepcopy
from unittest import TestCase
import service_continuity as rules
import engine
from service_continuity_fixture import fixture, SITE, KEY


class ContinuityTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.r=fixture();cls.denied=fixture(one_sided=True)

    def row(self,n):return self.r['turns'][n-1]

    def test_actual_civic_authority_holds_after_control_change_and_restore(self):
        old=self.row(10)['after']['recovery']['sites'][SITE]
        self.assertEqual((old['owner'],old['administration'],old['status']),('a','a','served'))
        changed=self.row(11)['after']['recovery']['sites'][SITE]
        self.assertEqual((changed['owner'],changed['administration'],changed['status']),('c',None,'suspended'))
        self.assertEqual(changed['delegates_location'],'t-06-04')
        self.assertNotIn(KEY,self.row(12)['observations']['c']['targets']['deliver_service_grant'])
        self.assertEqual(self.row(15)['after']['recovery']['sites'][SITE]['administration'],'c')
        self.assertFalse(self.row(16)['observations']['c']['service_continuity']['clients'][KEY]['access_available'])
        self.assertIn(KEY,self.row(16)['observations']['c']['targets']['authorize_service_pass'])
        self.assertTrue(self.row(17)['observations']['c']['service_continuity']['clients'][KEY]['access_available'])

    def test_real_stocks_receipt_and_people_accounts_are_distinct(self):
        r=self.row(17);events=[e for e in r['events'] if e['kind']=='service_grant_delivered']
        self.assertEqual(len(events),1)
        e=events[0]
        self.assertEqual(e['transfers'],{'a':{'shelter':1},'c':{'timber':-2}})
        self.assertEqual(e['private_to'],['a','c'])
        before=r['before']['society']['a']['cohorts']['a-hearth']; after=r['after']['society']['a']['cohorts']['a-hearth']
        self.assertEqual(after['shelter'],before['shelter']+1)
        c=r['before']['seats']['c']['timber'];d=r['after']['seats']['c']['timber']
        production=next(e['timber'] for e in r['events'] if e['seat']=='c' and e['kind']=='production')
        self.assertEqual(d,c+production-2)
        self.assertEqual(r['before']['seats']['c']['population'],r['after']['seats']['c']['population'])
        prior=r['before']['generations']['a']['residents']; after_res=r['after']['generations']['a']['residents']
        self.assertTrue(set(prior)<=set(after_res))
        arrivals=set(after_res)-set(prior)
        self.assertEqual(len(arrivals),1)
        self.assertEqual(after_res[arrivals.pop()]['place'],'home-a')
        growth=[e for e in r['events'] if e['kind']=='household_arrival' and e['seat']=='a']
        self.assertEqual([e['deltas'] for e in growth],[{'population':1}])
        self.assertEqual(e['deltas'],{'timber':-2})  # Only civic stock debit, no population transfer.
        self.assertEqual(self.denied['turns'][16]['after']['seats']['a']['population'],
                         self.denied['turns'][16]['before']['seats']['a']['population'])
        c_pass=r['after']['service_continuity']['clients'][KEY]['pass']
        self.assertEqual(c_pass,{'admin':'c','term':11})

    def test_one_sided_peace_does_not_restore_right_and_withdrawal_controls_visibility(self):
        bad=self.denied['turns'][16]
        self.assertEqual(bad['after']['recovery']['sites'][SITE]['administration'],'c')
        self.assertNotIn(KEY,bad['observations']['c']['targets']['deliver_service_grant'])
        self.assertTrue(any(e['kind']=='service_continuity_deferred' for e in bad['events']))
        for n in (9,11,17,19):
            self.assertEqual(self.row(n)['observations']['d']['service_continuity']['clients'],{})
        self.assertNotIn(KEY,self.row(19)['observations']['c']['service_continuity']['clients'])
        self.assertEqual(self.row(22)['after']['service_continuity']['clients'][KEY]['status'],'withdrawn')
        self.assertEqual(len(self.row(22)['after']['service_continuity']['grants']),2)

    def test_term_change_drops_old_pass_and_stock_cannot_overdraw(self):
        r=self.row(17);w=deepcopy(r['before']);out=deepcopy(w);events=[];n=r['turn']
        obs=r['observations']; order={'c':{'order':'deliver_service_grant','target':KEY,'effort':1}}
        def ev(kind,seat,text,**kw):events.append(kind)
        out['seats']['c']['timber']=1
        rules.advance(w,out,order,obs,n-1,ev)
        self.assertEqual(out['seats']['c']['timber'],1)
        self.assertIn('service_continuity_deferred',events)
        events.clear();out=deepcopy(w);out['recovery']['sites'][SITE]['since']+=1
        rules.advance(w,out,order,obs,n-1,ev)
        self.assertIn('service_pass_lapsed',events)
        self.assertNotIn('service_grant_delivered',events)

    def test_exact_restart_and_recovery_legacy(self):
        import json
        p=engine.ROOT/'replays'/'scripted-recovery.json'
        self.assertTrue(engine.verify(json.loads(p.read_text())))
        c=engine.prepare(self.r['scenario'])
        for n in (11,15,17,22):
            restored=engine.resume(c,self.r['turns'][:n])
            self.assertEqual(engine.digest(restored),self.row(n)['checkpoint_sha256'])
