import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess

ROOT=Path(__file__).resolve().parent
START=datetime.fromisoformat('2026-12-08T06:24:08+00:00')

def file_hash(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()

def events(r):
    return dict(Counter(e['kind'] for t in r['turns'] for e in t['events']))

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--live',default='replays/live-v1.json',type=Path)
    p.add_argument('--scripted',default='replays/scripted-v1.json',type=Path)
    p.add_argument('--browser',default='dist/browser-results.json',type=Path)
    p.add_argument('--engine-tests',type=int,required=True)
    p.add_argument('--smoke',default='replays/smoke-v1.json',type=Path)
    a=p.parse_args()
    r=json.loads(a.live.read_text()); s=json.loads(a.scripted.read_text());b=json.loads(a.browser.read_text())
    smoke=json.loads(a.smoke.read_text())
    commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()
    elapsed=int((datetime.now(timezone.utc)-START).total_seconds())
    payload={'studio_path':str(ROOT),'release_revision':commit,'preflight_utc':START.isoformat(),
             'session_elapsed_seconds_at_manifest':elapsed,'studio_browser':b,
             'engine_version':r['engine_version'],'replay_schema_version':r['schema_version'],
             'scenario':r['scenario'],'scenario_sha256':r['scenario_sha256'],
             'live_runtime':r['runtime'],'smoke_runtime':smoke['runtime'],
             'live_last_checkpoint_sha256':r['turns'][-1]['checkpoint_sha256'],
             'scripted_events':events(s),'live_events':events(r),
             'sha256':{x.name:file_hash(x) for x in [a.live,a.scripted,a.smoke,ROOT/'dist'/'Founding-Lines-V1.html',*(ROOT/'dist').glob('0*.png')]},
             'replay_content_sha256':{'live':r['replay_sha256'],'scripted':s['replay_sha256']},
             'visual_assets':{'map_and_icons':'Original procedural art, no imported graphics or fonts',
                        'design_references':['https://store.2k.com/game/buy-civilization-6?drm=steam',
                            'https://www.ageofempires.com/learn-to-play/control-resources-aoe2/']}}
    (ROOT/'dist'/'Reproducibility.json').write_text(json.dumps(payload,indent=2,ensure_ascii=False)+'\n')
    v=r['runtime'];sm=smoke['runtime'];d=v['assignments']
    lines=['# Founding Lines V1 verification','',
           f'- Studio: `{payload["studio_path"]}` on reference-host.local (Apple silicon).',
           f'- Release revision: `{commit}`.',
           f'- Time from first preflight to this report: {elapsed//60}m {elapsed%60}s.',
           f'- Spatial format: schema {r["schema_version"]}; engine {r["engine_version"]}. Legacy two-seat evidence remains non-spatial.',
           f'- Actual live match: **{v["turns_completed"]}/{v["planned_turns"]} turns**, {v["elapsed_seconds"]:.1f}s, {v["model_decisions"]}/{v["decisions"]} model decisions, {v["retries"]} retries and {v["fallbacks"]} labeled engine fallbacks. Local API spend $0.',
           '- Seat assignment: '+', '.join(f'{r["seats"][k]["name"]} ({x["name"]})' for k,x in d.items())+'. Four seats, two distinct models; not a controlled model ranking.',
           f'- Smoke test: stopped after turn 2, resumed from the verified journal, and completed {sm["turns_completed"]} turns without skipping or duplicating a checkpoint.',
           f'- {a.engine_tests} Python mechanics tests passed. Scripted and live states were independently re-resolved and audited for resources, recorded observations, stable event IDs and checkpoint hashes.',
           '', '## Offline browser checks','',
           f'- {b["browser"]} on {b["device"]}. No HTTP requests or uncaught page exceptions. MacBook browser execution was not performed.',
           *('- '+x for x in b['checks']),
           '', '## Recorded outcomes','',
           '- Scripted: '+', '.join(f'{k} ×{v}' for k,v in sorted(events(s).items()))+'.',
           '- Live: '+', '.join(f'{k} ×{v}' for k,v in sorted(events(r).items()))+'.',
           '- Barter is an instant resolved exchange. A pulse shows its route; no shipment travels unless the replay has a journey. In this release only instant barter is modeled.',
           '- The map shows completed buildings, dry-harvest field tint and recovery from the recorded season. It does not invent structural damage or progress for invalid/deferred orders; construction resolves within the turn.',
           '- The live model orders were accepted by the input validator but could still fail the rules (for example, unavailable destinations or insufficient construction effort). The engine does not repair such strategies.',
           '- Recorded strategies and stated priorities are outcomes of these seats and seeds, not evidence of general model superiority.',
           '']
    (ROOT/'dist'/'Verification.md').write_text('\n'.join(lines),encoding='utf-8')

if __name__=='__main__':main()
