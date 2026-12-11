"""Check public snapshot provenance, authored demo and distribution boundaries."""
import hashlib
from html.parser import HTMLParser
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]


class Scripts(HTMLParser):
    def __init__(self):
        super().__init__()
        self.capture = False
        self.payloads = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        self.capture = tag == "script" and a.get("type") == "application/json"

    def handle_endtag(self, tag):
        if tag == "script":
            self.capture = False

    def handle_data(self, data):
        if self.capture:
            self.payloads.append(data)


def main():
    provenance = json.loads((ROOT / "docs/source-provenance.json").read_text())
    for row in provenance["source_files"]:
        path = ROOT / row["path"]
        if hashlib.sha256(path.read_bytes()).hexdigest() != row["sha256"]:
            raise ValueError("Public source changed: " + row["path"])
        if row.get("baseline_sha256") is not None and row["modified_for_public_release"] != (
            row["sha256"] != row["baseline_sha256"]
        ):
            raise ValueError("Incorrect baseline/change classification: " + row["path"])
    public_source = hashlib.sha256(json.dumps(
        [[row["path"], row["sha256"]] for row in provenance["source_files"]],
        separators=(",", ":")
    ).encode()).hexdigest()
    if public_source != provenance["public_source_sha256"]:
        raise ValueError("Public source manifest digest differs")
    if any((ROOT / row["path"]).exists() for row in provenance["removed_baseline_files"]):
        raise ValueError("A removed development note remains in the public tree")
    if list((ROOT / "src").glob("*.md")):
        raise ValueError("Development Markdown notes remain under src")
    if "MIT License" not in (ROOT / "LICENSE").read_text() or not (ROOT / "src/data/geography/README.md").is_file():
        raise ValueError("Missing software license or geographic notice")
    manifest = json.loads((ROOT / "demo/replay-manifest.json").read_text())
    if manifest["public_source_sha256"] != public_source:
        raise ValueError("Demo manifest refers to different public source")
    raw = (ROOT / "demo/Founding-Lines-V1.html").read_bytes()
    if hashlib.sha256(raw).hexdigest() != manifest["viewer_sha256"]:
        raise ValueError("Viewer differs from demo manifest")
    parser = Scripts()
    parser.feed(raw.decode())
    # The template's replay data is an application/json script block.
    payloads = [json.loads(p) for p in parser.payloads]
    candidates = [p for p in payloads if isinstance(p, list) and p and isinstance(p[0], dict) and "turns" in p[0]]
    if len(candidates) != 1:
        raise ValueError("Cannot identify the embedded replay collection")
    embedded = candidates[0]
    if len(embedded) != len(manifest["replays"]):
        raise ValueError("Embedded replay count differs")
    for replay, row in zip(embedded, manifest["replays"]):
        path = ROOT / "src/replays" / row["file"]
        original = path.read_bytes()
        if hashlib.sha256(original).hexdigest() != row["file_sha256"] or json.loads(original) != replay:
            raise ValueError("Embedded replay differs: " + row["file"])
        if replay["mode"] != "scripted" or any(d.get("source") not in {"scripted", "inactive"} or d.get("attempts")
            for turn in replay["turns"] for d in turn["decisions"].values()):
            raise ValueError("Private inference trace in demo")
    violations = []
    patterns = [re.compile(p) for p in (r"sk-[A-Za-z0-9_-]{20,}", r"gh[pousr]_[A-Za-z0-9]{20,}",
                                        "/" + r"Users/[^\s'\"<>]+", r"(?:chatgpt|claude)\.com/(?:c|chat)/")]
    for path in ROOT.rglob("*"):
        if not path.is_file() or ".git" in path.parts or "__pycache__" in path.parts:
            continue
        rel = path.relative_to(ROOT).as_posix()
        if path.suffix.lower() in {".gguf", ".safetensors"} or path.name.startswith(".env") or "private-runs" in path.parts:
            violations.append(rel)
        if path.suffix in {".py", ".json", ".html", ".md", ".mjs", ".yml", ".yaml"}:
            text = path.read_text()
            if rel == "src/tests/studio-setup-browser.mjs":
                # Explicitly fake, all-one-letter input used to verify secret rejection.
                text = text.replace("sk-proj-" + "a" * 32, "SYNTHETIC_REJECTION_FIXTURE")
            if any(p.search(text) for p in patterns):
                violations.append(rel)
    if violations:
        raise ValueError("Public distribution scan requires review: " + ", ".join(sorted(set(violations))))
    print(json.dumps({"source_files_verified": len(provenance["source_files"]),
                      "embedded_replays_verified": len(embedded), "distribution_scan": "passed",
                      "inference_executed": False}))


if __name__ == "__main__":
    main()
