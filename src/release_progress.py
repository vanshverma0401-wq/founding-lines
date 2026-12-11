"""Populate a conservative, digest-linked acceptance ledger for Studio checkpoints."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

MAP={
 'P01':{'successful_resolution':('tests/test_founding_positions.py','Opt-in founding placements change recorded settlement and sight; fairness across arbitrary maps remains open.')},
 'P02':{'successful_resolution':('dist/release-qa/economic-openings-proof.json','Matched drought standing-work harvest and exact labor/stock accounting.')},
 'P03':{'successful_resolution':('dist/release-qa/politics-proof.json','Civilians preserved at the retiring seat; broader combined demographic ledger remains open.')},
 'P04':{'successful_resolution':('replays/scripted-economic-openings.json','Chosen meal reserve action coexists with crop work.')},
 'P05':{'successful_resolution':('replays/scripted-specializations.json','Work, prerequisite, cancellation, upkeep and restore for two physical roles.')},
 'P06':{'affordance':('dist/release-qa/economic-openings-proof.json','Disclosed charter path and actual ETA/quote visible to parties.'),
        'interruption':('dist/release-qa/economic-openings-proof.json','Reserved cargo canceled and refunded once; independent midway restore.'),
        'viewer':('dist/release-qa/candidate-709f2f/browser.json','Exact ZIP cargo history jump in Studio Chrome.')},
 'P07':{'successful_resolution':('replays/scripted-politics.json','Charter succession affects governor eligibility and civic continuity.')},
 'P08':{'affordance':('specialization.py','Alternative domain roles have recorded prerequisites and maintenance; broader education/era depth incomplete.')},
 'P09':{'successful_resolution':('dist/release-qa/politics-proof.json','Discovery, counteroffer and consent, actual payment and later breach.'),
        'negative':('dist/release-qa/politics-proof.json','Outsider cannot inspect private terms.')},
 'P10':{'successful_resolution':('replays/scripted-specializations.json','Visible local role progression in authored tests, not neutral evidence.')},
 'P11':{'successful_resolution':('dist/release-qa/politics-proof.json','Abstract outpost transfer, peace and surrender; involuntary terminal outcome not claimed.')},
 'P12':{'interruption':('dist/release-qa/economic-openings-proof.json','Interrupted cargo returns stock; later legal counter dispatch succeeds.')},
 'P13':{'persistence':('tests/test_founding_positions.py','Configuration changes a replay-pinned founding state; full UI fork workflow remains open.')},
 'P14':{'viewer':('dist/release-run/archive-chrome.json','Offline checksum seek, perspective and redaction checks in Studio Chrome.'),
        'negative':('dist/release-run/archive-chrome.json','Corrupted chunk refused; no browser network requests.')},
 'P15':{'affordance':('dist/release-run/setup-chrome.json','Config supports Studio/manual choices and hosted drafts, not hosted inference.')},
 'A01':{'affordance':('dist/release-qa/economic-openings-proof.json','Authorable public land charter routes; no new historical calibration.')},
 'A02':{'successful_resolution':('dist/release-qa/economic-openings-proof.json','Actual stream versus dry yields under same drought.')},
 'A03':{'persistence':('dist/release-qa/politics-proof.json','Retirement fixture preserves civilian population and separate inventories.')},
 'A04':{'successful_resolution':('replays/scripted-welfare.json','Existing authored quantity/quality and health access baseline, not breadth closure.')},
 'A05':{'successful_resolution':('replays/scripted-specializations.json','Verified workshop role inputs, expiry and restore.')},
 'A06':{'interruption':('dist/release-qa/economic-openings-proof.json','Canceled cargo receipt and conserved reserved goods.')},
 'A07':{'successful_resolution':('replays/scripted-politics.json','Dated terms, consent and charter status; broader jurisdiction remains open.')},
 'A08':{'affordance':('replays/scripted-heritage.json','Existing authored memorial/practice continuity, not empirical calibration.')},
 'A09':{'successful_resolution':('dist/release-qa/politics-proof.json','Paid aid, breach, and negotiated peace persisted without private leaks.')},
 'A10':{'successful_resolution':('dist/release-qa/politics-proof.json','Territory and caretaker continuity; independent large displacement cases open.')},
 'A11':{'affordance':('replays/scripted-welfare.json','Existing household access scenario with group state, not broad mobility proof.')},
 'A12':{'affordance':('tests/test_calendar_profile.py','Optional calendar preserves explicit round units and rejects incorrect pacing.')},
}
RESUME={
 'P01':'python3 -m unittest discover -s tests -p test_founding_positions.py',
 'P02':'python3 -m unittest discover -s tests -p test_economics.py',
 'P06':'python3 tests/release_acceptance_economy.py --help',
 'P09':'python3 -m unittest discover -s tests -p test_politics.py',
 'P15':'python3 timed_match.py --help',
 'A12':'python3 -m unittest discover -s tests -p test_calendar_profile.py',
}

def update(baseline,root,revision):
    d=json.loads(Path(baseline).read_text())
    d['schema']='fl.release-ledger.v1'
    d['scope_note']='Checkpoint only. Evidence moves forward but breadth, actual release proof and verification remain open.'
    for q in d['requirements']:
        k=q['id']
        assert q['status']=='open', 'prep is not a release sign-off'
        marks=q['closure_evidence']
        for key,(path,finding) in MAP.get(k,{}).items():
            p=root/path
            if p.is_file():marks[key]={'path':path,'sha256':sha256(p.read_bytes()).hexdigest(),'finding':finding}
        marks['revision']=revision
        marks['resume_command']=RESUME.get(k,'python3 -m unittest discover -s tests -q')
    return d

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('baseline',type=Path);p.add_argument('revision');p.add_argument('output',type=Path)
    a=p.parse_args()
    data=update(a.baseline,Path(__file__).resolve().parent,a.revision)
    a.output.write_text(json.dumps(data,indent=2)+'\n')
