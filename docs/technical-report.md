# Founding Lines: A Replayable Environment for Inspecting Language-Model Decisions

**Vansh Verma**

Working paper, December 2026. Not yet peer reviewed.

Developed collaboratively with AI assistance

## Abstract

Founding Lines is an experimental environment in which four language-model governors make decisions in a fictional regional strategy world. A deterministic Python engine separates legal opportunities, submitted actions, validation outcomes and persistent state changes. Each governor receives a restricted observation; the replay records the information available at decision time. An offline browser viewer supports playback, inspection and comparisons between the world and a governor's recorded perspective. The public V1 package contains source code, tests and three authored mechanics demonstrations. Historical development evidence includes two-model pilots and real-clock acceptance runs. Those records establish engineering capabilities and expose interface sensitivity; they do not establish a model ranking or broad behavioral conclusions. This report describes the artifact, its evidence boundaries and the remaining requirements for a controlled comparison.

## 1. Problem and scope

An agent's apparent failure to cooperate can have several causes: cooperation may have been unavailable, an interface may have hidden a legal target, a response may have failed validation, a deadline may have expired, or the model may have selected another valid action. An environment intended for behavioral research must preserve these distinctions. A visually plausible outcome alone is insufficient evidence about the decision process.

Founding Lines organizes the record around an explicit sequence: available opportunity, feasible target, submitted choice, validated order, resolved outcome. Its contribution at this stage is an inspectable research engineering artifact. The project does not claim a new planning algorithm or a comprehensive benchmark of agent intelligence.

The world is fictional. Food, timber, labor, water and financial balances are discrete game units. A season is an engine time step rather than a calibrated historical interval. Institutions, households, welfare measures and conflict rules are design assumptions. An illustrative Natural Earth coastline is a separate geographic input, not validation of social or economic dynamics.

## 2. Environment and implementation

Four seats begin in a regional map and act through structured orders. The engine exposes resource allocation and bounded choices for agriculture, construction, exploration, exchange, civic activity and territorial interaction. Optional modules add delayed contracts, water rights, household movement, public services, institutional succession, knowledge development and other mechanisms.

Each decision window freezes the seats' observations before actions resolve. An action specifies labor allocations and an order with a target and short public statement. The engine validates the response against the current observation and legal target set. Invalid responses, retries, genuine waits, world-state deferrals and scheduler fallbacks have separate records. A model's supplied statement is treated as its stated explanation; it is not evidence of hidden reasoning.

The state transition is deterministic given the scenario, committed state and accepted decisions. Scenario and replay digests bind the artifact to a particular configuration and action history. Deterministic replay reconstructs the committed outcomes; it does not reproduce a fresh stochastic inference trajectory.

The implementation uses Python's standard library for the engine and replay tooling. Browser interfaces are HTML, CSS and JavaScript, with graphics drawn from recorded state. Native local inference adapters use separately installed llama.cpp-compatible servers and weights. Native real-clock execution is outside the public release scope: it runs only on a machine its operator names in `FOUNDING_LINES_STUDIO_HOST`, launch stops early with an explanation otherwise, and published receipts carry the anonymized machine label `reference-host.local`. Installing models or running timed inference is not necessary to inspect the public demo.

## 3. Replay and inspection

The replay stores scenario identity, ordered observations, decision sources, validation information, events and state checkpoints. A viewer can present the whole world or one governor's recorded perspective. Seeking, playback and viewpoint changes affect inspection only; they do not issue orders or alter the run.

Two distribution needs are distinct. Exact research archives preserve enough information to audit captured inputs, responses and state. A spectator distribution requires physical omission of private material, not merely hiding it behind a viewpoint selector. The earlier private Studio release was not promoted because its extracted-package verification stopped before the required final privacy checks completed.

The public demo therefore uses only authored mechanics examples already tracked with the source. Each embedded decision is labeled scripted or inactive, and no model inference attempts are present. The build verifies the replay before embedding it and records its hashes and counts in a public manifest. These scenes demonstrate reachable mechanics while making no claim that a model voluntarily chose their actions.

The three public scenes cover economic openings, shared water rights and government forms. They illustrate the progression from a recorded action to its persistent consequences. Additional authored fixtures and tests remain in the source for inspection.

## 4. Validation evidence

There are three levels of evidence: the fresh public-snapshot checks, historical Studio execution records, and exploratory model behavior. They have different scopes and are reported separately.

**Public snapshot.** The code baseline is development revision `79861b70349292a8d6c05b689a6ea062d0fdd597`; the public source adds the host policy described in section 2 and portability regressions. A source provenance manifest pins exported files, including the parent adapter dependencies. Fresh replay verification checks the three authored demo recordings. A distribution scan checks for model weights, common credential formats, private chat links and machine-specific paths. For version 1.0.1 the full suite passed 868 tests on Linux, with one macOS-only clock probe skipped and no failures or errors; version 1.0.0 passed 882 tests on macOS. Regression tests cover native launch eligibility and receipt verification together, without inference. A scripted direct-file check of the viewer passed in headless Chrome on Linux; Safari and Firefox remain unverified. Detailed outcomes are recorded in the release evidence files.

**Historical Studio execution.** A saved 11 December receipt for checkpoint `da898923b2cf2882610fe4e56911a0d8ba037e75` reports 830 tests passing without failures, errors or skips. It reports the following genuine uninterrupted same-boot acceptance runs:

