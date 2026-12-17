# Founding Lines

Founding Lines studies how action presentation and validation rules affect language-model decisions in a shared strategy world. A deterministic engine records four governors' observations, legal choices and resolved outcomes; in four exploratory shuffled-order games, Qwen2.5 3B and Llama3.2 3B each chose the first listed candidate in **7/8 initial choices**. These are exploratory development observations from shared seeds and interacting seats, described with their limits in the [working paper](docs/technical-report.md) ([PDF](docs/Founding-Lines-Technical-Report.pdf)). Public V1 contains no four-model comparison results or model rankings. Separate research and validation work is outside the scope of this release.

**Status:** version 1.0.1, December 2026: a research prototype with an offline replay viewer and a working paper. What comes next is in the [roadmap](ROADMAP.md).

![The replay viewer showing the whole world: four towns on either side of a river, a timeline and an event log](docs/assets/viewer-whole-world.png)

*The offline replay viewer on an authored recording. It is a single HTML file, [`demo/Founding-Lines-V1.html`](demo/Founding-Lines-V1.html), with no server and no model.*

<details>
<summary>One governor's view at decision time, with what that seat could see and the order it submitted</summary>

![The viewer showing one governor's partial map, the observation summary, the submitted order and the before and after resources](docs/assets/viewer-governor-view.png)

</details>

## Run locally

Python 3.9+ on macOS or Linux is sufficient for deterministic replay. The full test suite includes a macOS native-clock probe. The engine uses the standard library; native inference requires separately installed model weights and `llama-server`. Native clock and launcher tools use Unix facilities and retain their documented runtime requirements.

```sh
git clone https://github.com/vanshverma0401-wq/founding-lines.git
cd founding-lines
python3 scripts/build_demo.py
python3 scripts/verify_public_release.py
cd src
python3 -m unittest discover -s tests
```

Full-suite verification of this version on Linux: **868 tests passed and 1 was skipped** (the macOS-only clock probe), with no failures or errors. Version 1.0.0 passed 882/882 on macOS; this version has fewer tests because development-only files were withheld. See the [executed test evidence](docs/release-evidence.md); the historical 830-test Studio run is described separately below.

Replay, the viewer and the tests run on any machine. **Native real-clock execution with local models is outside the public release scope.** It runs only on a machine whose name the operator sets in `FOUNDING_LINES_STUDIO_HOST`; without that setting, native launch stops before any work starts and says why, and a real-clock receipt is trusted only if it names that machine or carries `reference-host.local`, the anonymized label that published replays and receipts use instead of a machine name. `FOUNDING_LINES_REQUIRE_STUDIO_HOST=1` additionally pins the other Studio tools to the configured machine. None of this relaxes model, source, clock, privacy or lock checks. Version 1.0.0's replays, which carried the original machine name, remain in this repository's history.

```sh
python3 timed_match.py --help
python3 experiment.py verify replays/scripted-economic-openings.json
python3 experiment.py preview scenario-full-scope-candidate.json
```

## Offline demo

Open `demo/Founding-Lines-V1.html` from a clone of this repository, or from the release archive, in a browser. The three recordings demonstrate economic development, shared water rights and government forms. They are authored mechanics examples and contain no model inference traces.

Choose a recording, play or seek through the timeline, inspect a town or event, and compare Whole world with one governor's recorded view. The viewer does not submit orders. A limited in-app-browser localhost smoke passed. Opened directly as a file, the viewer also passed a scripted check in headless Chrome on Linux on December 17, 2026: all three recordings loaded, seeking and playing advanced the turn, one recorded seat view opened, and there were no console or page errors. The script is `scripts/viewer-direct-file-check.js` ([executed checks](docs/release-evidence.md)). Safari and Firefox remain unverified.

## Research and evidence

- [Working paper](docs/technical-report.md) and [PDF](docs/Founding-Lines-Technical-Report.pdf): methods, exploratory observations and limitations.
- [Executed checks](docs/release-evidence.md): local tests, historical Studio runs and package boundaries.
- [Reproducibility](docs/reproducibility.md): source identities and commands.
- [Contributions](CONTRIBUTIONS.md): project roles and external data.

A historical Studio version recorded 830 passing tests and real 30-, 60- and 90-minute acceptance runs totaling 195 rounds and 780 accepted decisions. These are two-model engineering acceptance runs, not independent behavioral replications. The source baseline is `79861b70349292a8d6c05b689a6ea062d0fdd597`; current source hashes and the changes made for the public release are recorded in `docs/source-provenance.json`.

The environment uses fictional rules and game units. Many advanced mechanisms have authored demonstrations but little or no voluntary model uptake. Public V1 contains no four-model comparison results or model rankings. Separate research and validation work is outside the scope of this release. There is no causal cooperation result, historical calibration or human usability study.

Developed collaboratively with AI assistance; concrete roles are described in [CONTRIBUTIONS.md](CONTRIBUTIONS.md). Original code is [MIT licensed](LICENSE). The separate Natural Earth geographic sample retains its public-domain notice and provenance. Model weights, credentials, private inference traces and private Studio archives are not distributed.
