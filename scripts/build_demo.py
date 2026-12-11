"""Build the public authored-only offline demo without inference or external services."""
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import engine

EXAMPLES = (
    "scripted-economic-openings.json",
    "scripted-watershed-rights.json",
    "scripted-government-forms.json",
)


def main():
    records = []
    manifest = []
    for name in EXAMPLES:
        path = ROOT / "src" / "replays" / name
        raw = path.read_bytes()
        replay = json.loads(raw)
        engine.verify(replay)
        if replay.get("mode") != "scripted":
            raise ValueError("Public demo requires an authored replay: " + name)
        decisions = [d for t in replay["turns"] for d in t["decisions"].values()]
        if any(d.get("source") not in {"scripted", "inactive"} or d.get("attempts") for d in decisions):
            raise ValueError("Public demo must not contain inference traces: " + name)
        records.append(replay)
        manifest.append({"file": name, "file_sha256": hashlib.sha256(raw).hexdigest(),
                         "replay_sha256": replay["replay_sha256"], "turns": len(replay["turns"]),
                         "decisions": len(decisions), "mode": "scripted"})
    template = (ROOT / "src" / "viewer-v1.template.html").read_text()
    if template.count("__V1_REPLAYS__") != 1:
        raise ValueError("Expected one viewer payload token")
    payload = json.dumps(records, ensure_ascii=True, separators=(",", ":")).replace("<", r"\u003c")
    page = template.replace("__V1_REPLAYS__", payload)
    page = page.replace("Founding Lines · completion checkpoint", "Founding Lines · V1 public prototype")
    out = ROOT / "demo"
    out.mkdir(exist_ok=True)
    target = out / "Founding-Lines-V1.html"
    target.write_text(page, encoding="utf-8")
    provenance = json.loads((ROOT / "docs/source-provenance.json").read_text())
    report = {"schema": "founding-lines/public-demo/2", "scope": "authored-mechanics-only",
              "baseline_source_revision": provenance["baseline_source_revision"],
              "public_source_sha256": provenance["public_source_sha256"],
              "inference_executed": False, "replays": manifest,
              "viewer_sha256": hashlib.sha256(target.read_bytes()).hexdigest()}
    (out / "replay-manifest.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({"demo": "demo/Founding-Lines-V1.html", "replays": len(records),
                      "turns": sum(r["turns"] for r in manifest), "sha256": report["viewer_sha256"]}))


if __name__ == "__main__":
    main()
