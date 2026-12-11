"""A10 conflict and recovery: the same contest taken or defended, then displacement, peace and restored service.

a recruits and trains a group (rounds 1-3), walks it onto t-06-06 (rounds 4-5), claims t-06-05 and
t-06-06 (rounds 6-7), places its civilian delegation at t-06-06 (8), registers its a-hearth
household there (9) and serves it once (10). c's group marches from home to t-06-07 (rounds 1-7)
and contests t-06-06 in round 11.
  taken      a's group is on the tile but not on guard: c wins, administration lapses and the
             delegation goes home. c moves its group in (12), funds recovery (13), a and c confirm
             a recovery pact (13 and 14), services reopen under c (15), c admits and serves a's
             household (16-17), and a later contest by c of a's t-06-05 (18) is barred
  defended   a puts its group on guard in round 11 and the contest fails; c offers a treaty (12),
             a accepts (13), a serves its own household again (14), and c's later contest (18) is barred
  one_sided  as taken, except c never confirms the pact (14): no peace, no admission for a's
             household, and c's round-18 contest takes t-06-05
taken and defended are the same game up to round 10; taken and one_sided up to round 13.
Scripted orders only.
"""
from pathlib import Path

import engine as e

ARMS = ('taken', 'defended', 'one_sided')
SITE, OTHER, HOME = 't-06-06', 't-06-05', 't-06-04'
CLIENT = SITE + '@a-hearth'
GUARD, RAID = 'group-a-001', 'group-c-001'
CONTEST, CONFIRM, LATER = 11, 14, 18


def plans(arm):
    plan = {1: {'a': ('recruit', HOME, 3), 'c': ('recruit', 't-06-11', 3)},
            2: {'a': ('train', GUARD, 2), 'c': ('train', RAID, 2)},
            3: {'a': ('train', GUARD, 2), 'c': ('train', RAID, 2)},
            4: {'a': ('move', GUARD + '@' + OTHER, 1), 'c': ('move', RAID + '@t-06-10', 1)},
            5: {'a': ('move', GUARD + '@' + SITE, 1), 'c': ('move', RAID + '@t-06-09', 1)},
            6: {'a': ('expand', OTHER, 2), 'c': ('move', RAID + '@t-06-08', 1)},
            7: {'a': ('expand', SITE, 2), 'c': ('move', RAID + '@t-06-07', 1)},
            8: {'a': ('assign_delegation', SITE, 1)},
            9: {'a': ('register_service_client', CLIENT, 1)},
            10: {'a': ('deliver_service_grant', CLIENT, 1)},
            CONTEST: {'c': ('contest', RAID + '@' + SITE, 3)}}
    if arm == 'defended':
        plan[CONTEST]['a'] = ('guard', GUARD, 1)
        plan[12] = {'c': ('offer_treaty', 'a', 0)}
        plan[13] = {'a': ('accept', 'offer-012-c', 0)}
        plan[14] = {'a': ('deliver_service_grant', CLIENT, 1)}
        plan[LATER] = {'c': ('contest', RAID + '@' + SITE, 3)}
        return plan
    plan[12] = {'c': ('move', RAID + '@' + SITE, 1)}
    plan[13] = {'c': ('fund_recovery', SITE, 2), 'a': ('confirm_recovery_pact', 'c', 0)}
    if arm == 'taken':
        plan[CONFIRM] = {'c': ('confirm_recovery_pact', 'a', 0)}
    plan[16] = {'c': ('authorize_service_pass', CLIENT, 0)}
    plan[17] = {'c': ('deliver_service_grant', CLIENT, 1)}
    plan[LATER] = {'c': ('contest', RAID + '@' + OTHER, 3)}
    return plan


def config(turns=20):
    data = e.scenario_state(e.load_config(e.ROOT / 'scenario-completion.json'))
    data.update(title='Riven Vale • Conflict and recovery', turns=turns, drought_turns=[], extended=True,
                recovery=True, society=True, jurisdiction=True, generations=True, service_continuity=True)
    return e.prepare(data)


def run(arm, resume_at=None):
    if arm not in ARMS:
        raise ValueError('Unknown conflict recovery arm')
    cfg = config()
    world = e.start(cfg)
    plan = plans(arm)
    rows = []
    for i in range(cfg['turns']):
        if resume_at == i:
            world = e.resume(cfg, rows)
        ds = {}
        for s in e.SEATS:
            order, target, effort = plan.get(i + 1, {}).get(s, ('none', '', 0))
            n = world['seats'][s]['workers']
            farm = min(8, n - effort)
            ds[s] = {'source': 'scripted', 'attempts': [], 'action': dict(
                order=order, target=target, effort=effort, farm=farm, wood=n - farm - effort,
                priority='Authored conflict recovery', statement='Scripted proof of conflict and recovery rules, not model behavior.')}
        row = e.record(cfg, world, ds, i)
        rows.append(row)
        world = row['after']
    replay = e.make_replay(cfg, {s: 'Authored conflict recovery' for s in e.SEATS}, rows, 'scripted', {'case': arm})
    e.verify(replay)
    return cfg, replay


if __name__ == '__main__':
    import argparse
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output-dir', type=Path, required=True)
    a = p.parse_args()
    a.output_dir.mkdir(parents=True, exist_ok=True)
    for arm in ARMS:
        _, r = run(arm)
        f = a.output_dir / f'conflict-recovery-{arm}.json'
        e.write(r, f)
        print(f.name, r['replay_sha256'])
