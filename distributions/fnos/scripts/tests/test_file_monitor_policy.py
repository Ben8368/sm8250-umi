# SPDX-License-Identifier: GPL-2.0-only
"""RootFS fixture for the donor's file-monitor bus name."""
from pathlib import Path
import sys
import tempfile
import unittest
from xml.etree import ElementTree

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import native_rootfs_services as services


class FileMonitorPolicyTests(unittest.TestCase):
    def test_only_root_may_own_the_exact_name(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            unit = root / services.FILE_MONITOR_UNIT
            unit.parent.mkdir(parents=True)
            unit.write_text("[Service]\nExecStart=/usr/trim/bin/trim_file_monitor\n", encoding="utf-8")
            services.install_file_monitor_policy(root)
            config = root / services.FILE_MONITOR_DBUS
            if sys.platform != "win32":
                self.assertEqual(config.stat().st_mode & 0o777, 0o644)
            tree = ElementTree.parse(config).getroot()
            self.assertEqual(tree.tag, "busconfig")
            policy, = tree
            self.assertEqual((policy.tag, policy.attrib), ("policy", {"user": "root"}))
            allow, = policy
            self.assertEqual((allow.tag, allow.attrib), ("allow", {"own": "trim.file_monitor"}))
            self.assertEqual(len(allow), 0)
            with self.assertRaises(FileExistsError):
                services.install_file_monitor_policy(root)

    def test_rejects_a_changed_principal_or_executable_before_install(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            unit = root / services.FILE_MONITOR_UNIT
            unit.parent.mkdir(parents=True)
            for directives in ("User = nobody\nExecStart=/usr/trim/bin/trim_file_monitor",
                               "ExecStart=/usr/bin/false"):
                with self.subTest(directives=directives):
                    unit.write_text(f"[Service]\n{directives}\n", encoding="utf-8")
                    with self.assertRaisesRegex(ValueError, "file-monitor service changed"):
                        services.install_file_monitor_policy(root)
                    self.assertFalse((root / services.FILE_MONITOR_DBUS).exists())
