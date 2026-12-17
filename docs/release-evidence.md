# V1 release evidence

The checks below apply to the public code and authored demonstration package. Historical Studio runs and unfinished private-package gates are identified separately. Version 1.0.1 has its own section; the section after it records version 1.0.0 as it was checked on December 11, 2026.

## Version 1.0.1 checks on Linux, December 17, 2026

Run by Claude (AI assistant) on December 17, 2026, in two fresh clones of public commit `be7f03a`, each with the version 1.0.1 changes applied as a patch and nothing else changed. In the first, the demo rebuild, the release check and the browser check ran; that browser check saved both screenshots. In the second, the release ZIP was built from the final files, and the full test suite ran in the extracted ZIP, followed by the release check again. Machine-readable results are in `../evidence/v1.0.1-linux-checks.json` and the test output is in `../evidence/v1.0.1-linux-unit-suite.txt`.

Environment: Ubuntu 24.04 x86_64, Python 3.13.18, Node.js 22.23.5, Google Chrome for Testing 158.0.8127.88 (headless) driven by `@playwright/cli`.

- `python3 scripts/build_demo.py`: the three authored recordings re-resolved (81 turns) and the viewer was rebuilt with no change to the committed files. Viewer SHA-256 `d02f77eb07a0c648fc2f557ecf43141634fcef482a88133e964a20b8a4d14f56`.
- `python3 scripts/verify_public_release.py`: 469 source files matched `docs/source-provenance.json`, every tracked file is in the release inventory, the three embedded recordings matched their files, no file taken out since 1.0.0 was present (the 38 removed development notes are checked by exact hash; the 19 withheld files by exact hash and by a whitespace-normalized hash), and the distribution scan of every text file passed. Its regression tests, `src/tests/test_release_verifier.py`, confirm that an extra file, a reformatted copy of a (synthetic) withheld file, a home-folder path in a `.js`, `.txt` or `.cff` file, and a checksum file or cache file outside the places an extracted archive may hold them each fail the check. The same tests pass in an extracted release ZIP.
- The repository's workflow, `.github/workflows/public-artifact.yml`, now rebuilds the demo, fails if the rebuild changes any committed file (`git diff --exit-code`), and then runs the release check.
- `python3 -m unittest discover -s tests` in `src` of the extracted release ZIP: ran 869 tests; **868 passed, 1 skipped**, no failures or errors. The skip is the macOS-only native clock probe. Version 1.0.0 ran 882 tests on macOS; the difference comes from the withheld development-only files and the new host-policy regressions. Running `scripts/verify_public_release.py` again afterwards passed, so the tests leave no stray files in the release tree.
- Release ZIP: `scripts/package_release.py` built the archive (CRC read-back passed) in the second clone; in the extracted copy the release check passed, the demo rebuilt to the same viewer hash, and the full suite above ran.
- Direct-file viewer check, `scripts/viewer-direct-file-check.js`, viewport 1440 by 900, with `demo/Founding-Lines-V1.html` opened from a `file:` address:

| Recording | Turns | Opened at | Sought to | After Play | Seats listed | Seat view opened |
|---|---:|---:|---:|---:|---:|---|
| Economic openings | 36 | turn 1 | turn 18 | turn 19 | 4 | yes |
| Finite Spring Rights | 23 | turn 1 | turn 11 | turn 12 | 4 | yes |
| Constitutional Weights | 22 | turn 1 | turn 11 | turn 12 | 4 | yes |

  The seat selector read "Recorded seat view" for all three. Console errors: 0. Page errors: 0.
- Both screenshots, `assets/viewer-whole-world.png` and `assets/viewer-governor-view.png`, were saved by that run at 1440 by 900. They show authored recordings, not model behavior.
- Known layout limit: at phone width (390 by 844) the toolbar covers the resource cards, as the same run's layout screenshot shows, and a macOS review saw it overlap a resource card at 1280 by 720. This is to be fixed before a hosted viewer is offered.

This is a scripted smoke check of loading, seeking, playing and one seat view per recording. It does not cover every panel, the scenario editor, file export, Safari or Firefox.

### What changed in the source for 1.0.1

- The recorded machine name is replaced by the placeholder `reference-host.local` in the source, tests, manifests and replays. The 39 distinct scripted replays were re-sealed, so each `replay_sha256` differs from 1.0.0. Turns, decisions, states and checkpoint digests are unchanged. The 38 current-schema recordings verify by re-resolution with the current engine. The 39th, `scripted-v1.json` (two identical copies, in `src/replays/` and `v1/replays/`), is a historical compatibility fixture in the original V1 format: its digest is checked, but it is not re-resolved here, because the V1 engine is not part of this repository and `experiment.py verify` reports "V1 verifier not installed" for it.
- 19 files are withheld and listed by hash in `source-provenance.json`: 18 development-only source and test files, including a private choice-interface probe and its checker, and one preflight record with machine details that no code reads. Timing measurements were removed from `src/manifests/long-run-pins.json`. No engine module or authored recording was removed.
- Native real-clock execution needs an operator-configured machine (`FOUNDING_LINES_STUDIO_HOST`); launch stops early without it, and receipt verification trusts the same machine or the anonymized label of archived receipts. Version 1.0.0 kept the original machine name. An unpublished 1.0.1 candidate replaced it with the placeholder but left the receipt checks requiring the placeholder, so a new real-clock receipt would have failed verification after its run; this release fixes that before publication, and regression tests now cover launch and verification together. The receipt check only confirms that a receipt names an accepted machine label. It is not independent proof that a real-clock run took place.
- The viewer's seat selector reads "Recorded seat view" for authored recordings.

