"""Create a SHA-bound evidence register for the original 27 acceptance rows.

Mechanism evidence is deliberately not a full release closure, and a missing
artifact never counts as a negative outcome or a verified gate.
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

ROOT=Path(__file__).resolve().parents[1]
QA='dist/full-scope-qa/'
BROWSER=QA+'next-candidate-52b15b5/independent-browser.json'
POST=QA+'post-freeze-proof.json'
FREEZE=QA+'frozen-integrated-fairness.json'
CLOCK=QA+'new-smoke-exact.json'
OLD_CLOCK=QA+'baseline-90-clock.json'

def replays(*names):
    return ['replays/scripted-'+n+'.json' for n in names]

# Each entry gives exact bounded evidence, not retrospective allocation of success.
ROWS={
 'P01':([FREEZE,QA+'dev-equal-start-fairness.json',*replays('earth')],'Initial map/fog/resources/charter paths mirror; A/B water authority and listing order do not in c56379a; separately verified editable development profile equalizes founding menu counts but is later.','Check edited starts and dynamic access at each accepted new preset.'),
 'P02':([POST,*replays('completion','watershed-rights')],'Recorded sow/tend/harvest and 9-food consented release; finite water and timed dry recovery with verified restart.','Require neutral exposure/harvest and comparable existing/standing operation on map across all presets.'),
 'P03':([*replays('vital','migration','specializations')],'Separate births/exits and named migration/cohort receipts in authored non-neutral runs.','Reconcile households, housing, workforce and optional relocation under simultaneous multi-shock live load.'),
 'P04':([*replays('welfare','society','recovery'),'evidence/learning-release/independent-audit.json'],'Actual garden/aid and household meals, not a complete outcome or causal policy comparison.','Paired reserve, consumption and overflow comparison under matched timing and habitat.'),
 'P05':([*replays('civic','infrastructure','specializations')],'Timed works queue, services, paid upkeep and later capability in bounded fixtures.','Exercise cancel/reallocate/restore each major construction class and show conditions outside inspector.'),
 'P06':([POST,BROWSER,*replays('economic-openings','negotiated')],'Escrow debit, route failure/refund, physical detour and landed reserve verified.','Neutral trade threshold and available alternatives; no inference from posted offers alone.'),
 'P07':([POST,BROWSER,*replays('government-forms','institutions','civic')],'Government weights affect a real election and title/work eligibility; private state not inherited by outsiders.','Run durable multi-settlement policy/treasury changes in latest real clock profile.'),
 'P08':(['evidence/learning-release/independent-audit.json',*replays('heritage','institutions')],'Authored learning/heritage pathways and named instruction; separate from model preferences.','Later competitive branching, interrupted instruction and tradeoffs across varied multi-era settings.'),
 'P09':([POST,BROWSER,*replays('federation','politics','negotiated')],'Private invitations, counter, dues or refusal, remedy, simultaneous approvals and withdrawal re-resolve exactly.','Neutral varied relationship transitions and cross-actor opportunity evidence.'),
 'P10':([*replays('specializations','society','migration'),'evidence/guild-placements/independent-audit.json'],'Colony operation and scoped industry recorded; worker outcomes really move.','Show role/site options and settlement networks under matched growth, recovery and continuing neutral play.'),
 'P11':([*replays('crown-loss','coalition-release','politics'),'evidence/crown-view/browser.json'],'Abstract fictional board control, distinct civilian state and scope-aware viewer in authored fixtures.','Show held-out ceasefire/recovery, mode changes, observation request stops and legibility of simultaneous abstract activity.'),
 'P12':([POST,*replays('advanced-held-out','recovery','infrastructure','watershed-rights')],'Dry-source exhaustion and delayed recharge, with weather/freight and utility fixtures.','Run composed held-out regional shocks on independent starts; record clean comparison and viewer article.'),
 'P13':(['dist/full-scope/fork-acceptance.json','dist/full-scope/scenario-browser.json','dist/full-scope/setup-browser.json'],'Draft, authored config, exact historical fork preview and authoritative preflight; not a launched timed future fork.','Timed branch launch/resume, authoring validation breadth and exact source comparison.'),
 'P14':([BROWSER,'evidence/visual-candidate/VISUAL-REVIEW.md','evidence/visual-candidate/continuous-play-and-inspect.mp4'],'Offline Studio Chrome, exact internal extraction, rule overlays, rewind/POV/chunk refusal and 470 px; no target device claim.','Exact final bundle plus actual MacBook/Safari and private authenticated live if requested.'),
 'P15':([CLOCK,OLD_CLOCK,FREEZE,QA+'baseline-timed-comparison.json'],'Old real continuous 30/60/90 checked; new 180s smoke only with 108 frozen source files.','Seal new 30/60/90, complete four-distinct seat rotations with actual pinned identities and independently restore final hand-back.'),
 'A01':([POST,BROWSER,*replays('earth','transport')],'Local sea/transfer rerouting exact, unsupported routes refused. Static Earth geography only; other world content fictional.','Broader river/sea/land delivery and chart authoring combinations under long neutral load.'),
 'A02':([POST,BROWSER,*replays('watershed-rights','advanced-shared')],'Bilateral consent, finite use, expiry & authorized dynamic visibility; exact paid recovery.','Mixed upstream and downstream late allocation/arbitration and parity under multi-source drought.'),
 'A03':([*replays('vital','vital-stress','migration','migration-cancelled')],'Vital and relocation records separate; named consent/cancel routes in authored tests.','Held-out census and workforce accounting under interactions lasting several generations.'),
 'A04':([*replays('welfare','society','recovery'),'evidence/civic-network/independent-audit.json'],'Nutrition, meals, hardship and relief routed to actual households in controlled fixtures.','Paired strain, access and readiness comparisons under concurrent migration and shock.'),
 'A05':([*replays('infrastructure','advanced','specializations'),'evidence/guild-placements/independent-audit.json'],'Workshop/energy/upkeep dependencies and situated tool production receipts.','Linked resource exhaustion, industry transport, shutoff/recovery and interface visibility as a combined scenario.'),
 'A06':([POST,*replays('culture-finance','negotiated','prices-shock','prices-control')],'Dated commerce, escrow single-credit and dated macro shock fixture—not universal pricing or liquidity.','Frozen replay comparison with matched openings and actual obligation resolution after price/credit shocks.'),
 'A07':([POST,BROWSER,*replays('government-forms','jurisdiction','jurisdiction-denied','arbitration')],'Actual alternative electorate and title access, scoped decline/authority, replay privacy.','Larger paired legal outcomes and neutral legal standing/reinstatement under simultaneous civic work.'),
 'A08':(['evidence/learning-release/independent-audit.json',*replays('heritage','culture-finance','institutions')],'Local institutions and culture use actual agents/savings/material.','Follow movement of retained heritage, changed education access and ceremony costs through longer matched branches.'),
 'A09':([POST,BROWSER,*replays('federation','accords','covenant-terms')],'Two to four party federation of this sandbox, voluntary consent, breach, repayment, relief and winding down.','Unbiased mixed-match relationship paths, larger variety of terms and optional regime transitions.'),
 'A10':([POST,*replays('crown-loss','recovery','migration','service-continuity'),'evidence/crown-view/browser.json'],'Separate board control and civilian administration, scoped right restored and grant purchased, joint peace vs denial, and private client withdrawal.','Combine displaced households, aftermath office eligibility and long service recovery, then show post-fork effects.'),
 'A11':([*replays('mobility','specializations','prices-shock'),'evidence/guild-placements/independent-audit.json'],'Household earnings, training-seats and computed differences in experimental authored cases.','Longer tax/wealth/mobility/resettlement interactions, repeatable offered-vs-accepted study conditions.'),
 'A12':([*replays('institutions','institutions-stress','vital'),'evidence/learning-release/independent-audit.json'],'Local knowledge and generational records, fixed progression trigger and related choices.','Confirm exposure across edited era paths, dry/wet maps, multiple occupations and genuine longer timed matches.'),
}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('original_ledger',type=Path)
    args=p.parse_args()
    original=json.loads(args.original_ledger.read_bytes())
    req={row['id']:row for row in original['requirements']}
    if len(req)!=27 or set(req)!=set(ROWS):
        raise ValueError('Original ledger and cross-reference do not cover the same 27 IDs')
    rows=[]
    for key,(paths,note,gap) in ROWS.items():
        items=[]
        for p in paths:
            file=ROOT/p
            if file.is_file() and file.stat().st_size:
                items.append({'path':p,'sha256':hashlib.sha256(file.read_bytes()).hexdigest(),'file_bytes':file.stat().st_size})
            else:items.append({'path':p,'status':'not found; not verified'})
        rows.append({'id':key,'title':req[key]['title'],'release_status':'open',
                     'checkpoint_mechanisms':note,'artifact_cross_references':items,'next_required_evidence':gap,
                     'original_acceptance':req[key]['latest_acceptance'],'original_amendment':req[key]['amended_acceptance']})
    print(json.dumps({'schema':'founding-lines/independent-scope-register/1',
        'source_worktree_revision':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
        'row_count':len(rows),'rows_closed_at_complete_release_level':0,
        'clock_source':'c56379a immutable timed freeze; no post-freeze add-on earns credit from those runs',
        'audience':'Private Studio QA; payloads can contain exact authored observations and states.',
        'rows':rows},indent=2,ensure_ascii=False))


if __name__=='__main__':main()
