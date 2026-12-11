import unittest
from orders import interpret, OrderTargetError


class VisibleTargetContract(unittest.TestCase):
    def setUp(self):
        self.obs={'contacts':{'a':'Alderbank','b':'Stonewater','c':'Hidden Example'},
                  'targets':{'contact':['a','b'],'expand':['t-01-01']}}
        self.action={'order':'offer_food','target':'a','effort':7}

    def test_alias_and_id_identical(self):
        self.assertEqual(interpret(self.action,self.obs),
                         interpret({**self.action,'target':' Alderbank '},self.obs))
        self.assertEqual(self.action['target'],'a')

    def test_ambiguous_and_hidden_rejected(self):
        self.obs['contacts']['b']='alderbank'
        for name in ('Alderbank','Hidden Example','c'):
            with self.subTest(name=name), self.assertRaises(OrderTargetError):
                interpret({**self.action,'target':name},self.obs)
        self.assertEqual(interpret(self.action,self.obs)['target'],'a')

    def test_action_specific(self):
        with self.assertRaises(OrderTargetError):
            interpret({'order':'expand','target':'a'},self.obs)
        self.assertEqual(interpret({'order':'expand','target':'t-01-01'},self.obs)['target'],'t-01-01')
