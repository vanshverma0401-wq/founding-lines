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

`source-provenance.json` records baseline hashes, current hashes and public additions, and lists removed development notes and withheld development-only files by hash. Public release files and the ZIP have separate checksums. Git commit hashes identify snapshots; they do not imply identical fresh model inference.

## Authored replay and demo

From the repository root:

```sh
python3 scripts/build_demo.py
python3 scripts/verify_public_release.py
```

The builder verifies all three embedded recordings by re-resolving their captured actions, requires authored decision sources, embeds the original records in the existing viewer template, and records hashes and counts in `demo/replay-manifest.json`. The verifier checks source provenance, embedded payload equality, source labels and release file policy. It needs no model, network or paid service.

Open `demo/Founding-Lines-V1.html` directly in a browser to view it. File-open support and the browser actually exercised are recorded in `release-evidence.md`; do not infer Safari or another device from those checks.

The scripted direct-file check uses Node.js, Google Chrome and the Playwright command-line tool. From the repository root (replace `<checkout>` with the absolute path):

```sh
npx --yes --package @playwright/cli playwright-cli -s=viewer open "file://<checkout>/demo/Founding-Lines-V1.html" --browser=chrome --config scripts/viewer-check.config.json
npx --yes --package @playwright/cli playwright-cli -s=viewer run-code --filename scripts/viewer-direct-file-check.js
npx --yes --package @playwright/cli playwright-cli -s=viewer close
```

The configuration file sets `allowUnrestrictedFileAccess`, which lets the browser tool open any local file, not only the viewer; use it only for this check. The script sets a 1440 by 900 viewport and saves four screenshots under `output/viewer-check/`: the whole-world and governor views used in the README, and two layout diagnostics at 1280 by 720 and 390 by 844. It prints its assertions' results. In a Git checkout `output/` is ignored. In an extracted release archive, run the browser check from a separate copy or delete `output/` afterwards: its screenshots are not part of the release inventory, so the release check would reject them.

## Engine test suite

```sh
cd src
python3 -m unittest discover -s tests
```

Replay, the viewer and the test suite need no host setting. Native real-clock execution with local models is outside the public release scope; an operator who runs it names the trusted machine first:

```sh
export FOUNDING_LINES_STUDIO_HOST="$(hostname)"
```

Without that variable, native launch stops before any work starts and explains why. A real-clock receipt is trusted only if it names that machine or carries `reference-host.local`, the anonymized label that replaces the machine name in published replays, receipts and manifests; that label is never accepted as a machine name. `FOUNDING_LINES_REQUIRE_STUDIO_HOST=1` additionally pins the other Studio tools to the configured machine; unset it or set it to `0` for the portable default. Model identities, source hashes, clock rules, locking and privacy checks are unaffected. The scripted replays were re-sealed after the placeholder was written, so their `replay_sha256` values differ from version 1.0.0; the recorded turns, decisions and states are unchanged. Regression tests cover launch eligibility and receipt verification together, without inference.

The HTML browser regression harnesses under `src/tests/` are development tools with explicit local Chrome paths. They are separate from the Python test suite and require the documented browser/runtime. The public release's browser walkthrough is reported separately.

## Model runs

Native model runs require separately obtained, correctly licensed GGUF weights and `llama-server`; no weights or private inference logs are included. Existing launch commands retain their filesystem conventions, native runtime requirements and model pins. The host policy is described above. This is not a general model-installation package. Public V1 contains no four-model comparison results or model rankings.

Full replay verification reproduces committed state from captured decisions. Fresh stochastic inference, cross-platform numerical equivalence and held-out behavioral replication are separate checks.
