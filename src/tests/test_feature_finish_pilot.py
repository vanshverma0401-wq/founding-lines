import json
import unittest

from feature_finish_pilot import candidates,resolve,register


class FeatureFinishPilot(unittest.TestCase):
    def test_actual_selected_completion_and_nonselection_both_recorded(self):
        for case in candidates():
            _,item,o=case
            s=item['scope']
            exact=item['source']['turns'][s['round']-1]['decisions'][s['seat']]['action']
            for a,expected in [(exact,True),({**exact,'order':'none','target':''},False)]:
                decision,r,out=resolve(json.dumps(a),case)
                self.assertEqual(out[0]['completed_focal'],expected)
                self.assertEqual(out[0]['selected_focal'],expected)
                self.assertEqual(s['round'],len(r['turns']))
                self.assertEqual(decision,a)
                self.assertEqual(o['turn'],s['round'])

    def test_fixed_allocation_four_only(self):
        p=register({})
        self.assertEqual(p['generation_cap'],4)
        self.assertEqual({(r['case'],r['model']) for r in p['sessions']},
                         {(c,m) for c in range(2) for m in ('llama3.2','qwen2.5')})
