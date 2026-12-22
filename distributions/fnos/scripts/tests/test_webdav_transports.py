# SPDX-License-Identifier: GPL-2.0-only
import importlib.machinery
import importlib.util
import os
from pathlib import Path
import tempfile
import unittest


helper_path = (Path(__file__).resolve().parents[4] /
               "devices/xiaomi/umi/rootfs-overlay/usr/local/libexec/umi-webdav-transports")
loader = importlib.machinery.SourceFileLoader("webdav_transports", str(helper_path))
spec = importlib.util.spec_from_loader(loader.name, loader)
helper = importlib.util.module_from_spec(spec)
loader.exec_module(helper)


@unittest.skipUnless(os.name == "posix", "Linux service helper")
class WebdavTransportTests(unittest.TestCase):
    def test_enable_https_only_when_no_transport_is_enabled(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "webdav.conf"
            original = "[server]\n\thttp = false\n\thttps = false\n\thttps_port = 5006\n"
            path.write_text(original)
            path.chmod(0o640)
            helper.ensure_transport(path)
            self.assertEqual(path.read_text(), original.replace("https = false", "https = true"))
            self.assertEqual(path.stat().st_mode & 0o777, 0o640)
            helper.ensure_transport(path)
            self.assertIn("https = true", path.read_text())

    def test_preserve_existing_transport_and_reject_invalid_configuration(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "webdav.conf"
            original = "[server]\nhttp = true\nhttps = false\n"
            path.write_text(original)
            helper.ensure_transport(path)
            self.assertEqual(path.read_text(), original)
            path.write_text(original + "https = false\n")
            with self.assertRaises(ValueError):
                helper.ensure_transport(path)
            path.unlink()
            path.symlink_to("missing")
            with self.assertRaises(ValueError):
                helper.ensure_transport(path)
