"""Check public snapshot provenance, authored demo and distribution boundaries."""
import hashlib
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]

# Every distributed file is either a source file listed in docs/source-provenance.json or one of these
# release documents, scripts, evidence files and demo outputs. Anything else fails the check.
RELEASE_FILES = frozenset("""
.github/workflows/public-artifact.yml .gitignore CITATION.cff CONTRIBUTIONS.md LICENSE README.md
RELEASE_NOTES.md ROADMAP.md requirements-report.txt
demo/Founding-Lines-V1.html demo/replay-manifest.json
docs/Founding-Lines-Technical-Report.pdf docs/assets/viewer-governor-view.png docs/assets/viewer-whole-world.png
docs/release-evidence.md docs/reproducibility.md docs/source-provenance.json docs/technical-report.md
evidence/browser-walkthrough.json evidence/public-verification.json evidence/unit-suite.txt
evidence/v1.0.1-linux-checks.json evidence/v1.0.1-linux-unit-suite.txt
scripts/build_demo.py scripts/package_release.py scripts/render_report.py scripts/verify_public_release.py
scripts/viewer-check.config.json scripts/viewer-direct-file-check.js
""".split())


def distributed_files():
    """Files a release would contain: Git's view in a checkout, every file in an extracted archive."""
    if (ROOT / ".git").exists():
        out = subprocess.check_output(["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"], cwd=ROOT)
        names = {x for x in out.decode().split("\0") if x}
        return sorted(x for x in names if (ROOT / x).is_file())
    # Only the archive's own checksum file at the root and compiled bytecode inside __pycache__ are exempt.
    return sorted(rel for rel in (p.relative_to(ROOT).as_posix() for p in ROOT.rglob("*") if p.is_file())
                  if rel != "SHA256SUMS.txt" and not ("__pycache__" in rel.split("/") and rel.endswith(".pyc")))


def normalized_sha256(text):
    lines = [line.rstrip() for line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n")]
    while lines and not lines[0]:
        lines.pop(0)
    while lines and not lines[-1]:
        lines.pop()
    return hashlib.sha256("\n".join(lines).encode()).hexdigest()


def as_text(data):
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return None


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
    files = distributed_files()
    listed = {row["path"] for row in provenance["source_files"]} | RELEASE_FILES
    unlisted = sorted(set(files) - listed)
    if unlisted:
        raise ValueError("Files outside the release inventory: " + ", ".join(unlisted))
    if set(listed) - set(files):
        raise ValueError("Release inventory files missing: " + ", ".join(sorted(set(listed) - set(files))))
    # Removed notes and withheld development files are listed by hash only; withheld files also by a
    # whitespace-normalized hash, so a copy that only differs in line endings or trailing spaces is caught.
    absent = {row[key] for group in ("removed_baseline_files", "withheld_baseline_files")
              for row in provenance[group] for key in ("baseline_sha256", "last_public_sha256") if row.get(key)}
    absent_normalized = {row["last_public_normalized_sha256"] for row in provenance["withheld_baseline_files"]}
    for rel in files:
        data = (ROOT / rel).read_bytes()
        text = as_text(data)
        if hashlib.sha256(data).hexdigest() in absent or (
                text is not None and normalized_sha256(text) in absent_normalized):
            raise ValueError("A removed or withheld development file remains in the public tree: " + rel)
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
                                        "/" + r"Users/[^\s'\"<>]+", "/" + r"home/[a-z][^\s'\"<>/]*/",
                                        r"(?:chatgpt|claude)\.com/(?:c|chat)/",
                                        "Mac" + r"-Studio\b",
                                        r"[A-Za-z0-9._%+-]+@(?:gmail|icloud|outlook|hotmail|yahoo|me)\.com")]
    for rel in files:
        path = ROOT / rel
        if path.suffix.lower() in {".gguf", ".safetensors"} or path.name.startswith(".env") or "private-runs" in path.parts:
            violations.append(rel)
        data = path.read_bytes()
        # Every file is scanned: text files as UTF-8, binary files (PNG, PDF) for embedded byte strings.
        text = as_text(data)
        if text is None:
            text = data.decode("latin-1")
        if rel == "src/tests/studio-setup-browser.mjs":
            # Explicitly fake, all-one-letter input used to verify secret rejection.
            text = text.replace("sk-proj-" + "a" * 32, "SYNTHETIC_REJECTION_FIXTURE")
        hits = [p.pattern for p in patterns if p.search(text)]
        if hits:
            violations.append(rel + " (" + "; ".join(hits) + ")")
    if violations:
        raise ValueError("Public distribution scan requires review: " + ", ".join(sorted(set(violations))))
    print(json.dumps({"source_files_verified": len(provenance["source_files"]),
                      "release_inventory_files": len(files),
                      "embedded_replays_verified": len(embedded), "distribution_scan": "passed", "files_scanned": len(files),
                      "inference_executed": False}))


if __name__ == "__main__":
    main()
