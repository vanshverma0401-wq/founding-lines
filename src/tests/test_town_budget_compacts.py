from copy import deepcopy
from unittest import TestCase
import engine
from town_budget_compacts_fixture import fixture,A,C,FIRST,SECOND


class TownBudgetCompacts(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.r={k:fixture(k,15) for k in ('paid','declined','escrow','cancel')}

    def row(self,t,k='paid'):
        return self.r[k]['turns'][t-1]

    def event(self,t,kind,k='paid'):
        return [e for e in self.row(t,k)['events'] if e['kind']==kind]

    def case(self,t,key,k='paid'):
        return self.row(t,k)['after']['town_budget_compacts']['requests'][key]

    def test_succession_blocks_old_request_and_renewed_consent_pays(self):
        q=self.case(12,FIRST)
        self.assertEqual(q['mandates'],{'a':{'term':2,'delegate':'a-river'},'c':{'term':2,'delegate':'c-river'}})
        self.assertEqual(self.case(14,FIRST)['status'],'superseded')
        self.assertTrue(self.event(14,'works_compact_deferred'))
        self.assertFalse(self.event(14,'works_compact_paid'))
        self.assertEqual(self.case(15,SECOND)['mandates'],{'a':{'term':3,'delegate':'a-hearth'},'c':{'term':3,'delegate':'c-hearth'}})
        self.assertEqual(self.case(16,SECOND)['status'],'paid')
        [paid]=self.event(16,'works_compact_paid')
        self.assertEqual(paid['transfers'],{C:{'town_budget':-4},A:{'town_budget':4}})
        s=self.row(16)['after']['town_services']
        self.assertEqual((s[C]['cash'],s[C]['compact_out'],s[A]['cash']),(0,4,4))
        self.assertFalse(self.event(17,'works_compact_paid'))

    def test_grant_funds_real_shelter_not_same_command_without_consent(self):
        self.assertTrue(self.event(17,'town_shelter_reserved'))
        self.assertEqual(self.event(19,'town_shelter_opened')[0]['deltas'],{'shelter':2})
        def own(k):return self.row(19,k)['after']['settlement_development']['colonies'][A]['shelter']
        self.assertEqual((own('paid'),own('declined'),own('cancel'),own('escrow')),(6,4,4,4))
        for k in ('declined','cancel','escrow'):
            self.assertFalse(self.event(16,'works_compact_paid',k))
        self.assertEqual(self.case(16,SECOND,'cancel')['status'],'declined')
        self.assertEqual(self.row(16,'escrow')['after']['town_services'][C]['project']['reserved'],4)

    def test_outsider_lacks_id_and_counterparty_cannot_see_other_town_budget(self):
        row=self.row(16);obs=row['observations']
        self.assertEqual(obs['d']['town_budget_compacts']['requests'],{})
        self.assertNotIn(SECOND+'@'+C,obs['d']['targets']['grant_works_compact'])
        for s,other in [('a',C),('c',A)]:
            self.assertNotIn(other,obs[s]['town_services']['towns'])
        refusal=next(e for e in self.event(16,'works_compact_deferred') if e['seat']=='d')
        self.assertEqual(refusal['private_to'],['d']);self.assertNotIn('compact',refusal)

    def test_exact_resume_and_flag_refusal(self):
        r=self.r['paid'];c=engine.prepare(r['scenario'])
        for t in (12,14,15,16,17):
            self.assertEqual(engine.digest(engine.resume(c,r['turns'][:t])),self.row(t)['checkpoint_sha256'])
            self.assertEqual(fixture('paid',t)['replay_sha256'],r['replay_sha256'])
        bad=deepcopy(r['scenario']);bad.pop('town_services')
        with self.assertRaisesRegex(ValueError,'requires town_services, jurisdiction and diplomacy'):engine.prepare(bad)
