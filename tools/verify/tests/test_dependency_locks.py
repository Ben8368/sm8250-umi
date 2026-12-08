# SPDX-License-Identifier: GPL-2.0-only
"""Offline checks for bot scope, source locks, and rejecting unreviewed updates."""
import copy
import hashlib
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest

VERIFY = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(VERIFY), str(VERIFY.parent / "source")]
import archive_lock  # noqa: E402
import renovate_policy  # noqa: E402


class DependencyLockTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        for name in ("renovate.json", *archive_lock.LOCKS.values()):
            dest = self.root / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(archive_lock.ROOT / name, dest)
        self.config_path = self.root / "renovate.json"
        self.config = json.loads(self.config_path.read_text(encoding="utf-8"))

    def write_config(self, config):
        self.config_path.write_text(json.dumps(config), encoding="utf-8")

    def change_lock(self, component, field, value):
        path = self.root / archive_lock.LOCKS[component]
        lines = path.read_text(encoding="utf-8").splitlines()
        path.write_text("\n".join(f'{field} = "{value}"' if line.startswith(field + " = ") else line
                                  for line in lines) + "\n", encoding="utf-8")

    def test_repository_bot_policy(self):
        renovate_policy.check_policy(self.root)

    def test_renovate_cannot_claim_security_updates_or_automerge(self):
        for key, value in [("automerge", True), ("vulnerabilityAlerts", {"enabled": True})]:
            with self.subTest(key=key):
                self.write_config({**self.config, key: value})
                with self.assertRaisesRegex(ValueError, key):
                    renovate_policy.check_policy(self.root)

    def test_dependabot_version_updates_rejected(self):
        (self.root / ".github").mkdir()
        (self.root / ".github/dependabot.yml").write_text("version: 2\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "alerts-only"):
            renovate_policy.check_policy(self.root)

    def test_alternate_renovate_configuration_rejected(self):
        (self.root / ".renovaterc").write_text("{}", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "root renovate.json only"):
            renovate_policy.check_policy(self.root)

    def test_block_broadened_action_scope_and_missing_review(self):
        for index, key, value in [(1, "matchPackageNames", ["*"]), (3, "dependencyDashboardApproval", False)]:
            with self.subTest(index=index, key=key):
                config = copy.deepcopy(self.config)
                config["packageRules"][index][key] = value
                self.write_config(config)
                with self.assertRaisesRegex(ValueError, "packageRules"):
                    renovate_policy.check_policy(self.root)

    def test_version_only_candidates_block_both_builds(self):
        for component, replacement in [("openzfs", "zfs-99.1.0"), ("ffmpeg", "n99.1")]:
            with self.subTest(component=component):
                self.change_lock(component, "version", replacement)
                renovate_policy.check_policy(self.root)
                with self.assertRaisesRegex(ValueError, "not been source-reviewed"):
                    archive_lock.read_lock(component, self.root)

    def test_inconsistent_source_metadata_rejected(self):
        for component, field, value in [
            ("ffmpeg", "revision", "f" * 40),
            ("openzfs", "archive", "wrong.tar.gz"),
            ("ffmpeg", "upstream", "fork/ffmpeg"),
            ("openzfs", "url", "https://example.org/source.tar.gz"),
        ]:
            with self.subTest(component=component, field=field):
                relative = archive_lock.LOCKS[component]
                shutil.copyfile(archive_lock.ROOT / relative, self.root / relative)
                self.change_lock(component, field, value)
                with self.assertRaisesRegex(ValueError, "disagrees"):
                    archive_lock.read_lock(component, self.root)

    def test_archive_hash_checked_against_bytes(self):
        archive = self.root / "fixture.tar.gz"
        archive.write_bytes(b"synthetic source")
        self.change_lock("ffmpeg", "sha256", hashlib.sha256(archive.read_bytes()).hexdigest())
        lock = archive_lock.read_lock("ffmpeg", self.root)
        archive_lock.verify_archive("ffmpeg", archive, lock)
        archive.write_bytes(b"modified source")
        with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
            archive_lock.verify_archive("ffmpeg", archive, lock)
        self.change_lock("ffmpeg", "sha256", "not-a-digest")
        with self.assertRaisesRegex(ValueError, "invalid revision or SHA-256"):
            archive_lock.read_lock("ffmpeg", self.root)


if __name__ == "__main__":
    unittest.main()
