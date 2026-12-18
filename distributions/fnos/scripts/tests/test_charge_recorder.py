# SPDX-License-Identifier: GPL-2.0-only
import errno
import runpy
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[4] / "devices/xiaomi/umi/rootfs-overlay/usr/local/libexec/umi-charge-recorder"


class RecorderTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.lib = runpy.run_path(str(SCRIPT))
        self.archive = self.lib["Archive"](self.root, "boot")
        self.addCleanup(self.archive.close)

    def test_restart_and_budget_preserve_existing_volumes(self):
        self.archive.write(b"first")
        self.archive.close()
        archive = self.lib["Archive"](self.root, "boot")
        self.addCleanup(archive.close)
        with patch.dict(archive.write.__globals__, CHUNK=6, BUDGET=14, RESERVE=0):
            archive.write(b"second")
            archive.write(b"third")
            with self.assertRaises(SystemExit) as stop:
                archive.check_space()
        self.assertEqual(stop.exception.code, 75)
        archive.close()
        data = [f.read_bytes() for f in sorted(archive.folder.glob("*.log"))]
        self.assertEqual(data[:3], [b"first", b"second", b"third"])
        self.assertIn(b"INCOMPLETE", data[3])

    def test_retained_messages_and_loss_markers(self):
        with patch("os.read", side_effect=[b"6,0,0,-;first\n", OSError(errno.EPIPE, "overrun"),
                                          b"6,3,1,-;last\n", BlockingIOError()]):
            self.assertEqual(self.lib["poll_kernel"](1, self.archive, -1), 3)
        log = self.root / "tcpm-port/log"
        log.parent.mkdir()
        log.write_bytes(b"[1] sample\n[2] overflow\n")
        self.assertTrue(self.lib["poll_tcpm"](self.root, self.archive))
        self.archive.close()
        self.assertEqual(self.archive.last_sequence(), 3)
        with patch("os.read", side_effect=[b"6,3,1,-;last\n", b"6,4,2,-;next\n", BlockingIOError()]):
            self.assertEqual(self.lib["poll_kernel"](1, self.archive, 3), 4)
        self.archive.close()
        self.assertEqual((self.archive.folder / "000002.log").read_bytes(), b"K 6,4,2,-;next\n")
        data = (self.archive.folder / "000001.log").read_bytes()
        for token in (b"first", b"last", b"kmsg overrun", b"0 -> 3", b"T [1] sample", b"INCOMPLETE TCPM"):
            self.assertIn(token, data)

    def test_long_capture(self):
        block = b"".join(f"[{i}] SNK_READY\n".encode() for i in range(2000))
        with patch.dict(self.archive.write.__globals__, CHUNK=65536):
            for _ in range(120):
                self.archive.write(block)
        self.archive.close()
        self.assertEqual(b"".join(f.read_bytes() for f in sorted(self.archive.folder.glob("*.log"))),
                         block * 120)
