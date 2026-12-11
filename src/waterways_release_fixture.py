"""Authored A01 transshipment and A02 matched finite-water recovery."""
import argparse
from copy import deepcopy
from pathlib import Path

import engine as e
from chained_release_fixture import simulate
from watershed_fixture import PLAN as WATER_PLAN, A, C

RIVER='river:t-11-04@t-11-05'
ROAD='t-10-03@t-10-04'
SHIPMENT='freight-012-a'
SPRING='spring-a'
PERMIT='water-012-a'
SEEDS=(793124,829371)


def freight(seed, interrupted, fresh_survey=True):
    ports=['t-10-05','t-10-04','t-10-03','t-13-03']
    d=e.scenario_state(e.load_config(e.ROOT/'scenario-completion.json'))
    d.update(title='Private cargo through published transshipment sites',seed=seed,turns=28,
             extended=True,civic=True,affordance_profile=2,drought_turns=[],
             founding_positions={'a':'t-10-07','b':'t-13-03','c':'t-08-04','d':'t-17-10'},
             terrain_overrides={k:'plains' for k in [*ports,'t-10-07','t-10-06','t-08-04','t-09-04','t-17-10','t-12-04']},
             transport={'sea_tiles':['t-11-03','t-12-03'],'river_reaches':[{'from':'t-11-05','to':'t-11-04'}],
                        'public_water_tiles':['t-11-03','t-12-03','t-11-04','t-11-05'],
                        'public_port_sites':ports,'disruptions':[{'turn':16,'edge':RIVER}] if interrupted else []})
    p={
        1:{'a':('expand','t-10-06',2),'b':('build_port','t-13-03@t-13-04',3),'c':('expand','t-09-04',2)},
        2:{'a':('expand','t-10-05',2),'b':('build_port','t-13-03@t-12-03',3),'c':('expand','t-10-04',2)},
        3:{'a':('build_port','t-10-05@t-11-05',3),'b':('work_port','port-t-13-03',2),'c':('expand','t-10-03',2)},
        4:{'a':('work_port','port-t-10-05',2),'b':('work_port','port-t-13-03',2),'c':('build_port','t-10-04@t-11-04',3)},
        5:{'a':('work_port','port-t-10-05',2),'b':('scout','t-12-04',1),'c':('work_port','port-t-10-04',2)},
        6:{'a':('scout','t-10-05',1),'c':('work_port','port-t-10-04',2)},
        7:{'c':('build_port','t-10-03@t-11-03',3)},
        8:{'c':('work_port','port-t-10-03',2)},
        9:{'c':('work_port','port-t-10-03',2)},
       10:{'c':('build_road',ROAD,2)},
       11:{'c':('work_road',ROAD,2)},
       12:{'a':('offer_freight','port-t-10-05@port-t-13-03',0),'c':('work_road',ROAD,2)},
       13:{'a':('scout','t-10-05',1),'b':('scout','t-12-04',1)},
       14:{'b':('accept_freight',SHIPMENT,0)},
       15:{'c':('maintain_road',ROAD,1)},
       18:{'c':('maintain_road',ROAD,1)},
       21:{'c':('maintain_road',ROAD,1)},
    }
    if not fresh_survey:p[13].pop('b')
    return simulate(d,p,lambda *_:3,'multimodal-held' if interrupted else ('multimodal-clear' if fresh_survey else 'multimodal-stale'))


def spring(seed, restored):
    d=e.scenario_state(e.load_config(e.ROOT/'scenario-completion.json'))
    d.update(title='Common drought and finite-water restoration',seed=seed,turns=26,
             drought_turns=list(range(7,27)),extended=True,diplomacy=True,watershed_rights=True,
             terrain_overrides={'t-07-05':'plains','t-07-06':'plains'})
    p=deepcopy(WATER_PLAN)
    # The T6 harvest leaves just one unit before the matched drought starts.
    p[9]={'a':('tend',A,2),'c':('tend',C,2)}
    p[10]={'a':('tend',A,2),'c':('tend',C,2)}
    p.pop(11,None)
    p.pop(13,None)
    p[12]={'a':('offer_water_access','c@spring-a',0)}
    p[13]={'c':('accept_water_access',PERMIT,0)}
    p[14]={'a':('harvest',A,1),'c':('harvest',C,1)}
    p[15]={'a':('plant','t-07-04',2),'c':('plant','t-07-05',2)}
    for turn in (16,17):p[turn]={'a':('tend',A,2),'c':('tend',C,2)}
    p.pop(18,None)
    p[19]={'a':('offer_water_access','c@spring-a',0)}
    p[20]={'c':('accept_water_access','water-019-a',0)}
    if restored:p[20]['a']=('restore_watershed',SPRING,2)
    p[21]={'a':('harvest',A,1),'c':('harvest',C,1)}
    p.pop(22,None)
    return simulate(d,p,lambda *_:3,'spring-recharge' if restored else 'spring-no-recharge')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-dir',type=Path,required=True)
    args=parser.parse_args();args.output_dir.mkdir(parents=True,exist_ok=True)
    for seed in SEEDS:
        cases={'multimodal-clear':freight(seed,False),'multimodal-held':freight(seed,True),
               'multimodal-stale':freight(seed,False,False),'spring-control':spring(seed,False),
               'spring-restored':spring(seed,True)}
        for kind,replay in cases.items():
            path=args.output_dir/f'{kind}-{seed}.json'
            e.write(replay,path)
            print(path.name,replay['replay_sha256'])


if __name__=='__main__':
    main()
