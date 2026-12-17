"""The public release check rejects files outside the inventory, reformatted withheld copies and leaked paths."""
import hashlib
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless

REPO = Path(__file__).resolve().parents[2]
SCRIPT = REPO / 'scripts/verify_public_release.py'


def load_verifier():
    spec = importlib.util.spec_from_file_location('verify_public_release', SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@skipUnless(SCRIPT.is_file() and (REPO / 'docs/source-provenance.json').is_file(), 'full public tree required')
class ReleaseVerifier(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = TemporaryDirectory(prefix='founding-lines-verifier-')
        cls.root = Path(cls.folder.name) / 'release'
        for name in load_verifier().distributed_files():
            target = cls.root / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(REPO / name, target)

    @classmethod
    def tearDownClass(cls):
        cls.folder.cleanup()

    def run_check(self):
        return subprocess.run([sys.executable, '-B', str(self.root / 'scripts/verify_public_release.py')],
                              cwd=self.root, capture_output=True, text=True)

    def mutate(self, name, content):
        path = self.root / name
        original = path.read_bytes() if path.exists() else None
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        try:
            return self.run_check()
        finally:
            if original is None:
                path.unlink()
            else:
                path.write_bytes(original)

    def test_extracted_release_passes(self):
        result = self.run_check()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('"distribution_scan": "passed"', result.stdout)

    def test_file_outside_inventory_is_rejected(self):
        result = self.mutate('docs/notes.txt', b'harmless\n')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('outside the release inventory', result.stderr)

    def test_reformatted_withheld_file_is_rejected(self):
        verifier = load_verifier()
        withheld = 'synthetic withheld record\nline two\n'
        variant = b'\r\nsynthetic withheld record  \r\nline two\t\r\n\r\n'
        self.assertEqual(verifier.normalized_sha256(withheld), verifier.normalized_sha256(variant.decode()))
        manifest = self.root / 'docs/source-provenance.json'
        original = manifest.read_bytes()
        provenance = json.loads(original)
        provenance['withheld_baseline_files'].append({
            'baseline_sha256': None, 'last_public_sha256': hashlib.sha256(withheld.encode()).hexdigest(),
            'last_public_normalized_sha256': verifier.normalized_sha256(withheld)})
        manifest.write_text(json.dumps(provenance, indent=2) + '\n')
        try:
            result = self.mutate('evidence/unit-suite.txt', variant)
        finally:
            manifest.write_bytes(original)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('withheld development file', result.stderr)

    def test_archive_exemptions_are_narrow(self):
        for name in ('docs/SHA256SUMS.txt', 'docs/__pycache__/notes.txt'):
            with self.subTest(name=name):
                result = self.mutate(name, b'harmless\n')
                self.assertNotEqual(result.returncode, 0)
                self.assertIn('outside the release inventory', result.stderr)
        for name in ('SHA256SUMS.txt', 'src/__pycache__/example.cpython-312.pyc'):
            with self.subTest(name=name):
                result = self.mutate(name, b'0' * 64 + b'  README.md\n')
                self.assertEqual(result.returncode, 0, result.stderr)

    def test_paths_in_any_text_file_are_rejected(self):
        for name in ('scripts/viewer-direct-file-check.js', 'evidence/unit-suite.txt', 'CITATION.cff'):
            with self.subTest(name=name):
                original = (self.root / name).read_bytes()
                result = self.mutate(name, original + b'\n# /' + b'Users/someone/project\n')
                self.assertNotEqual(result.returncode, 0)
                self.assertIn('distribution scan requires review', result.stderr)