## Version 1.0.0 public-package checks, December 11, 2026

This section and the files `../evidence/public-verification.json`, `../evidence/browser-walkthrough.json` and `../evidence/unit-suite.txt` describe version 1.0.0 on macOS. They are kept unchanged as that version's record: their file counts, source digest and viewer hash are those of 1.0.0, not of the current files.

Machine, command results, replay counts and browser observations are recorded in `../evidence/public-verification.json` and `../evidence/browser-walkthrough.json`. All 486 current source/dependency/legacy-fixture hashes and the three embedded authored records matched. The three recordings re-resolved successfully: 81 turns and 324 scripted decisions. The executable demo script passed a Node syntax check. The PDF was rendered and all four pages inspected.

The full unit suite passed **882/882 tests** in **700.773 seconds**, with no failures, errors or skips. Its result is recorded in `../evidence/public-verification.json`; `../evidence/unit-suite.txt` preserves its output with local filesystem paths replaced by `<PUBLIC_REPO>`. Hostname checks are off by default and can be enabled with `FOUNDING_LINES_REQUIRE_STUDIO_HOST=1`. Regression tests cover default portability, enabled strict-host behavior, actual-host metadata and packaging without the removed development notes.

A limited in-app-browser smoke passed over localhost: initial economic recording, one turn advance with resource/event changes, Finite Spring Rights selection, an Alderbank authored-order/outcome inspector, closing the inspector and returning to the economic recording. A narrow side-panel screenshot was inspected and the console error log was empty. The in-app browser policy blocked file URLs, so direct-file operation was not tested. No Safari, wide-layout or complete browser-regression acceptance is claimed.

Public release archives carry a SHA-256 checksum and a manifest of their contents.

The public demo contains three authored examples. It contains no autonomous model match, model ranking or private model response trace. Its successful mechanics do not establish that a model voluntarily selected those actions.

## Historical Studio checkpoint

The saved 11 December receipt for revision `da898923b2cf2882610fe4e56911a0d8ba037e75` reports:

- 830 tests passed, no failures, errors or skips.
- Real 30-minute acceptance: 32 rounds and 128 accepted decisions.
- Real 60-minute acceptance: 65 rounds and 260 accepted decisions.
- Real 90-minute acceptance: 98 rounds and 392 accepted decisions.
- No missed windows or pauses; same-boot clock audits and replay verification passed for the three presets.
- Studio Chrome harness: 10 named check groups passed. This is not an individual assertion count or a MacBook/Safari certification.

These are acceptance runs using two model identities. Their 780 accepted decisions are not independent behavioral replications or proof that the selected in-world actions succeeded. The public snapshot includes later editor/viewer changes and has its own local checks.

Public V1 contains no four-model comparison results or model rankings. Separate research and validation work is outside the scope of this release.

## Exploratory behavior

Development records summarize 24 two-model replays with 2,800 model decisions. They record three harvest choices, no cleared neutral-model trade, and several frequently available actions never selected. A later ten-game founding-choice batch recorded 46 founding and 1,200 seasonal model decisions without fallbacks. Those batches overlap the broader development evidence and are not pooled as independent samples.

In the four shuffled-order founding games, both Qwen2.5 3B and Llama3.2 3B chose the first listed candidate in 7/8 initial choices. The same seed/site sets and interacting seats make this a descriptive pilot. In the matched pilot, Qwen2.5 3B's priority-field rejections occurred in 13 of 20 attempts under the earlier condition and one of nine attempts with explicit limits and retry feedback; this does not establish a general effect across models or scenarios. Private raw inputs/outputs are withheld; these numbers are documented historical summaries, not independently reproducible public behavioral results.

## Known product limits

- Fictional rules and game units; no historical or economic calibration.
- Many advanced mechanisms have authored success/failure evidence but little or no voluntary model uptake.
- Native inference and fork launchers retain their native runtime, model, source and filesystem requirements. Native timed matches and forks, including the Studio launcher that starts them, run only on an operator-configured machine; other tools keep optional hostname pinning (`FOUNDING_LINES_REQUIRE_STUDIO_HOST=1`).
- No four-model comparison results, causal claim, global model ranking or human usability study.
- Public V1 contains no four-model comparison results or model rankings. Separate research and validation work is outside the scope of this release.
