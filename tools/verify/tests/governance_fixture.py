# SPDX-License-Identifier: GPL-2.0-only
"""An isolated repository copy for governance rule tests."""
from pathlib import Path
import shutil
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve()
REPO = HERE.parents[3]
sys.path.insert(0, str(HERE.parents[1]))
import docs_governance as dg  # noqa: E402


class FixtureCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="docs-governance-")
        cls.root = Path(cls.tmp)
        for name in dg.list_files(REPO):
            source = REPO / name
            if source.is_file():
                target = cls.root / name
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source, target)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def setUp(self):
        self.saved = {}

    def tearDown(self):
        for name, data in self.saved.items():
            path = self.root / name
            if data is None:
                path.unlink(missing_ok=True)
            else:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data)
        for directory in sorted((self.root / "docs").rglob("*"), reverse=True):
            if directory.is_dir() and not any(directory.iterdir()):
                directory.rmdir()

    def remember(self, name):
        if name not in self.saved:
            path = self.root / name
            self.saved[name] = path.read_bytes() if path.exists() else None

    def read(self, name):
        return (self.root / name).read_text(encoding="utf-8")

    def write(self, name, text):
        self.remember(name)
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode("utf-8"))

    def append(self, name, text):
        self.write(name, self.read(name) + text)

    def replace(self, name, old, new, count=1):
        text = self.read(name)
        self.assertIn(old, text, f"fixture drifted: {old!r} not in {name}")
        self.write(name, text.replace(old, new, count))

    def delete(self, name):
        self.remember(name)
        (self.root / name).unlink()

    def errors(self):
        return dg.run(self.root)

    def assertRejected(self, fragment):
        errors = self.errors()
        self.assertTrue(any(fragment in e for e in errors), f"expected '{fragment}' in {errors}")

    def assertNoneMention(self, fragment):
        errors = [e for e in self.errors() if fragment in e]
        self.assertEqual([], errors)
