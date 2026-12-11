from copy import deepcopy
from unittest import TestCase
import engine
from federation_continuity_fixture import fixture, THREE, TWO, PET


class FederationContinuityEvidence(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.r={m:fixture(m,resume_at=14) for m in ('lapse','before','close','refuse','pending')}

    def row(self,m,turn):
        return self.r[m]['turns'][turn-1]

    def events(self,m,turn,kind):
        return [e for e in self.row(m,turn)['events'] if e['kind']==kind]

    def test_dated_vote_lapses_without_undoing_previously_booked_relief(self):
        prior=self.row('lapse',16)['after']['federation']['petitions'][PET]
        self.assertEqual((prior['status'],prior['approvals']),('pending',['c']))
        row=self.row('lapse',17)
        state=row['after']['federation']
        self.assertEqual(state['charters'][THREE]['membership']['c']['status'],'authority_retired')
        self.assertEqual((state['petitions'][PET]['status'],state['petitions'][PET]['approvals']),('expired',[]))
        self.assertEqual(self.events('lapse',17,'federation_approval_lapsed')[0]['private_to'],list('abc'))
        self.assertEqual(self.events('lapse',17,'federation_approval_lapsed')[0]['lapsed'],['c'])
        paid=self.events('before',16,'federation_relief_paid')
        self.assertEqual([e['deltas'] for e in paid],[{'food':3,'federation_pool':-3}])
        self.assertEqual(self.row('before',17)['after']['federation']['petitions'][PET]['status'],'granted')
        self.assertFalse(self.events('before',17,'federation_approval_lapsed'))
        self.assertFalse(self.events('lapse',17,'federation_relief_paid'))

    def test_same_turn_authority_loss_precedes_dues_and_refunds_only_recorded_contributors(self):
        before=self.row('close',14)['after']['federation']['charters'][TWO]
        self.assertEqual(before['pool'],8)
        row=self.row('close',15)
        closed=row['after']['federation']['charters'][TWO]
        self.assertEqual((closed['status'],closed['pool'],closed['next_due']),('authority_closed',0,None))
        self.assertEqual(closed['authority_refunds'],{'a':4,'c':4})
        self.assertFalse(self.events('close',15,'federation_dues_paid'))
        event=self.events('close',15,'federation_authority_closed')[0]
        self.assertEqual(event['private_to'],['a','c'])
        self.assertEqual(sum(event['distribution'].values())+event['deltas']['federation_pool'],0)
        self.assertEqual(row['after']['politics']['charters']['c']['controller'],'a')
        self.assertIn('b',self.row('close',16)['observations']['a']['targets']['invite_federation'])
        self.assertEqual(self.row('close',17)['after']['federation']['charters']['fed-016-ab']['ratified'],['a','b'])

    def test_refused_and_impossible_old_invites_cannot_draft_a_successor(self):
        old=self.row('refuse',10)['after']['federation']['charters'][TWO]
        self.assertEqual((old['status'],old['pool']),('refused',0))
        item=self.row('pending',12)['after']['federation']['charters'][TWO]
        self.assertEqual((item['status'],item['pool'],item['ratified']),('authority_expired',0,['a']))
        self.assertFalse(self.events('pending',12,'federation_started'))
        self.assertEqual(self.events('pending',12,'federation_authority_expired')[0]['private_to'],['a','c'])

    def test_outsider_and_former_authority_do_not_get_private_affordances(self):
        row=self.row('lapse',18)
        for s in ('c','d'):
            section=row['observations'][s]
            self.assertNotIn(THREE,section['federation']['charters'])
            self.assertNotIn(PET,section['federation']['petitions'])
            self.assertNotIn(PET,section['targets']['approve_federation'])
        self.assertEqual(row['decisions']['c']['source'],'inactive')
        [fail]=self.events('lapse',18,'federation_deferred')
        self.assertEqual(fail['private_to'],['d'])
        self.assertNotIn(PET,fail.get('reason',''))

    def test_exact_resume_prefix_compatibility_and_profile_validation(self):
        for name in ('lapse','close','pending'):
            result=self.r[name]
            self.assertEqual(fixture(name)['replay_sha256'],result['replay_sha256'])
            for n in (12,15,17):
                restored=engine.resume(engine.prepare(result['scenario']),result['turns'][:n])
                self.assertEqual(engine.digest(restored),result['turns'][n-1]['checkpoint_sha256'])
        no=deepcopy(self.r['lapse']['scenario']);no.pop('politics')
        with self.assertRaisesRegex(ValueError,'requires federation and politics'):engine.prepare(no)
        bad=deepcopy(self.r['lapse']['scenario']);bad['federation_continuity']=True
        with self.assertRaisesRegex(ValueError,'version 1'):engine.prepare(bad)
        legacy=fixture('close',profile=False)
        state=legacy['turns'][14]['after']['federation']
        self.assertNotIn('continuity',state)
        self.assertNotEqual(state['charters'][TWO]['status'],'authority_closed')
