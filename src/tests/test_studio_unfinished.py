from copy import deepcopy
import unittest
from timed_match import unfinished

class StudioUnfinished(unittest.TestCase):
    def test_advanced_ledgers_and_old_seals_are_distinct(self):
        legacy={'civic':{'cargo':{'c1':{'status':'traveling'}}}}
        self.assertEqual(unfinished(legacy)['civic.cargo'], {})
        advanced=deepcopy(legacy)
        advanced['watershed']={'permits':{'x':{'status':'active'},'y':{'status':'expired'}}}
        advanced['federation']={'charters':{'f':{'status':'active'}},'petitions':{'p':{'status':'pending'},'q':{'status':'granted'}}}
        receipt=unfinished(advanced)
        self.assertEqual(set(receipt['civic.cargo']),{'c1'})
        self.assertEqual(set(receipt['watershed.permits']),{'x'})
        self.assertEqual(set(receipt['federation.charters']),{'f'})
        self.assertEqual(set(receipt['federation.petitions']),{'p'})
        self.assertNotIn('federation.charters',unfinished(legacy))
