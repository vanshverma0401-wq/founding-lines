# Founding Lines V1 public research prototype

## Version 1.0.1 (December 2026)

A cleanup of the public package. No rule of the engine, authored recording or reported observation changed.

- The machine name recorded in the source, tests, manifests and replays is replaced by the placeholder `reference-host.local`. The scripted replays were re-sealed afterwards, so their `replay_sha256` values differ from 1.0.0; their turns, decisions and states are the same, and the 38 current-schema recordings still verify by re-resolution (the legacy exception is below).
- 18 development-only files (pilot and study runners, a choice-interface probe, planning ledgers and their tests) and one preflight record with machine details are no longer part of the public source, and timing measurements were removed from the long-run pins. `docs/source-provenance.json` lists removed and withheld files by hash only.
- Native real-clock execution now needs an operator-configured machine (`FOUNDING_LINES_STUDIO_HOST`) and stops early without it; receipt verification trusts the same machine or the anonymized label. This fixes new real-clock receipts failing verification after the machine name was replaced.
- `scripted-v1.json` is identified as a historical compatibility fixture: its digest is checked, but the V1 engine needed to re-resolve it is not in this repository.
- The release check now enforces a file inventory, scans every text file, and also rejects withheld files after whitespace normalization; the automatic workflow fails if rebuilding the demo changes any committed file.
- The viewer's seat selector reads "Recorded seat view" for authored recordings.
- README: status line, two viewer screenshots, a scripted direct-file check of the viewer (`scripts/viewer-direct-file-check.js`) and its result on Linux.
- New `ROADMAP.md`. Public V1 contains no four-model comparison results or model rankings. Separate research and validation work is outside the scope of this release.
- The working paper describes the host policy and the 1.0.1 checks, states the matched-pilot rejection counts descriptively, marks the Studio records as historical and uses the public-scope statement; the PDF was re-rendered.
- Checks of this version are in `docs/release-evidence.md` and `evidence/v1.0.1-linux-checks.json`. The files `evidence/public-verification.json`, `evidence/browser-walkthrough.json` and `evidence/unit-suite.txt` remain the record of version 1.0.0.

## Version 1.0.0 (11 December 2026)

This version makes the engine and an inspectable research package public. It includes a standalone offline viewer with three authored recordings, 81 recorded turns, source provenance, reproducibility commands, and a four-page technical report.

The authored demo is checked by re-resolving its captured actions and comparing the embedded records with their original files. It does not run a model. Source-file hashes and the release ZIP's contents are checked separately.

The full current-source suite's executed result is in `evidence/public-verification.json`, including regressions for portable defaults and explicitly enabled strict-host behavior. The earlier Studio acceptance evidence and the later source changes are distinguished in `docs/release-evidence.md`.

A limited in-app-browser localhost smoke passed: initial load, one turn advance, recording selection and one authored order/outcome inspector. Its console error log was empty. Direct-file and Safari acceptance remain unverified. The earlier private Studio delivery's A5 extraction/privacy gate also remains unfinished. This public V1 is a scoped source-and-authored-demo prototype, not a claim of full acceptance of that private package or the earlier development plan.

There is no completed four-model study, model ranking, human usability result or historical calibration. Private inference traces and weights are not included. Developed collaboratively with AI assistance; the project roles and provenance are documented in `CONTRIBUTIONS.md`.
