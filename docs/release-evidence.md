# V1 release evidence

The checks below apply to the public code and authored demonstration package. Historical Studio runs and unfinished private-package gates are identified separately.

## Fresh public-package checks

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

## Open private-delivery gates

The earlier private checkpoint stopped at extracted-package verification when its wrapper lacked an import path for `replay_archive`. Its builder had succeeded. Full endpoint, damaged-chunk and physical spectator-redaction checks on that extracted package remain unverified. The private exact ZIP and sealed timed archives remain on the Studio; they are not included here.

The final Studio requirement ledger, four-model context/timing qualification, four registered rotations, final exact-package checks and target-device QA were not completed by that checkpoint. This public release does not claim them.

The release-preparation machine could not resolve the Studio hostname; no live Studio recheck was performed for this package. Preserved runs were not repeated. The public V1 deliberately ships independently verified authored material instead of transferring the unverified private delivery.

## Exploratory behavior

An internal ledger summarizes 24 two-model replays with 2,800 model decisions. It records three harvest choices, no cleared neutral-model trade, and several frequently available actions never selected. A later ten-game founding-choice batch recorded 46 founding and 1,200 seasonal model decisions without fallbacks. Those batches overlap the broader development evidence and are not pooled as independent samples.

In the four shuffled-order founding games, both Qwen2.5 3B and Llama3.2 3B chose the first listed candidate in 7/8 initial choices. The same seed/site sets and interacting seats make this a descriptive pilot. Stating text limits reduced priority-field rejections in the matched pilot, but it does not establish a general effect across models or scenarios. Private raw inputs/outputs are withheld; these numbers are documented historical summaries, not independently reproducible public behavioral results.

## Known product limits

- Fictional rules and game units; no historical or economic calibration.
- Many advanced mechanisms have authored success/failure evidence but little or no voluntary model uptake.
- Native inference and fork launchers retain their native runtime, model, source and filesystem requirements. Hostname pinning is optional and off by default.
- No completed four-distinct-model comparison, causal claim, global model ranking or human usability study.
- The earlier 27-item plan remains broader than this V1 prototype scope. Public V1 is a versioned research artifact with stated limits.
