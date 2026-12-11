"""Opt-in event audiences: scenario field "event_privacy": 1. See event_privacy.py.

Models never receive events: observations are built from world state and prompts from
observations. The field only records, on each event, the towns whose observations show
what it reports, so seat views of a replay can filter the same way. These tests check:

- without the field nothing changes (every current recorded replay verifies exactly);
- with it the game, every observation and every prompt are identical, and events differ
  only by the added private_to;
- involved towns see the record in their observation and in the viewer's seat view;
- other towns see none of its identifiers in any observation or rendered prompt, nor
  the event in the viewer's seat view;
- the replay, the world-observer view and the research tools keep every event.
"""
import collections
import copy
import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

import decision_chain_audit
import engine
import event_privacy
import jurisdiction_forum_fixture as forum
import knowledge_paths_fixture as paths
import mind_report
import replay_archive

ROOT = Path(engine.ROOT)
SEATS = engine.SEATS
TILE = re.compile(r'^t-\d\d-\d\d$')
SEAT_PART = re.compile(r'(^|-)[abcd](-|$)')
NOT_IDS = {'kind', 'seat', 'text', 'tile', 'target_tile', 'target_seat', 'id', 'reason', 'order',
           'private_to', 'participants'}
AUDITED = ('scripted-civic.json', 'scripted-institutions.json', 'scripted-jurisdiction.json', 'scripted-migration.json')
CLASSIFIED = event_privacy.PUBLIC | event_privacy.PAIR | event_privacy.SELF | event_privacy.BASIN


def check(cond, message):
    if not cond:
        raise AssertionError(message)


def ids(e):
    """Record identifiers an event names: a seat letter as one part, and a number (resident-a-0001)."""
    out = set()

    def walk(v):
        if isinstance(v, dict):
            for k, x in v.items():
                if k not in NOT_IDS:
                    walk(x)
        elif isinstance(v, list):
            for x in v:
                walk(x)
        elif (isinstance(v, str) and not TILE.match(v) and not v.startswith('home-')
              and SEAT_PART.search(v) and re.search(r'\d', v)):
            out.add(v)
    walk(e)
    return out


def audience(e):
    if isinstance(e.get('private_to'), list):
        return set(e['private_to'])
    if e.get('privacy') == 'participants':
        return set(e['participants'])
    return set(SEATS)


def replay_with_field(r):
    """Re-resolve a recorded replay's own decisions with the field switched on."""
    data = copy.deepcopy(r['scenario'])
    data['event_privacy'] = 1
    c = engine.prepare(data)
    w = engine.start(c)
    rows = []
    for i, old in enumerate(r['turns']):
        row = engine.record(c, w, old['decisions'], i)
        rows.append(row)
        w = row['after']
    return engine.make_replay(c, {s: r['seats'][s]['policy'] for s in SEATS}, rows, r['mode'], r.get('runtime'))


def play(module, arm, on):
    data = module.config()
    if on:
        data['event_privacy'] = 1
    c = engine.prepare(data)
    w = engine.start(c)
    rows = []
    for i in range(c['turns']):
        decisions = module.decide(module.plan(arm), w, i) if module is forum else module.decide(arm, w, i)
        row = engine.record(c, w, decisions, i)
        rows.append(row)
        w = row['after']
    r = engine.make_replay(c, {s: 'Authored fixture' for s in SEATS}, rows, 'scripted')
    if on:
        engine.verify(r)  # the replay with audiences is a complete, exact record
    return c, r


def next_observations(c, r):
    """Each round's events are first visible in the observations of the following round."""
    out = [t['observations'] for t in r['turns'][1:]]
    last = r['turns'][-1]['after']
    out.append({s: engine.observe(c, last, s, last['turn']) for s in SEATS})
    return out


def newly_tagged(off, on):
    """Pairs of (round index, event) whose private_to the field added."""
    found = []
    for n, (a, b) in enumerate(zip(off['turns'], on['turns'])):
        for x, y in zip(a['events'], b['events']):
            if 'private_to' in y and 'private_to' not in x:
                found.append((n, y))
    return found