| Duration | Committed rounds | Accepted decisions | Missed windows / pauses |
|---|---:|---:|---:|
| 30 minutes | 32 | 128 | 0 / 0 |
| 60 minutes | 65 | 260 | 0 / 0 |
| 90 minutes | 98 | 392 | 0 / 0 |

Independent clock and replay checks were reported successful for all three presets. These are two-model acceptance runs totaling 195 rounds and 780 accepted decisions. Acceptance counts submitted decisions, not successful in-world outcomes or independent experimental replications. The source exported publicly includes subsequent editor and viewer patches, so those earlier Studio checks do not certify the later code.

A Studio Chrome harness reported 10 named groups passing. That count is neither an individual assertion count nor evidence for Safari or another device. These Studio records are historical, as of 11 December 2026. No live Studio recheck was performed for this public package, and preserved timed runs were not repeated. The private spectator package is outside the scope of this release.

## 5. Exploratory model observations

Development pilots used Qwen2.5 3B and Llama3.2 3B. The counts in this section come from private development records that are not in this repository, so they cannot be checked from the public files. An internal ledger summarizes 24 replays with 2,800 model decisions. Available actions and selected actions were often different: the ledger records only three harvest choices, no cleared neutral-model trade, and several frequently listed civic or industry orders that were never selected. Authored demonstrations of these mechanisms cannot be substituted for voluntary model use.

A ten-game founding-choice batch recorded 46 founding decisions and 1,200 seasonal decisions from models without fallbacks. In four shuffled-order games, the first listed founding candidate differed from the nearest candidate in all 16 initial decisions. Each model chose the first listed item in seven of its eight initial decisions. The games reused a world seed and candidate sets, and seats interacted. These results are descriptive evidence of interface sensitivity in the tested configuration, not an independently replicated general preference.

In the matched pilot, Qwen2.5 3B's priority-field rejections occurred in 13 of 20 attempts under the earlier condition and one of nine attempts with explicit limits and retry feedback. This is a descriptive observation from one configuration, not evidence of a causal effect across models, seeds or tasks.

The founding-choice batch overlaps the broader development evidence and is not added to it as an independent sample. Private exact prompts and outputs are withheld from the public package. The behavioral counts here are traceable development summaries, not fully reproducible public behavioral datasets.

## 6. Limitations and interpretation

The environment's rules are authored assumptions. Mechanics tests establish consistency with those rules rather than ecological validity, human strategic realism or historical accuracy. A fair start requires more than equal resource totals: geography, legal authority, action ordering, contact and opportunity timing also matter.

The current behavioral evidence involves two small model identities and few shared conditions. Per-turn and per-seat records are dependent within a match. The project therefore makes no significance claim from treating thousands of decisions as thousands of independent trials. No global winner, causal cooperation effect or broad model ranking is reported.

Many advanced systems have scripted success, refusal and interruption tests but little model uptake. Lack of uptake may reflect capability, cost, prompt presentation, target availability or other environmental choices. The evidence is insufficient to assign one explanation without controlled comparisons.

Native launchers retain their model, source, clock and filesystem requirements. Native timed matches and forks, including the Studio launcher that starts them, run only on an operator-configured machine (section 2); other tools keep optional hostname pinning. The public source is not a turnkey cross-platform inference service. Public V1 contains no four-model comparison results or model rankings. Separate research and validation work is outside the scope of this release. There is no human usability study.

## 7. Reproduction and next experiment

The public package supports a bounded reproducibility claim: an independent reader can inspect the source snapshot, verify the included authored replays, rebuild their offline viewer and check the distribution manifest without model access. Source identities and exact commands are in `reproducibility.md`; executed results are in `release-evidence.md` and the machine-readable evidence directory.

A next study should select one question before expanding the simulation. A suitable question is whether option presentation and explicit schema limits change valid response rates and action selection. The engine, legal opportunities, resource conditions, model snapshots, templates, retry policy, sampling configuration and outcome definitions should be frozen. Option order and text-limit treatment should be counterbalanced across independent sessions and held-out seeds. Invalid output, fallback, valid alternative choice and successful resolution should remain separate outcomes.

Public V1 contains no four-model comparison results or model rankings. Separate research and validation work is outside the scope of this release. A small number of rotations would still be a descriptive pilot; stronger conclusions require replication at the match or block level and sensitivity to scenario assumptions.

## 8. Contributions and artifact availability

Founding Lines was developed collaboratively with AI assistance. Vansh Verma directed project goals and scope; AI assistants contributed implementation, testing workflows, analysis and documentation.

The source and public V1 artifact are available at https://github.com/vanshverma0401-wq/founding-lines. No model weights, credentials, private inference traces or private Studio archives are distributed. Original code and documentation are MIT licensed.

The geographic sample is made with Natural Earth. The publisher's public-domain terms are at https://www.naturalearthdata.com/about/terms-of-use/; exact upstream identities and transformations are preserved in the geographic provenance files. No proprietary game artwork is included.

## Artifact references

1. `docs/source-provenance.json`: baseline and current public file hashes.
2. `demo/replay-manifest.json`: authored examples, replay identities and offline viewer hash.
3. `docs/release-evidence.md` and `evidence/`: executed public checks and historical/open gate distinctions.
4. `src/engine.py` and `src/replay_archive.py`: game state, deterministic resolution and replay storage.
