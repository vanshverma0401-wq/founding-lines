# Reproduce the public V1 package

The deterministic engine uses the Python standard library. The native inference workflow is separate and is not needed to inspect the demo or run replay verification. The native clock probe uses macOS `sysctl`; hostname pinning is an independent, optional setting.

## Identities

| Component | Identity |
|---|---|
| Code baseline | `79861b70349292a8d6c05b689a6ea062d0fdd597` |
| Historical Studio checkpoint | `da898923b2cf2882610fe4e56911a0d8ba037e75` |
| Schema / engine label | schema 3 / `riven-vale/1.1` |
| Baseline parent match.py SHA-256 | `8803c74058d185e8b54171e96ae0395f4db3ffd499dedf74b8c06cc52d9778d7` |
| Baseline parent sim.py SHA-256 | `73f15bdeddf41b952c4b9ede343c84348f8496955c1bff8d72a211d6631cf0c0` |

`source-provenance.json` records baseline hashes, current hashes, public additions and removed development notes separately. Public release files and the ZIP have separate checksums. Git commit hashes identify snapshots; they do not imply identical fresh model inference.

## Authored replay and demo

From the repository root:

```sh
python3 scripts/build_demo.py
python3 scripts/verify_public_release.py
```

The builder verifies all three embedded recordings by re-resolving their captured actions, requires authored decision sources, embeds the original records in the existing viewer template, and records hashes and counts in `demo/replay-manifest.json`. The verifier checks source provenance, embedded payload equality, source labels and release file policy. It needs no model, network or paid service.

Open `demo/Founding-Lines-V1.html` directly in a browser to view it. File-open support and the browser actually exercised are recorded in `release-evidence.md`; do not infer Safari or another device from those checks.

## Engine test suite

```sh
cd src
python3 -m unittest discover -s tests
```

Current-machine hostname checks are off by default. Set the following variable to require the original hostname:

```sh
export FOUNDING_LINES_REQUIRE_STUDIO_HOST=1
```

Strict mode requires `Mac-Studio.local`; unset the variable or set it to `0` for the portable default. Model identities, source hashes, clock rules, locking, privacy checks and historical receipt identities are unaffected. Regression tests cover both policies without inference.

The HTML browser regression harnesses under `src/tests/` are development tools with explicit local Chrome paths. They are separate from the Python test suite and require the documented browser/runtime. The public release's browser walkthrough is reported separately.

## Model runs

Native model runs require separately obtained, correctly licensed GGUF weights and `llama-server`; no weights or private inference logs are included. Existing launch commands retain their filesystem conventions, native runtime requirements and model pins. The optional hostname policy is described above. This is not a general model-installation package. The registered four-model workflow in `src/study_four_local.py` describes future work, not completed comparative results.

Full replay verification reproduces committed state from captured decisions. Fresh stochastic inference, cross-platform numerical equivalence and held-out behavioral replication are separate checks.