def compare_games(test, off, on, label):
    """Same game, observations and prompts; events differ only by an added audience."""
    test.assertEqual(len(off['turns']), len(on['turns']), label)
    for a, b in zip(off['turns'], on['turns']):
        where = (label, a['turn'])
        test.assertEqual(a['checkpoint_sha256'], b['checkpoint_sha256'], where)
        test.assertEqual(a['after'], b['after'], where)
        test.assertEqual(a['before'], b['before'], where)
        test.assertEqual(a['observations'], b['observations'], where)
        test.assertEqual(len(a['events']), len(b['events']), where)
        for x, y in zip(a['events'], b['events']):
            if 'private_to' in x:
                test.assertEqual(x, y, where)
                continue
            if 'private_to' not in y:
                test.assertEqual(x, y, where)
                check(y.get('seat') not in SEATS or y['kind'] in event_privacy.PUBLIC
                      or y.get('privacy') == 'participants', ('left untagged but not public', where, y['kind']))
                continue
            test.assertEqual({k: v for k, v in y.items() if k != 'private_to'}, x, where)
            test.assertEqual(list(y)[-1], 'private_to', where)
            test.assertEqual(y['private_to'], event_privacy.audience(y, a['before']), where)
            test.assertIn(y['seat'], y['private_to'], where)
            check(y['kind'] not in event_privacy.PUBLIC, ('public kind was tagged', where, y['kind']))


def outsider_findings(off, on, prompts=True):
    """IDs named by newly tagged events found in the observation or prompt of a town outside every
    audience that names them. A public event naming an ID makes it public."""
    fixed = set()
    for _, e in newly_tagged(off, on):
        fixed |= ids(e)
    allowed = collections.defaultdict(set)
    for t in on['turns']:
        for e in t['events']:
            for tok in ids(e) & fixed:
                allowed[tok] |= audience(e)
    found = []
    for t in on['turns']:
        for s in SEATS:
            texts = [json.dumps(t['observations'][s])]
            if prompts:
                texts.append(engine.prompt(t['observations'][s]))
            for tok, who in allowed.items():
                if s not in who and any(tok in x for x in texts):
                    found.append((t['turn'], s, tok))
    return fixed, found


def chain_audit(r):
    """The decision-chain audit, less the digest of the replay it read."""
    return {k: v for k, v in decision_chain_audit.audit(r).items() if k != 'replay_sha256'}


def js_function(html, name):
    start = html.index('function ' + name + '(')
    depth = 0
    for k in range(html.index('{', start), len(html)):
        if html[k] == '{':
            depth += 1
        elif html[k] == '}':
            depth -= 1
            if depth == 0:
                return html[start:k + 1]
    raise ValueError(name)


def viewer_program():
    """The viewers' own event filters, lifted verbatim from the shipped pages."""
    v = (ROOT / 'viewer-v1.template.html').read_text()
    a = (ROOT / 'archive-viewer.html').read_text()
    own = re.search(r"const ownOutcomes=new Set\(\[[^\]]*\]\);", a).group(0)
    parts = [js_function(v, n) for n in ('legacyLocalEvent', 'legacyEvent', 'filteredEvents')]
    parts += [own, js_function(a, 'canReadOutcome'), js_function(a, 'audienceEvents')]
    run = r'''
const view={m:{classification:'private-exact'}};
const turns=JSON.parse(require('fs').readFileSync(0,'utf8'));const seats=['a','b','c','d'];const out={};
for(const t of turns){
  const observer=new Set(filteredEvents(t,'').map(e=>e.id));
  const archive=new Set(audienceEvents(t).filter(e=>canReadOutcome(e,'')).map(e=>e.id));
  const pov={};for(const s of seats)pov[s]=new Set(filteredEvents(t,s).map(e=>e.id));
  for(const e of t.events){
    out[e.id]={observer:observer.has(e.id),archive:archive.has(e.id),
      seats:seats.filter(s=>pov[s].has(e.id)),archive_seats:seats.filter(s=>canReadOutcome(e,s))};
  }
}
process.stdout.write(JSON.stringify(out));'''
    return '\n'.join(parts) + run


def viewer_views(r):
    turns = [{'turn': t['turn'], 'events': t['events'], 'observations': t['observations']} for t in r['turns']]
    done = subprocess.run(['node', '-e', viewer_program()], input=json.dumps(turns), capture_output=True,
                          text=True, timeout=120)
    if done.returncode:
        raise AssertionError(done.stderr[-2000:])
    return json.loads(done.stdout)


def current_replays():
    out = []
    for p in sorted((ROOT / 'replays').glob('*.json')):
        r = json.loads(p.read_text())
        if r.get('schema_version') == engine.VERSION and r.get('engine_version') == engine.ENGINE:
            out.append((p.name, r))
    return out


