"""A08 scripted proof: one town chooses between schooling, a skilled migrant and a ceremony.

Seats a and c both build a Learning House. a schools resident-a-0001 as an artisan and, in round
10, offers to send her to c. c funds a council shelter program so it has room for her. In round
11 c makes one investment, and that one decision is the only difference between the arms:

  school   - enroll its own adult, resident-c-0001, as an artisan.
  migrant  - accept a's artisan into the c-hearth household (she arrives in round 12).
  ceremony - commission a work for the c-hearth household (a gathering follows in round 14).

Every seat then submits the same orders in every arm (only the farm and wood split follows each
town's workforce). For c these are two school lessons, a gathering, a mentorship of
resident-c-0001 by the migrant, preserving that trade in c's archive, and, after both artisans
have aged out (round 27), training resident-c-0017 from the archive. Each order works only
where the chosen investment allows it. c's farm work drops in rounds 7-9, the same in every
arm, so its households miss one meal in round 9 and do not grow into the new shelter at once.
"""
import engine as e

ARMS = ('school', 'migrant', 'ceremony')
TURNS = 32
FORK = 11
PUPIL = 'resident-c-0001'
MIGRANT = 'resident-a-0001'
SUCCESSOR = 'resident-c-0017'
MOVE = 'move-a-c-010'
MENTORSHIP = 'mentor-c-015'
ARCHIVE = 'succession-c-artisan'
COURSE = 'successor-c-028'
WORK = 'work-c-hearth'
COUNCIL = 'council-c-006'
INVEST = {
    'school': ('enroll_occupation', PUPIL + '@artisan', 2),
    'migrant': ('accept_migration', MOVE + '@c-hearth', 0),
    'ceremony': ('commission_art', 'c-hearth', 2),
}
STUDY = {1: ('begin_study', 'learning_house', 2), 2: ('work_study', 'learning_house', 2),
         3: ('work_study', 'learning_house', 2), 4: ('work_study', 'learning_house', 2)}
PLAN = {
    'a': {**STUDY, 5: ('scout', 't-06-06', 1), 6: ('scout', 't-06-09', 1),
          7: ('enroll_occupation', MIGRANT + '@artisan', 2), 8: ('teach_occupation', MIGRANT, 2),
          9: ('teach_occupation', MIGRANT, 2), 10: ('propose_migration', MIGRANT + '@c', 1)},
    'c': {**STUDY, 5: ('council_fund', 'council-c', 0), 6: ('council_propose', 'council-c@open_access', 0),
          9: ('council_enact', COUNCIL, 2),
          12: ('teach_occupation', PUPIL, 2), 13: ('teach_occupation', PUPIL, 2),
          14: ('schedule_gathering', WORK, 1),
          15: ('begin_mentorship', MIGRANT + '@' + PUPIL, 2), 16: ('work_mentorship', MENTORSHIP, 2),
          17: ('work_mentorship', MENTORSHIP, 2), 18: ('preserve_occupation', PUPIL, 2),
          28: ('enroll_archive_successor', ARCHIVE + '@' + SUCCESSOR, 1),
          29: ('teach_archive_successor', COURSE, 2), 30: ('teach_archive_successor', COURSE, 2)},
}
FARM = {'c': {7: 0, 8: 0, 9: 3}}


def plan(arm, s, t):
    if arm not in ARMS: raise ValueError('Unknown knowledge path arm')
    if s == 'c' and t == FORK: return INVEST[arm]
    return PLAN.get(s, {}).get(t, ('none', '', 0))


def config():
    raw = e.scenario_state(e.load_config())
    raw.update(title='Learning House • school, migrant or ceremony', turns=TURNS, drought_turns=[],
               extended=True, society=True, institutions=True, generations=True, culture=True, heritage=True,
               diplomacy=True, migration=True, resident_mentorship=True, archive_succession=True)
    return raw


def decide(arm, w, i):
    t = i + 1; ds = {}
    for s in e.SEATS:
        order, target, effort = plan(arm, s, t); n = w['seats'][s]['workers']
        farm = min(FARM.get(s, {}).get(t, 8), n - effort)
        ds[s] = {'source': 'scripted', 'attempts': [], 'action': dict(
            order=order, target=target, effort=effort, farm=farm, wood=n - effort - farm,
            priority='Authored knowledge path', statement='Scripted check of competing investments, not model behavior.')}
    return ds


def run(arm, resume_at=None):
    if arm not in ARMS: raise ValueError('Unknown knowledge path arm')
    c = e.prepare(config()); w = e.start(c); rows = []
    for i in range(c['turns']):
        if i == resume_at: w = e.resume(c, rows)
        row = e.record(c, w, decide(arm, w, i), i); rows.append(row); w = row['after']
    r = e.make_replay(c, {s: 'Authored fixture' for s in e.SEATS}, rows, 'scripted',
                      {'purpose': 'competing school, migration and ceremony investments in one town', 'arm': arm})
    e.verify(r)
    return r


if __name__ == '__main__':
    import argparse
    from pathlib import Path
    ap = argparse.ArgumentParser(); ap.add_argument('arm', choices=ARMS)
    ap.add_argument('--resume-at', type=int); ap.add_argument('--output', type=Path, required=True)
    a = ap.parse_args(); r = run(a.arm, a.resume_at); e.write(r, a.output); print(r['replay_sha256'])
