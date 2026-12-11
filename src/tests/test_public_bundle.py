"""Packaging remains usable after development-note removal."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from zipfile import ZipFile

import build_checkpoint


class PublicDocumentationBundle(TestCase):
    def test_checkpoint_bundle_includes_current_public_documents(self):
        example = build_checkpoint.ROOT / 'replays/scripted-prices-control.json'
        with TemporaryDirectory() as folder, patch.object(build_checkpoint, 'DIST', Path(folder)):
            result = build_checkpoint.bundle([example], [])
            with ZipFile(result) as archive:
                names = set(archive.namelist())
                self.assertTrue({'README.md', 'LICENSE', 'CONTRIBUTIONS.md',
                                 'docs/technical-report.md', 'docs/reproducibility.md'} <= names)
                self.assertNotIn('COVERAGE.md', names)
