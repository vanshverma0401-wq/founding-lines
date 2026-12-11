"""Package only tracked public files and verify ZIP read-back and extraction hashes."""
import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import subprocess
import tempfile
from zipfile import ZipFile, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[1]


def sha(data):
    return hashlib.sha256(data).hexdigest()


def package(output):
    subprocess.run(["python3", str(ROOT / "scripts/verify_public_release.py")], cwd=ROOT, check=True)
    tracked = subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT).decode().split("\0")
    files = sorted(x for x in tracked if x)
    if any(x.startswith(("private-runs/", "tmp/", ".git/")) or x.endswith((".gguf", ".safetensors", ".log")) for x in files):
        raise ValueError("Unsafe tracked release member")
    if output.exists():
        raise FileExistsError(output)
    checksums = "".join(f"{sha((ROOT / name).read_bytes())}  {name}\n" for name in files)
    with ZipFile(output, "w", ZIP_DEFLATED, compresslevel=9) as archive:
        for name in files:
            archive.write(ROOT / name, name)
        archive.writestr("SHA256SUMS.txt", checksums)
    with tempfile.TemporaryDirectory(prefix="founding-lines-public-check-") as tmp:
        restored = Path(tmp)
        with ZipFile(output) as archive:
            if archive.testzip() is not None or set(archive.namelist()) != set(files) | {"SHA256SUMS.txt"}:
                raise ValueError("ZIP membership or CRC check failed")
            for name in archive.namelist():
                path = PurePosixPath(name)
                if path.is_absolute() or ".." in path.parts:
                    raise ValueError("Unsafe archive path")
            archive.extractall(restored)
        for line in (restored / "SHA256SUMS.txt").read_text().splitlines():
            expected, name = line.split("  ", 1)
            if sha((restored / name).read_bytes()) != expected:
                raise ValueError("Extracted hash differs: " + name)
    digest = sha(output.read_bytes())
    output.with_suffix(output.suffix + ".sha256").write_text(f"{digest}  {output.name}\n")
    print(json.dumps({"file": output.name, "sha256": digest, "members": len(files) + 1,
                      "bytes": output.stat().st_size, "crc_readback_extraction": "passed"}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    package(args.output.resolve())
