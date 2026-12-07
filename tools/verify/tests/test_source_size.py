# SPDX-License-Identifier: GPL-2.0-only
"""Tests for source size, debt registration and exact input exceptions."""
import hashlib
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import source_size as gate  # noqa: E402


class SourceSizeTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.enterContext(patch.object(gate, "BASELINES", {}))

    def put(self, name, data):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)

    def register(self, *paths):
        text = f"## {gate.DEBT_HEADING}\n\n| path | owner | follow-up |\n| --- | --- | --- |\n"
        text += "".join(f"| `{name}` | Maintainer | Split when extending the module |\n" for name in paths)
        self.put(gate.DEBT, text.encode())

    def test_boundaries_including_crlf_and_unterminated_line(self):
        self.put("green.c", b"// comment\r\n" * 299 + b"last")
        self.put("yellow.py", b"\n" * 300 + b"last")
        self.put("limit.h", b"\n" * 600)
        self.register("yellow.py")
        errors, warnings, _, advisory = gate.check(self.root)
        self.assertEqual([], errors)
        self.assertEqual(["YELLOW: yellow.py: 301 lines (TD-005)"], warnings)
        self.assertEqual(["INFO: limit.h: 600 lines; review cohesion, interfaces, complexity and tests (no LOC gate)"],
                         advisory)
        self.put("red.sh", b"\n" * 600 + b"last")
        self.put("large-driver.c", b"\n" * 601)
        self.put("large-board.dtsi", b"\n" * 601)
        errors, _, _, advisory = gate.check(self.root)
        self.assertEqual(["RED: red.sh: 601 lines (max 600); split by responsibility"], errors)
        self.assertEqual(3, len(advisory))
        self.assertTrue(any("large-driver.c: 601 lines" in line for line in advisory))
        self.assertTrue(any("large-board.dtsi: 601 lines" in line for line in advisory))
        self.assertEqual(0, gate.line_count(b""))
        self.assertEqual(1, gate.line_count(b"a" * 1024))

    def test_scope_and_untracked_source(self):
        subprocess.run(["git", "init", "-q", self.root], check=True)
        self.put(".gitignore", b"out/\n")
        self.put("out/build.py", b"\n" * 601)
        self.put("metadata.config", b"\n" * 601)
        self.put("docs/readme.md", b"\n" * 601)
        self.put("patches/linux.patch", b"\n" * 601)
        self.put(gate.SNAPSHOTS[0] + "vendor.c", b"\n" * 601)
        self.put("tools/task", b"#!/bin/sh\n" + b"\n" * 600)
        self.put("dev.Dockerfile", b"\n" * 601)
        self.put("devices/demo.dtsi", b"\n" * 601)
        self.put("Makefile", b"\n" * 601)
        errors, _, _, _ = gate.check(self.root)
        self.assertEqual(3, len(errors))
        self.assertTrue(all(line.startswith("RED:") for line in errors))
        for name in ("Makefile", "dev.Dockerfile", "tools/task"):
            self.assertTrue(any(f"{name}: 601 lines" in line for line in errors))
        self.assertTrue(any("devices/demo.dtsi: 601 lines" in line
                            for line in gate.check(self.root)[3]))

    def test_yellow_has_debt_and_old_entries_do_not_linger(self):
        self.put("new.py", b"\n" * 301)
        self.register("retired.py")
        errors, warnings, _, _ = gate.check(self.root)
        self.assertEqual(1, len(warnings))
        self.assertIn("record owner and follow-up", errors[0])
        self.assertIn("stale TD-005 path: retired.py", errors[1])
        self.register("new.py", "new.py")
        self.assertIn("duplicate TD-005 path", gate.check(self.root)[0][0])

    def test_reference_must_be_present_and_unchanged(self):
        original = b"\n" * 601
        name = "fixture/golden.dts"
        with patch.object(gate, "BASELINES", {name: hashlib.sha256(original).hexdigest()}):
            self.assertIn("missing", gate.check(self.root)[0][0])
            self.put(name, original)
            self.assertEqual(([], [], [name], []), gate.check(self.root))
            self.put("fixture/editable.dts", original)
            self.assertTrue(any("fixture/editable.dts: 601 lines" in line for line in gate.check(self.root)[3]))
            self.put(name, original + b"changed")
            errors, _, exceptions, advisory = gate.check(self.root)
            self.assertFalse(exceptions)
            self.assertTrue(any("locked bytes changed" in line for line in errors))
            self.assertFalse(any(f"{name}: 602 lines" in line for line in errors))
            self.assertTrue(any(f"{name}: 602 lines" in line for line in advisory))


if __name__ == "__main__":
    unittest.main()
