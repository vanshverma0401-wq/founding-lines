import unittest

from feature_followthrough import plan_for,summary


class FollowThrough(unittest.TestCase):
    def test_cannot_replace_model_or_lengthen_current_scenario(self):
        origin={'original_qwen':{'sha256':'fixed'},'source_round':18}
        r={'scenario':{'turns':27}}
        p=plan_for(origin,r,{'weights':{'qwen2.5':{'sha256':'fixed'}}})
        self.assertEqual(len(p['seeds']),p['max_calls'])
        self.assertEqual(p['max_calls'],4)
        with self.assertRaises(ValueError):
            plan_for(origin,r,{'weights':{'qwen2.5':{'sha256':'other'}}})
        with self.assertRaises(ValueError):
            plan_for(origin,{'scenario':{'turns':20}},p['pins'])

    def test_cannot_credit_neighbor_or_a_different_field(self):
        f='field-t-05-11'
        row={'after':{'fields':{f:{'tile':'t-05-11','status':'growing','work_done':1}}},
             'events':[{'seat':'b','kind':'field_harvested','tile':'t-05-11'},
                       {'seat':'a','kind':'field_harvested','tile':'t-07-11'}]}
        self.assertFalse(summary(row,f,'a')['completed_same_field'])
        row['events'].append({'seat':'a','kind':'field_harvested','tile':'t-05-11'})
        self.assertTrue(summary(row,f,'a')['completed_same_field'])
