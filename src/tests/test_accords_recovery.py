import unittest
from accords_fixture import fixture as accord
from recovery_fixture import fixture as recovery


class CooperativeCivicEvidence(unittest.TestCase):
    def test_pool_review_no_outsider_or_new_food(self):
        r=accord()
        turn9=r['turns'][8];turn11=r['turns'][10]
        pool=turn9['after']['accords']['projects']['accord-007-abc']
        self.assertEqual(pool['ratified'],list('abc'))
        self.assertEqual(pool['pool'],0)
        self.assertEqual(pool['paid'],6)
        self.assertEqual(pool['built_turn'],9)
        p=turn11['after']['accords']['petitions']['petition-010-c']
        self.assertEqual(p['reviewers'],['b'])
        self.assertFalse(turn11['observations']['d']['accords']['projects'])
        self.assertFalse(turn11['observations']['d']['accords']['petitions'])
        self.assertEqual(turn11['after']['accords']['projects']['accord-007-abc']['pool'],0)
        self.assertEqual([x['deltas'] for x in turn11['events'] if x['kind']=='accord_relief_granted'],[{'food':2}])

    def test_durable_pact_and_civilian_continuity(self):
        r=recovery()
        def s(turn):
            return r['turns'][turn-1]['after']['recovery']['sites']['t-06-06']
        self.assertEqual((s(8)['owner'],s(8)['administration']),('a','a'))
        self.assertEqual((s(9)['owner'],s(9)['administration']),('c',None))
        self.assertEqual(s(9)['delegates_location'],'t-06-04')
        self.assertEqual(s(10)['completion'],12)
        self.assertIsNone(s(11)['administration'])
        self.assertEqual(s(12)['administration'],'c')
        self.assertEqual(r['turns'][10]['after']['treaties'][-1]['parties'],['a','c'])
        self.assertIn('recovery_pact_ratified',[x['kind'] for x in r['turns'][10]['events']])
        self.assertEqual(s(15)['status'],'reopened')
