from copy import deepcopy
import unittest

import engine as e
import guild_placements_fixture as f


def events(t,k):
    return [v for v in t['events'] if v['seat']=='a' and v['kind']==k]


class GuildIntegration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.staff=f.run(True);cls.foil=f.run(False)
        cls.a=cls.staff['turns'];cls.b=cls.foil['turns']

    def test_match_physical_workplace_and_willing_adult_cohort(self):
        tag=f.SITE+'@'+f.PERSON
        self.assertEqual(self.a[15]['observations']['a']['targets']['staff_toolworks'],[])
        q=self.a[16]['observations']['a']
        self.assertEqual(q['targets']['staff_toolworks'],[tag])
        self.assertEqual(q['guild_placements']['willing_local_households'][tag],'a-river')
        self.assertEqual(self.a[16]['observations']['b']['targets']['staff_toolworks'],[])
        p=self.a[16]['before']['generations']['a']['residents'][f.PERSON]
        self.assertEqual((p['place'],p['occupation']),(f.SITE,'artisan'))
        self.assertEqual(events(self.a[16],'guild_placement_staffed')[0]['deltas'],{'timber':-1})
        self.assertEqual(self.a[16]['after']['seats']['a']['workers'],self.b[16]['after']['seats']['a']['workers'])

    def test_real_guild_payroll_changes_wealth_and_unlocks_existing_financial_option(self):
        self.assertEqual(self.a[:16],self.b[:16])
        wins=events(self.a[18],'guild_payroll_paid')
        self.assertEqual(len(wins),1)
        craft=events(self.a[18],'goods_crafted')[0]
        self.assertEqual((craft['id'],craft['specialized_at']),(wins[0]['production_receipt'],f.SITE))
        self.assertEqual((wins[0]['treasury_delta'],wins[0]['savings_delta']),(-1,1))
        self.assertEqual(self.a[18]['before']['mobility']['a']['accounts']['a-river']['savings'],1)
        self.assertEqual(self.a[18]['after']['mobility']['a']['accounts']['a-river']['savings'],2)
        self.assertNotIn('a-river@grower',self.b[19]['observations']['a']['targets']['apprentice'])
        self.assertIn('a-river@grower',self.a[19]['observations']['a']['targets']['apprentice'])
        self.assertFalse(events(self.b[18],'guild_payroll_paid'))

    def test_no_recipe_or_contract_means_no_pay(self):
        self.assertFalse(events(self.a[19],'goods_crafted'))
        self.assertFalse(events(self.a[19],'guild_payroll_paid'))
        lapse=self.a[21];self.assertTrue(events(lapse,'development_interrupted'))
        self.assertTrue(events(lapse,'guild_placement_ended'))
        self.assertEqual(events(lapse,'goods_crafted')[0]['outputs'],{'tools':1})
        self.assertFalse(events(lapse,'guild_payroll_paid'))
        self.assertTrue(events(self.a[25],'guild_payroll_paid'))
        self.assertTrue(events(self.a[26],'guild_placement_ended'))
        self.assertTrue(events(self.a[27],'goods_crafted'))
        self.assertFalse(events(self.a[27],'guild_payroll_paid'))

    def test_credits_workers_and_replay_reconcile(self):
        def balance(x):
            return x['treasury']+x['cooperative']['escrow']+sum(q['savings'] for q in x['accounts'].values())
        for r in (self.staff,self.foil):
            c=e.prepare(r['scenario'])
            self.assertEqual(e.resume(c,r['turns'][:16]),r['turns'][15]['after'])
            self.assertTrue(e.verify(r))
            for row in r['turns']:
                for s,after in row['after']['mobility'].items():
                    self.assertEqual(balance(row['before']['mobility'][s]),balance(after))
                    self.assertEqual(row['before']['seats'][s]['workers']+
                          sum(q.get('deltas',{}).get('workers',0) for q in row['events'] if q['seat']==s),
                          row['after']['seats'][s]['workers'])
        for a,b in zip(self.a,self.b):
            self.assertEqual(a['after']['market'],b['after']['market'])