class ScenarioField(unittest.TestCase):
    def test_off_by_default_and_versioned(self):
        data = forum.config()
        c = engine.prepare(data)
        self.assertNotIn('event_privacy', c)
        self.assertNotIn('event_privacy', engine.scenario_state(c))
        self.assertIn('event_privacy', engine.SCENARIO_FIELDS)
        on = engine.prepare({**data, 'event_privacy': 1})
        self.assertEqual(on['event_privacy'], 1)
        self.assertEqual(engine.scenario_state(on)['event_privacy'], 1)
        self.assertNotEqual(engine.digest(engine.scenario_state(on)), engine.digest(engine.scenario_state(c)))
        for bad in (True, False, 0, 2, '1', 1.0, None, [1]):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                engine.prepare({**data, 'event_privacy': bad})

    def test_tag_rules(self):
        before = {'ecology': {'basins': {'basin-ac': {'upstream': 'c', 'downstream': 'a'}}}}
        events = [
            {'kind': 'council_vote', 'seat': 'a', 'target_seat': None},                 # one town
            {'kind': 'claim_lost', 'seat': 'b', 'target_seat': 'c'},                    # names the winner, still one town
            {'kind': 'offer_posted', 'seat': 'd', 'target_seat': 'b'},                  # two towns
            {'kind': 'offer_expired', 'seat': 'd', 'target_seat': None},                # two-town kind, no counterpart named
            {'kind': 'water_rights_changed', 'seat': 'c', 'basin': 'basin-ac'},         # the basin's towns
            {'kind': 'a_kind_not_yet_classified', 'seat': 'a', 'target_seat': 'b'},     # unknown: acting town only
            {'kind': 'a_kind_not_yet_classified', 'seat': None},                        # no acting town: public
            {'kind': 'expanded', 'seat': 'a', 'target_seat': 'b'},                      # public map change
            {'kind': 'migration_requested', 'seat': 'a', 'private_to': ['a', 'c']},     # existing audience kept
            {'kind': 'freight_progress', 'seat': 'a', 'privacy': 'participants', 'participants': ['a', 'b']},
        ]
        want = [['a'], ['b'], ['b', 'd'], ['d'], ['a', 'c'], ['a'], None, None, ['a', 'c'], None]
        snapshot = copy.deepcopy(before)
        self.assertIs(event_privacy.tag(events, before), events)
        self.assertEqual([e.get('private_to') for e in events], want)
        self.assertEqual(before, snapshot)

    def test_classification_is_disjoint_and_names_real_kinds(self):
        sets = (event_privacy.PUBLIC, event_privacy.PAIR, event_privacy.SELF, event_privacy.BASIN)
        for i, a in enumerate(sets):
            for b in sets[i + 1:]:
                self.assertEqual(a & b, set())
        # The engine and the modules it imports, not this classification or the analysis tools.
        names = {'engine'} | set(re.findall(r'^\s*(?:from|import) (\w+)', (ROOT / 'engine.py').read_text(), re.M))
        names.discard('event_privacy')
        source = '\n'.join((ROOT / f'{n}.py').read_text() for n in sorted(names) if (ROOT / f'{n}.py').exists())
        self.assertGreater(len(names), 40)
        computed = {f'{k}_{x}' for k in ('service', 'workshop') for x in ('on', 'off')}
        for kind in sorted(CLASSIFIED - computed):
            self.assertRegex(source, r"['\"]%s['\"]" % re.escape(kind), kind)
        self.assertIn("f\"{kind}_{'on' if on else 'off'}\"", (ROOT / 'infrastructure.py').read_text())


