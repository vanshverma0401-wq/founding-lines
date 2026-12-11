from copy import deepcopy
from unittest import TestCase

import engine
from orders import model_grammar
from test_affordance_audit import record


class FieldWorkWindow(TestCase):
    def test_maturity_remains_visible_but_worker_restriction_is_explicit(self):
        replay=record()
        current,prior=({**replay['scenario'],'affordance_profile':v} for v in (2,1))
        c2,c1=(engine.prepare(d) for d in (current,prior))
        fourth=replay['turns'][3]
        w=deepcopy(fourth['before'])
        field='field-t-06-05'
        for workers in (0,1,12):
            w['seats']['a']['workers']=workers
            old,o=(engine.observe(c,w,'a',3) for c in (c1,c2))
            self.assertEqual(old['targets'],o['targets'])
            self.assertIn(field,o['targets']['harvest'])
            packet=o['affordances']['own_fields'][field]
            self.assertEqual(packet['labour_window'],{'available_workers':workers,
                'minimum_effort':1,'workable_if_allocated':workers>0})
            self.assertNotIn('labour_window',old['affordances']['own_fields'][field])
            self.assertIn('not necessarily workable',engine.prompt(o))
            self.assertNotIn('not necessarily workable',engine.prompt(old))
            self.assertEqual('harvest' in model_grammar(o,engine.allowed_orders(o)),workers>0)
            self.assertNotIn(field,engine.observe(c2,w,'b',3)['affordances']['own_fields'])

    def test_identical_gameplay_state_and_events_under_v2(self):
        replay=record(); cfg=engine.prepare({**replay['scenario'],'affordance_profile':2})
        w=engine.start(cfg)
        rows=[]
        for old in replay['turns']:
            row=engine.record(cfg,w,old['decisions'],old['turn']-1)
            self.assertEqual((row['after'],row['events']),(old['after'],old['events']))
            rows.append(row)
            w=row['after']
        r2=engine.make_replay(cfg,{s:'authored fixture' for s in engine.SEATS},rows,'scripted')
        self.assertTrue(engine.verify(r2))
        self.assertTrue(engine.verify(replay))
