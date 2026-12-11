"""Bind exact attached criteria to per-row evidence and one reproducible next step."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import subprocess

ROOT=Path(__file__).resolve().parents[1]
E='dist/independent-evidence/'
F='../studio-full-scope-2026-12-09/'
H=F+'dist/full-scope-qa/hardening/'
N=F+'dist/release-next-2026-12-09/'
REPLAY=lambda x:'replays/scripted-'+x+'.json'

# Existing positive proof is not a substitute for candidate browser/integration tests.
# Each tuple: tested outcome, failure/invariant, command(s), still needed, artifacts.
R={
'P01':('Mirrored opening terrain/fog/stock and chart costs; later local authority equalized.',
       'Fixed c56379a had A/B-only water policy and different sorted target orders; edited post-fix ordered menus must be rerun.',
       'python3 tests/release_acceptance_founding_fairness.py scenario-full-scope-development.json --require-initial-symmetry',
       'Complete native equal-menu proof after seat renaming and on a held-out editable map, not just equal counts.',
       [F+'dist/full-scope-qa/frozen-integrated-fairness.json',F+'dist/full-scope-qa/dev-equal-start-fairness.json']),
'P02':('Two held-out deterministic seeds: field ordered T5, tended T6, harvest +12 T7, then dated welfare outcome.',
       'Matched omitted-field branch T8 loses two meals; bounded water and labor failures elsewhere, no double count of standing worker.',
       'python3 qa/audit_crop_relief_arrival.py dist/independent-evidence/retest-crop',
       'Integrate current prompt, visible stages and both water/worker holds on final same renderer.',
       [E+'crop-relief.json',REPLAY('watershed-rights')]),
'P03':('Eight 61-round population/work/housing cases; real in-world authored consent, migration, lifelong identity.',
       'T8 low-food or no-shelter denied after T7 consent restores one timber exactly once; every cohort/seat reconciles to residents.',
       'python3 -m unittest discover -s tests -p test_household_stress.py -v',
       'Joint interrupted placement, contracted jobs and fictional recruitment in one checked playback.',
       [E+'household-summary.json',E+'targeted-suite.txt',REPLAY('specializations')]),
'P04':('Two matched seeds: crop T7 avoids household food shortage T8; stored reserve can supply two meals.',
       'Reserve treatment cannot fund private arrival charge; crop branch can still have full shelter, no causal real-world claims.',
       'python3 qa/audit_crop_relief_arrival.py dist/independent-evidence/retest-crop',
       'Visually compare same-drought household recovery with expiry/spoilage/overflow on exact combined archive.',
       [E+'crop-relief.json',E+'household-summary.json',REPLAY('welfare')]),
'P05':('Authored queued civic works, later industrial upkeep and outage.',
       'Exact build cancel/refund exists in civic proof; not all maintenance classes rendered from the same archive.',
       'python3 -m unittest discover -s tests -p test_infrastructure.py -v',
       'Combined works progress, cancellation, outages and completed activity in shared final map.',
       [REPLAY('infrastructure'),REPLAY('civic'),REPLAY('specializations')]),
'P06':('Funded/ordinary barter mechanics, once-only debit/return, actual route delay and late physical receipt.',
       'Private collateral is scoped; decline, missing seller stock and expiration preserve conservation and recorded attribution.',
       'python3 -m unittest discover -s tests -p test_barter_collateral.py -v',
       'Same pin cross-system freight→industry and all authored paths in exact final map; neutral no-accept result is not a fault by itself.',
       ['evidence/barter-collateral/README.md',REPLAY('economic-openings'),H+'live-choice-counts.json']),
'P07':('Maintained public treasury and alternate government with measured real downstream election/rights.',
       'T19 equal-ward tie with real caretaker rules vs weighted delegate; ineligible title refused.',
       'python3 -m unittest discover -s tests -p test_government_forms.py -v',
       'Current viewer multi-town service/authority budgets and simultaneous no-majority.',
       [REPLAY('government-forms'),REPLAY('service-continuity')]),
'P08':('Two history-dependent Networked investments produce distinct capability. Heritage records persist.',
       'Shared prefix, up-front and ongoing upkeep, no inferred neutral enthusiasm.',
       'python3 -m unittest discover -s tests -p test_learning_release.py -v',
       'Link previously separate diffusion and interrupted education into a no-leak combined replay.',
       ['evidence/learning-release/independent-audit.json',REPLAY('heritage')]),
'P09':('Authored first contacts, private counter, duty breach, remedy, federation aid and departure.',
       'D is excluded from post-exit records; old private history cannot appear in unauthorized seat searches.',
       'python3 -m unittest discover -s tests -p test_federation.py -v',
       'Check renewal and stale-message/notice order across current whole-archive search.',
       [REPLAY('federation'),REPLAY('politics'),E+'prior-preview-chrome.json']),
'P10':('Guild site supports actual named relocated worker and paid industry tied to a town.',
       'Sites and roles can stop without stock; some independent outcome fixtures remain separate.',
       'python3 -m unittest discover -s tests -p test_guild_placements.py -v',
       'Demonstrate reversible growth and local availability as a continuous replay with work and transport.',
       ['evidence/guild-placements/independent-audit.json',REPLAY('specializations')]),
'P11':('Fictional mobile groups, abstract transfer/retirement, and restricted civilian continuation records.',
       'Retired seat must never send new inference requests; scripted proof alone is not new neutral behavior evidence.',
       'python3 -m unittest discover -s tests -p test_crown_loss.py -v',
       'Readable group lifecycle, peace refusal and post-loss service/ownership in same long renderer.',
       [REPLAY('crown-loss'),REPLAY('politics'),REPLAY('service-continuity')]),
'P12':('Independent two-seed drought/welfare branch, other utility and delayed restoration fixtures.',
       'Exact return/recovery after weather shock, but crop/welfare and transport/utility are not yet proved as one matching shock cycle.',
       'python3 -m unittest discover -s tests -p test_compound_release.py -v',
       'Paired drought + transport/utility shock, alternative, delayed restoration and visible state on integrated pin.',
       [E+'targeted-suite.txt',REPLAY('watershed-rights'),REPLAY('infrastructure')]),
'P13':('Existing actual fork verifies 18 immutable parent records and 2 genuine new accepted rounds; redacted archive separately verified.',
       'Inherited vs child clocks split; do not claim live browser launch/resume or that synthetic restart is a real restart.',
       'python3 timed_fork_native.py verify ../studio-timed-fork-development-2026-12-09/dist/p13-native-local-smoke-through-drought',
       'Exact browser-led scenario→preflight→launch→commit→resume transaction and redacted playback on the new candidate.',
       [E+'native-fork-verification.json',E+'fork-suite.txt',F+'dist/full-scope/fork-acceptance.json']),
'P14':('Exact prior portable ZIP extracts, checksums all files and opens direct-file on Studio Chrome through early/mid/late and POV.',
       'Archived chunk tamper refusal prevents silent scene painting; latest renderer and MacBook Chrome/Safari not part of this proof.',
       'node tests/release_acceptance_packaged_presets.mjs "$EXTRACT/Founding-Lines-Archive-Library.html" "$QA/screens" 30 60 90',
       'New shared map, screen/clip proof, timing/read/memory and exact direct-file MacBook Chrome + Safari.',
       [E+'prior-preview-detached.json',E+'prior-preview-chrome.json']),
'P15':('Prior sealed c56379a clocks and hardening 5abc3c1 30-min reverified. Exact distinct behavior versus shared opening exposed.',
       'Only Qwen and Llama in real evidence; rotations of identical trajectories cannot increase comparison N; no genuine four-identity proof.',
       'python3 tests/release_acceptance_study.py --four-model-60-minute-design <ABCD> <BADC> <CDBA> <DCAB>',
       'Four actual approved distinct snapshots, fresh independent sessions/seeds, separate held-out replication and new frozen-clock provenance.',
       [E+'real-hardening-30.json',E+'study-overlap.json',E+'full-suite.log',E+'prior-preview-detached.json']),
'A01':('Public waypoint alternate route, exact ETA and no stock double-charge; Earth transport trace.',
       'Held closure without surveyed alternative must refuse; limited route network not full cross-mode example.',
       'python3 -m unittest discover -s tests -p test_freight_reroute.py -v',
       'One authored land→river→sea shipment, wrong-mode and seasonal ETA rendered with route transfer.',
       ['evidence/transport-reroute/paired-route-outcomes.json',REPLAY('earth'),REPLAY('transport')]),
'A02':('Finite spring plus consent, private entitlement, duration expiry and paid delayed recovery.',
       'Never overdraw; expires without later application; edited equal local authority separate from c56379a.',
       'python3 -m unittest discover -s tests -p test_watershed_rights.py -v',
       'Paired measurable upstream/downstream arbitration/revocation and regeneration shown in viewer.',
       [REPLAY('watershed-rights'),REPLAY('advanced-shared')]),
'A03':('Two-seed long age/population and named relocation with fee/pending status.',
       'Exactly one resident identity across the board; failed post-consent move preserved original person and escrow.',
       'python3 -m unittest discover -s tests -p test_household_stress.py -v',
       'Matched reverse migration plus jobs/travel and player-selectable outcomes.',
       [E+'crop-relief.json',E+'household-summary.json',REPLAY('migration-cancelled')]),
'A04':('Meals improve with crop or reserve and welfare responds by cohort; authored gardens later distribute variety.',
       'Distinct host meal, private token and physical lodging denials; reserve protections honored.',
       'python3 -m unittest discover -s tests -p test_household_stress.py -v',
       'Hold sanitation/service/meal-variety capacity alternatives in same relocation scenario and visibly inspect causes.',
       [E+'crop-relief.json',E+'household-summary.json',REPLAY('welfare')]),
'A05':('Workshop, input resources/energy and site upkeep independently verified.',
       'Upkeep/resource failure persists, but not yet proof of entire routed foreign shipment to shock recovery.',
       'python3 -m unittest discover -s tests -p test_infrastructure.py -v',
       'Integrated freight→industry→maintenance→shock, exact stock and visible failures/recovery.',
       [REPLAY('infrastructure'),'evidence/guild-placements/independent-audit.json',REPLAY('advanced')]),
'A06':('Independent payment/escrow/default, price control/shock and optional funded offer evidence.',
       'Exact returned escrow once; same-run customs/revenue plus funded ordinary concurrency and insolvency not all evidenced.',
       'python3 -m unittest discover -s tests -p test_barter_collateral.py -v',
       'One simultaneous price/credit/commerce case containing both offer modes, tax, customs and interrupted commitments.',
       ['evidence/barter-collateral/README.md',REPLAY('prices-shock'),REPLAY('culture-finance')]),
'A07':('Multiple jurisdictions and alternate representation affect actual rights.',
       'No majority removes delegate permission and refused eligibility appears with private facts.',
       'python3 -m unittest discover -s tests -p test_government_forms.py -v',
       'One connected appeal/succession scenario and scoped permissions in exact playback.',
       [REPLAY('government-forms'),REPLAY('jurisdiction'),REPLAY('jurisdiction-denied')]),
'A08':('Recorded archive practice, school and heritage pathways.',
       'Training requires real treasury/resources; leakage tests for local access, but no combined migration/ceremony result.',
       'python3 -m unittest discover -s tests -p test_heritage.py -v',
       'Trace retained and transmitted knowledge after a move and ceremony costs under competition.',
       [REPLAY('heritage'),'evidence/learning-release/independent-audit.json']),
'A09':('Authored 4-seat voluntary federation; due, breach, repay, 2-assent relief and lawful winding down.',
       'Independent refusal and outsider after withdrawal; support not forced by eligibility.',
       'python3 -m unittest discover -s tests -p test_federation.py -v',
       'Verify multilateral polity relationships plus voluntary hostile/peaceful pathways and exact viewer exposure.',
       [REPLAY('federation'),REPLAY('coalition-release'),REPLAY('accords')]),
'A10':('Fictional narrative distinguishes map ownership from authority. Authored scoped shelter grant restores service.',
       'Same denial without joint consent, outsider disclosure blocked and exact after-loss restart.',
       'python3 -m unittest discover -s tests -p test_service_continuity.py -v',
       'Paired broader displacement and delayed civic service, archived controls and actual viewer proof.',
       [REPLAY('crown-loss'),REPLAY('service-continuity'),E+'targeted-suite.txt']),
'A11':('Named jobs yields actual income/apprenticeship; cohort and town scoped.',
       'Disallowed application or insufficient stock does not credit wages; joint tax and relocation not verified.',
       'python3 -m unittest discover -s tests -p test_guild_placements.py -v',
       'Multi-town work, tax and longer paired wealth/access recovery.',
       ['evidence/guild-placements/independent-audit.json',REPLAY('mobility'),REPLAY('specializations')]),
'A12':('Matched earlier study choices enable distinct local future options; ages and multiple cycles recorded.',
       'No early reveal; source claims bounded modeled era and not general growth rates.',
       'python3 -m unittest discover -s tests -p test_learning_release.py -v',
       'Matched long seasonal/fiscal/demographic cases across independently authored maps.',
       ['evidence/learning-release/independent-audit.json',REPLAY('institutions-stress'),E+'household-summary.json'])
}


def sha(path):
    obj=hashlib.sha256()
    with path.open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''):obj.update(b)
    return obj.hexdigest()


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('handoff',type=Path)
    x=p.parse_args()
    md=x.handoff.read_text()
    canon=dict(re.findall(r'^\| \*\*([PA]\d\d)\*\* \| (.+?) \|$',md,re.M))
    if len(canon)!=27 or set(canon)!=set(R):raise ValueError('Missing or nonmatching canonical rows')
    rev=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()
    proofs=[]
    for id,(pos,negative,cmd,next_e,paths) in R.items():
        linked=[]
        for name in paths:
            f=(ROOT/name).resolve()
            if f.is_file() and f.stat().st_size:
                linked.append({'file':name,'sha256':sha(f),'bytes':f.stat().st_size,'artifact_status':'bytes-hashed'})
            else:linked.append({'file':name,'artifact_status':'unverified'})
        checks=[{'status':'pass','scope':'bounded checkpoint mechanism, not complete feature','detail':pos},
                {'status':'partial','scope':'negative, failure or invariant','detail':negative},
                {'status':'unverified','scope':'current integrated release acceptance','detail':next_e}]
        if id=='P01':checks.append({'status':'failed','scope':'superseded timed c56379a exact equality','detail':'Unequal water authority and different option ordering; do not backport credit from post-freeze engine.'})
        if id=='P15':checks.append({'status':'failed','scope':'existing roster under four-distinct criterion','detail':'Only two attested local snapshots in receipts; requires four exact identities. No study inference performed in this QA.'})
        proofs.append({'id':id,'feature_status':'partial','candidate_criterion':canon[id],
                       'checks':checks,'reproduce_on_studio':cmd,'artifacts':linked})
    print(json.dumps({'schema':'founding-lines/new-handoff-independent-evidence/1','exact_criteria_sha256':sha(x.handoff),
          'detached_code_revision':rev,'recordings':'Authored, inherited timed, synthetic and live-run receipts are kept separate.',
          'status_definitions':{'pass':'bounded proof only','partial':'some tested; not fully release-qualified',
             'failed':'criterion not met by named evidence','unverified':'not independently tested on the new release candidate'},
          'row_total':len(proofs),'row_status':Counter(x['feature_status'] for x in proofs),
          'rows':proofs},ensure_ascii=False,indent=2))
