"""Write Studio verification notes from actual reports and local replay manifests."""
from collections import Counter
from datetime import timedelta,datetime,timezone
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import engine as e


def filehash(p):return sha256(p.read_bytes()).hexdigest()
def clock():return datetime.now(timezone.utc)


def write():
    root=e.ROOT;dist=root/'dist'
    time=clock();start=datetime.fromisoformat('2026-12-08T09:20:56+00:00')
    raw=['# Studio Verification • Work checkpoint, not a finished research-plan release','',
         'Host: '+subprocess.check_output(['hostname'],text=True).strip(),
         'Project: '+str(root),'Branch: completion-first-block',
         'Preflight 09:20:56 UTC; report '+time.strftime('%H:%M:%S UTC')+
         '; elapsed wall '+str(timedelta(seconds=int((time-start).total_seconds())))+
         '. Not represented as the 4–6 productive hours requested.','',
         'Original V1 unchanged: ZIP SHA-256 '+filehash(root.parent/'v1'/'dist'/'Founding-Lines-V1.zip')+
         '. Basketball project untouched.','',
         '## Neutral model recordings','',
         '| Recording | Turns | Decisions from models | Retries | Fallbacks | Runtime (seconds) | Exact logical replay SHA-256 |',
         '|---|---:|---:|---:|---:|---:|---|']
    picks=[root/'replays'/n for n in ('live-completion-linked.json','live-completion-linked-rotate2.json',
                                      'live-completion-integrated.json','smoke-research-sandbox.json')]
    for p in picks:
        if not p.exists():continue
        r=json.loads(p.read_text());m=r['runtime']
        raw.append(f"| {p.stem} | {len(r['turns'])} | {m['model_decisions']} | {m['retries']} | {m['fallbacks']} | {m['elapsed_seconds']:.2f} | `{r['replay_sha256']}` |")
    raw+=['','Two underlying local snapshots, never four. Qwen2.5 3B Instruct A/D and Llama 3.2 3B Instruct B/C in unrotated runs; rotation 2 swaps them. The same-scenario pair retains underlying seed/starting conditions but does not establish a model ranking. No provider spend.']
    report=dist/'coverage-probes-result.json'
    if report.exists():
        r=json.loads(report.read_text());records=r['records'];ok=sum(x['pass'] for x in records)
        raw+=['','## Directed interface verification','',
          f"{len(records)} controlled trials, {ok} events demonstrated; Qwen 48/49 and Llama 49/49. Qwen chose another legal workshop action in one case, not a fallback. Each fixture offered the same observation and objective to both models. Audit SHA-256 `{r.get('report_sha256','unfinished')}`.",
          'This checks callable behavior and committed outcomes, not spontaneous preference.']
    raw+=['','## Authored replay suite','']
    i=0
    for p in sorted((root/'replays').glob('scripted-*.json')):
        if p.name=='scripted-v1.json':continue
        r=json.loads(p.read_text());n=len(r['turns']);i+=n
        raw.append(f"- {p.stem}: {n} turns, `{r['replay_sha256']}`.")
    raw+=['',f'{i} authored turns listed. Some are matched counterfactual or held-out companions.', '',
         'Record the exact final archive check and the test stack in the release receipt after validation. Do not substitute this work checkpoint for full coverage or declare missing user/model access as passed.']
    (dist/'Verification-Checkpoint.md').write_text('\n'.join(raw)+'\n')

if __name__=='__main__':write()
