"""The new opt-ins can coexist without changing the sealed baseline."""
from pathlib import Path
from unittest import TestCase
import engine


def compatibility_prefix():
    base=engine.scenario_state(engine.load_config(engine.ROOT/'scenario-studio-release-acceptance.json'))
    base.update(affordance_profile=3, portable_guild_jobs=True, resident_mentorship=True,
                guild_advancement=True,town_services={'fault_turns':[3]},municipal_customs=1,
                peace_renewal=1,service_continuity=True,service_works=True,barter_collateral=1,choice_text_v2=True,
                bounded_choice_notes=True,civic_appeal=1,archive_succession=True,farm_work_orders=True,
                federation=True,federation_continuity=1,finite_federation=1,town_pantry=True,
                resource_extraction_order='mirrored_study_v1',town_budget_compacts=1,town_tuition=True,network_endowment=True,town_care=1)
    base['transport'].update(reserve_freight=True,workshop_freight=True,workshop_recall=True)
    base['infrastructure']['yard_repair']=True
    cfg=engine.prepare(base)
    w=engine.start(cfg); turns=[]
    for i in range(8):
        if i==4:w=engine.resume(cfg,turns)
        ds={}
        for seat in engine.SEATS:
            o=engine.observe(cfg,w,seat,i)
            a=dict(order='none',target='',farm=o['own']['workers'],wood=0,effort=0,priority='',statement='')
            engine.validate(a,o)
            ds[seat]={'source':'scripted','attempts':[],'action':a}
        r=engine.record(cfg,w,ds,i);turns.append(r);w=r['after']
    replay=engine.make_replay(cfg,{s:'Scripted compatibility' for s in engine.SEATS},turns,'scripted')
    if not engine.verify(replay):raise AssertionError('Compatibility replay failed verification')
    return replay


class OutcomeProfileCompatibility(TestCase):
    def test_exact_replay_prefix_with_joint_opt_in_and_no_model(self):
        r=compatibility_prefix()
        self.assertFalse(r['complete'])
        self.assertEqual(len(r['turns']),8)
        for row in r['turns']:
            for o in row['observations'].values():
                for section in ('peace_renewal','service_works','municipal_customs','town_services','archive_succession','civic_appeal','farm_work_orders','town_care','network_endowment'):
                    self.assertIn(section,o)
                self.assertTrue(o['guild_placements']['advancement'])
                self.assertTrue(o['transport']['reserve_freight'])
                self.assertTrue(o['infrastructure']['yard_repair'])


if __name__=='__main__':
    import sys
    path=Path(sys.argv[1])
    replay=compatibility_prefix()
    engine.write(replay,path)
    print(replay['replay_sha256'])
