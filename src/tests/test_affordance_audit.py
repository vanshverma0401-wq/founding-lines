"""Match the known crop opportunity denominator against a replay, not against eventual success."""
import unittest

import engine
from affordance_audit import audit, field_action


def record():
    cfg=engine.scenario_state(engine.load_config())
    cfg.update(turns=6,drought_turns=[],extended=True,affordance_profile=1)
    c=engine.prepare(cfg)
    w=engine.start(c);rows=[]
    plan={1:('plant','t-06-05',2),2:('tend','field-t-06-05',2),
          3:('tend','field-t-06-05',2),5:('harvest','field-t-06-05',1)}
    for i in range(c['turns']):
        d={}
        for s in engine.SEATS:
            kind,target,effort=plan.get(i+1,('none','',0)) if s=='a' else ('none','',0)
            d[s]={'source':'scripted','attempts':[],'action':{
                'order':kind,'target':target,'effort':effort,'farm':10-effort,'wood':2,
                'priority':'Authored audit fixture','statement':'Do not interpret as a model preference.'}}
        t=engine.record(c,w,d,i);w=t['after'];rows.append(t)
    return engine.make_replay(c,{s:'Authored fixture' for s in engine.SEATS},rows,'scripted')


class TestAudit(unittest.TestCase):
    def test_matching_reallocation_cannot_create_workers(self):
        a={'farm':4,'wood':1,'effort':0,'order':'none','target':''}
        result=field_action(a,'tend','field',2,adjust=True)
        self.assertEqual([result[k] for k in ('farm','wood','effort')],[3,0,2])
        self.assertEqual([a[k] for k in ('farm','wood','effort')],[4,1,0])
        self.assertIsNone(field_action(a,'harvest','field',6,adjust=True))
        out=field_action(a,'harvest','field',1)
        self.assertEqual([out[k] for k in ('farm','wood','effort')],[4,1,0])

    def test_actual_and_counterfactual_field_actions_are_separate(self):
        out=audit(record());f=out['field_executability']['harvest']
        self.assertEqual(f['unique_fields'],1)
        self.assertEqual(f['listed_field_rounds'],2)
        self.assertEqual(f['listed_seat_rounds'],2)
        self.assertEqual(f['actual_selected_outcomes'],{'field_harvested':1})
        self.assertEqual(f['fixed_labour_outcomes'],{'field_harvested':1,'insufficient_effort':1})
        self.assertEqual(f['minimal_reallocation_outcomes'],{'field_harvested':2})
        self.assertEqual(out['actual_flows']['field_harvested'],1)


if __name__=='__main__':unittest.main()