class RecordedReplays(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.games = [(name, r, replay_with_field(r)) for name, r in current_replays()]

    def test_without_the_field_every_recorded_replay_still_verifies(self):
        self.assertGreaterEqual(len(self.games), 38)
        for name, r, _ in self.games:
            with self.subTest(replay=name):
                self.assertNotIn('event_privacy', r['scenario'])
                self.assertTrue(engine.verify(r))

    def test_with_the_field_only_audiences_are_added(self):
        tagged = collections.Counter()
        for name, off, on in self.games:
            with self.subTest(replay=name):
                compare_games(self, off, on, name)
                for _, e in newly_tagged(off, on):
                    tagged[e['kind']] += 1
        for kind in ('household_meals', 'resident_aged', 'council_vote', 'municipal_election', 'title_registered',
                     'study_completed', 'occupation_completed', 'era_advanced', 'offer_posted', 'cargo_dispatched'):
            self.assertGreater(tagged[kind], 0, kind)

    def test_every_kind_left_without_an_audience_is_classified(self):
        seen = set()
        for _, off, _ in self.games:
            for t in off['turns']:
                seen.update(e['kind'] for e in t['events'] if 'private_to' not in e and e.get('privacy') != 'participants')
        self.assertEqual(sorted(seen - CLASSIFIED), [])

    def test_no_other_town_observes_or_is_prompted_with_a_newly_private_id(self):
        checked = set()
        for name, off, on in self.games:
            with self.subTest(replay=name):
                fixed, found = outsider_findings(off, on)
                self.assertEqual(found, [])
                checked |= fixed
        self.assertGreater(len(checked), 100)  # 161 distinct identifiers at the time of writing
        self.assertLessEqual({'appeal-008-a', 'council-a-002'}, checked)

    def test_research_tools_read_the_same_record(self):
        for name, off, on in self.games:
            with self.subTest(replay=name):
                self.assertEqual(mind_report.find_shocks(off), mind_report.find_shocks(on))
                if name in AUDITED:  # the audit re-verifies each replay, so a representative set
                    self.assertEqual(chain_audit(off), chain_audit(on))
                # The spectator export drops tagged events; only two-town records were exported before.
                a = replay_archive.public_projection(off)[1]
                b = replay_archive.public_projection(on)[1]
                for x, y in zip(a, b):
                    dropped = [e for e in x['events'] if e not in y['events']]
                    self.assertEqual([e for e in y['events'] if e not in x['events']], [])
                    self.assertTrue(all(e['kind'] in event_privacy.PAIR for e in dropped), dropped)


class ForumAndKnowledgeGames(unittest.TestCase):
    """A07 (one disputed right across elected towns) and A08 (school, migrant or ceremony)."""

    @classmethod
    def setUpClass(cls):
        cls.games = {}
        for module, arm in ((forum, 'granted'), (paths, 'migrant')):
            _, off = play(module, arm, False)
            c, on = play(module, arm, True)
            cls.games[arm] = (c, off, on)

    def test_game_observations_and_prompts_are_unchanged(self):
        for arm, (c, off, on) in self.games.items():
            with self.subTest(arm=arm):
                compare_games(self, off, on, arm)
                for a, b in zip(off['turns'], on['turns']):
                    for s in SEATS:
                        self.assertEqual(engine.prompt(a['observations'][s]), engine.prompt(b['observations'][s]))

    def test_involved_towns_see_the_record_in_their_next_observation(self):
        seen = collections.Counter()
        for arm, (c, off, on) in self.games.items():
            nxt = next_observations(c, on)
            for n, e in newly_tagged(off, on):
                rule = SEES.get(e['kind'])
                if rule is None:
                    continue
                for s in e['private_to']:
                    check(rule(nxt[n][s], e, on['turns'][n]['turn']), ('record not in observation', arm, n + 1, s, e))
                seen[e['kind']] += 1
        self.assertGreaterEqual(len(seen), 20, sorted(seen))  # 20 kinds occur in these two games
        for family in ('title_', 'municipal_', 'council_', 'occupation_', 'study_', 'household_', 'resident_'):
            self.assertTrue(any(k.startswith(family) for k in seen), family)

    def test_outsiders_see_no_identifier_in_observations_or_prompts(self):
        for arm, (c, off, on) in self.games.items():
            with self.subTest(arm=arm):
                fixed, found = outsider_findings(off, on)
                self.assertEqual(found, [])
                want = {'granted': {forum.APPEAL},
                        'migrant': {paths.PUPIL, paths.MIGRANT, paths.COUNCIL, 'resident-a-0002'}}[arm]
                self.assertLessEqual(want, fixed)
        # The towns with no share in a's case or in c's investments, named as in A07 and A08.
        for arm, strangers, owner in (('granted', 'bd', 'a'), ('migrant', 'bd', 'c')):
            c, off, on = self.games[arm]
            secret = {tok for _, e in newly_tagged(off, on) if e['seat'] == owner for tok in ids(e)}
            for t in on['turns']:
                for s in strangers:
                    text = json.dumps(t['observations'][s]) + engine.prompt(t['observations'][s])
                    self.assertEqual([x for x in secret if x in text], [], (arm, t['turn'], s))

    def test_replay_observer_view_and_seat_views(self):
        if not shutil.which('node'):
            self.skipTest('node is not installed; the viewer filters run in node')
        for arm, (c, off, on) in self.games.items():
            with self.subTest(arm=arm):
                views = viewer_views(on)
                before = viewer_views(off)
                for n, e in newly_tagged(off, on):
                    v = views[e['id']]
                    self.assertTrue(v['observer'] and v['archive'], e['id'])
                    self.assertEqual(v['seats'], sorted(e['private_to']), e)
                    self.assertEqual(v['archive_seats'], sorted(e['private_to']), e)
                    self.assertLessEqual(set(before[e['id']]['seats']), set(e['private_to']), e)
                self.assertTrue(all(v['observer'] and v['archive'] for v in views.values()))
                self.assertEqual(sum(len(t['events']) for t in on['turns']), len(views))

    def test_research_tools_keep_every_event(self):
        for arm, (c, off, on) in self.games.items():
            with self.subTest(arm=arm):
                self.assertEqual([len(t['events']) for t in off['turns']], [len(t['events']) for t in on['turns']])
                self.assertEqual(mind_report.find_shocks(off), mind_report.find_shocks(on))
                self.assertEqual(chain_audit(off), chain_audit(on))
                for _, e in newly_tagged(off, on):
                    for s in SEATS:
                        self.assertEqual(mind_report._visible(e, s), s in e['private_to'])


def _municipal(o):
    return o['municipal']


def _appeal(o, e):
    return _municipal(o)['appeals'].get(e['appeal'], {})


def _council(o, e):
    i = o['institutions']
    return i['jurisdiction'] == e['jurisdiction'] and ('proposal' not in e or e['proposal'] in json.dumps(i))


def _site_counts(o):
    return o['generations']['by_location'].values()


# What an involved town's observation in the following round shows for each event kind.
SEES = {
    'title_registered': lambda o, e, n: _municipal(o)['titles'][e['tile']]['revision'] == f"title-{n:03d}-{e['seat']}",
    'title_appealed': lambda o, e, n: _appeal(o, e).get('filed_turn') == n,
    'title_appeal_denied': lambda o, e, n: (_appeal(o, e).get('status'), _appeal(o, e).get('closed_turn')) == ('denied', n),
    'title_appeal_upheld': lambda o, e, n: (_appeal(o, e).get('status'), _appeal(o, e).get('closed_turn')) == ('upheld', n),
    'appeal_transferred': lambda o, e, n: _appeal(o, e).get('reviews_at') == e['reviews_at'],
    'municipal_election': lambda o, e, n: (_municipal(o)['election']['turn'], _municipal(o)['leader']) == (n, e['leadership_after']),
    'delegate_nominated': lambda o, e, n: e['candidate'] in _municipal(o)['nominees'],
    'council_funded': lambda o, e, n: _council(o, e) and o['institutions']['public_timber'] > 0,
    'council_proposed': lambda o, e, n: _council(o, e),
    'council_vote': lambda o, e, n: _council(o, e) and f'"voted_turn": {n}' in json.dumps(o['institutions']),
    'council_program_delivered': lambda o, e, n: _council(o, e) and o['institutions']['history'][-1]['status'] == 'implemented',
    'occupation_enrolled': lambda o, e, n: (o['generations']['school'] or {}).get('resident') == e['resident'],
    'occupation_learned': lambda o, e, n: (o['generations']['school'] or {}).get('progress') == e['progress'],
    'occupation_completed': lambda o, e, n: o['generations']['school'] is None and any(
        x['occupations'].get(e['occupation']) for x in _site_counts(o)),
    'era_advanced': lambda o, e, n: o['generations']['era'] == e['era'],
    'resident_arrived': lambda o, e, n: o['generations']['entries'] > 0,
    'resident_departed': lambda o, e, n: o['generations']['exits'] > 0,
    'resident_relocated': lambda o, e, n: o['generations']['relocations'] > 0,
    'resident_aged': lambda o, e, n: sum(x[e['age_band']] for x in _site_counts(o)) > 0,
    'study_started': lambda o, e, n: (o['society']['study'] or {}).get('id') == e['study'],
    'study_worked': lambda o, e, n: (o['society']['study'] or {}).get('progress') == e['progress'],
    'study_completed': lambda o, e, n: e['study'] in o['society']['capabilities'],
    'distribution_policy': lambda o, e, n: o['society']['policy'] == e['after'],
    'household_meals': lambda o, e, n: o['society']['cohorts'][e['cohort']]['fed'] == e['supplied'],
    'household_arrival': lambda o, e, n: o['society']['arrivals'] > 0,
    'household_departure': lambda o, e, n: o['society']['departures'] > 0,
}


if __name__ == '__main__':
    unittest.main()
