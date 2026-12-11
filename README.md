# Founding Lines

Founding Lines studies how action presentation and validation rules affect language-model decisions in a shared strategy world. A deterministic engine records four governors' observations, legal choices and resolved outcomes; in four exploratory shuffled-order games, Qwen2.5 3B and Llama3.2 3B each chose the first listed candidate in **7/8 initial choices**. The [working paper](docs/technical-report.md) ([PDF](docs/Founding-Lines-Technical-Report.pdf)) describes the shared-seed, interacting-seat limitations and uses these observations to motivate a planned four-model comparison.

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

Fresh local full-suite verification: **882/882 tests passed in 700.773 seconds**, with **0 failures, errors or skips**. See the [executed test evidence](docs/release-evidence.md); the historical 830-test Studio run is described separately below.

Hostname pinning is **off by default**. To require the original execution hostname, set `FOUNDING_LINES_REQUIRE_STUDIO_HOST=1`; any other value, including `0`, leaves that optional check disabled. This setting controls current-machine checks; it does not rewrite historical replay host identities or relax model, source, clock, privacy or lock checks.

```sh
FOUNDING_LINES_REQUIRE_STUDIO_HOST=1 python3 timed_match.py --help
python3 experiment.py verify replays/scripted-economic-openings.json
python3 experiment.py preview scenario-full-scope-candidate.json
```

## Offline demo

Download and extract **Founding-Lines-V1-Public.zip** from the [V1 release](https://github.com/vanshverma0401-wq/founding-lines/releases/tag/v1.0.0), then open `demo/Founding-Lines-V1.html` in a browser. The three recordings demonstrate economic development, shared water rights and government forms. They are authored mechanics examples and contain no model inference traces.

Choose a recording, play or seek through the timeline, inspect a town or event, and compare Whole world with one governor's recorded view. The viewer does not submit orders. A limited in-app-browser localhost smoke passed; direct-file and Safari acceptance remain unverified.

## Research and evidence

- [Working paper](docs/technical-report.md) and [PDF](docs/Founding-Lines-Technical-Report.pdf): methods, exploratory observations and limitations.
- [Executed checks](docs/release-evidence.md): local tests, historical Studio runs and package boundaries.
- [Reproducibility](docs/reproducibility.md): source identities and commands.
- [Contributions](CONTRIBUTIONS.md): project roles and external data.

A historical Studio version recorded 830 passing tests and real 30-, 60- and 90-minute acceptance runs totaling 195 rounds and 780 accepted decisions. These are two-model engineering acceptance runs, not independent behavioral replications. The source baseline is `79861b70349292a8d6c05b689a6ea062d0fdd597`; current source hashes and the public portability changes are recorded in `docs/source-provenance.json`.

The environment uses fictional rules and game units. Many advanced mechanisms have authored demonstrations but little or no voluntary model uptake. The four-model qualification and registered comparison remain unfinished; there is no model ranking, causal cooperation result, historical calibration or human usability study.

Developed collaboratively with AI assistance; concrete roles are described in [CONTRIBUTIONS.md](CONTRIBUTIONS.md). Original code is [MIT licensed](LICENSE). The separate Natural Earth geographic sample retains its public-domain notice and provenance. Model weights, credentials, private inference traces and private Studio archives are not distributed.
