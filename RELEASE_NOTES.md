# Founding Lines V1 public research prototype

This version makes the engine and an inspectable research package public. It includes a standalone offline viewer with three authored recordings, 81 recorded turns, source provenance, reproducibility commands, and a four-page technical report.

The authored demo is checked by re-resolving its captured actions and comparing the embedded records with their original files. It does not run a model. Source-file hashes and the release ZIP's contents are checked separately.

The full current-source suite's executed result is in `evidence/public-verification.json`, including regressions for portable defaults and explicitly enabled strict-host behavior. The earlier Studio acceptance evidence and the later source changes are distinguished in `docs/release-evidence.md`.

A limited in-app-browser localhost smoke passed: initial load, one turn advance, recording selection and one authored order/outcome inspector. Its console error log was empty. Direct-file and Safari acceptance remain unverified. The earlier private Studio delivery's A5 extraction/privacy gate also remains unfinished. This public V1 is a scoped source-and-authored-demo prototype, not a claim of full acceptance of that private package or the earlier development plan.

There is no completed four-model study, model ranking, human usability result or historical calibration. Private inference traces and weights are not included. Developed collaboratively with AI assistance; the project roles and provenance are documented in `CONTRIBUTIONS.md`.
