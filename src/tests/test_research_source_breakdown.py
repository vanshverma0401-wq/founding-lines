"""Acceptance regression for the source-accounting fields consumed by the viewer."""
import unittest

import research_metrics as metrics


class ResearchSourceBreakdown(unittest.TestCase):
    def test_model_manual_fallback_authored_and_caretaker_are_distinct(self):
        world={'seats':{'a':{'food':16,'population':14,'workers':12}}}
        orders=[('model','accepted','preferred'),('manual-external','accepted','preferred'),
                ('fallback','deadline_missed','preferred'),('scripted',None,'preferred'),
                ('inactive','eliminated','preferred'),('model','rejected','preferred'),
                ('model','accepted','not-in-the-menu')]
        turns=[]
        for n,(source,clock,target) in enumerate(orders,1):
            decisions={'a':{'source':source,'clock_status':clock,
                            'action':{'order':'expand','target':target,'farm':8,'wood':2,'effort':2}}}
            observations={'a':{'targets':{'expand':['preferred']} if source!='inactive' else {}}}
            turns.append(dict(turn=n,after=world,decisions=decisions,observations=observations,events=[]))
        d={'seats':{'a':{'policy':'Fixture label'}},'mode':'timed-models','turns':turns}
        report=metrics.compare([d]); x=report['runs'][0]['seats']['a']
        self.assertEqual(report['source_breakdown'],1)
        self.assertEqual((x['windows_with_decision'],x['chosen']['expand'],x['available_windows']['expand']),(7,7,6))
        self.assertEqual(x['accepted_windows'],{'automatic':2,'manual':1})
        self.assertEqual(x['accepted_chosen'],{'expand':3})
        self.assertEqual(x['accepted_available_windows'],{'expand':3})
        self.assertEqual(x['accepted_selected_in_menu'],{'expand':2})
        self.assertEqual(x['accepted_automatic_chosen'],{'expand':2})
        self.assertEqual(x['accepted_automatic_selected_in_menu'],{'expand':1})
        self.assertEqual(x['accepted_manual_available_windows'],{'expand':1})
        self.assertEqual(x['accepted_manual_selected_in_menu'],{'expand':1})
        self.assertEqual([x[key]['expand'] for key in ('fallback_chosen','scripted_chosen','inactive_chosen')],[1,1,1])
        self.assertEqual(x['accepted_labor_total']['farm'],24)

    def test_agreed_rotations_balance_seats_not_founding_chart_neighbors(self):
        replay={'scenario_sha256':'same','scenario':{'economic_play':{'public_land_charts':[
            {'parties':['a','c']},{'parties':['b','d']}]}}}
        x=metrics.planned_neighbor_balance([replay])
        self.assertTrue(x['each_model_once_per_seat'])
        self.assertFalse(x['founding_chart_neighbors_balanced'])
        self.assertEqual(x['founding_chart_pair_counts'],{'AB':0,'AC':2,'AD':2,'BC':2,'BD':2,'CD':0})

    def test_legacy_real_model_or_manual_still_attributed_without_clock(self):
        self.assertEqual(metrics.accepted_choice('local-models',{'source':'model'}),'automatic')
        self.assertEqual(metrics.accepted_choice('manual-relay',{'source':'manual-external'}),'manual')
        self.assertIsNone(metrics.accepted_choice('scripted',{'source':'scripted'}))
        self.assertIsNone(metrics.accepted_choice('timed-models',{'source':'model'}))


if __name__=='__main__':
    unittest.main()
