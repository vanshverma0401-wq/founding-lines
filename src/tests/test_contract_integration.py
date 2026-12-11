from unittest import TestCase
from contracts_fixture import run
from society_fixture import fixture
import engine

class TermsActuallySettle(TestCase):
    def test_goods_amounts_from_accepted_terms_not_default(self):
        replay=run()
        state=replay['turns'][-1]['after']['civic']['cargo']
        self.assertEqual((state['offer-008-c']['food'],state['offer-008-c']['timber'],state['offer-008-c']['status']),(6,3,'failed'))
        self.assertEqual((state['offer-010-a']['food'],state['offer-010-a']['timber'],state['offer-010-a']['status']),(8,4,'delivered'))
        self.assertEqual([x['terms'] for x in replay['turns'][7]['events'] if x['kind']=='offer_posted'],[{'food':6,'timber':3}])
        self.assertTrue(engine.verify(replay))
    def test_due_dates_and_booked_pair_sum(self):
        r=fixture(True)
        obs=r['turns'][7]['observations']['a']
        self.assertIn('c@2:3',obs['targets']['offer_covenant'])
        self.assertEqual(r['turns'][8]['after']['diplomacy']['covenants']['covenant-008-a']['due'],[10,11,12])
        ev=next(x for x in r['turns'][9]['events'] if x['kind']=='covenant_fulfilled')
        self.assertEqual(ev['transfers'],{'a':{'food':-2},'c':{'food':2}})
        self.assertEqual(r['turns'][11]['after']['diplomacy']['covenants']['covenant-008-a']['status'],'withdrawn')
