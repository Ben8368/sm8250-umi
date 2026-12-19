# SPDX-License-Identifier: GPL-2.0-only
"""Offline Linux Stable resolver and kernel patch-manifest regressions."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[5]
SOURCE = ROOT / "platforms/qualcomm/sm8250/kernel/source.sh"
TDM = ROOT / ("platforms/qualcomm/sm8250/sources/armbian-34f4924/patch/"
              "kernel/archive/sm8250-6.18/0005-ASoC-qcom-sm8250-Add-tdm-support.patch")
REPLACEMENT = ROOT / ("platforms/qualcomm/sm8250/kernel/patches/sm8250-6.18/"
                      "0074-ASoC-qcom-sm8250-rebase-tdm-on-common-sdw.patch")
TDM_SHA = "0862b20784dfe2f1fb605623302cbe9aaa00894eaef6306c3050f6f29b9250f5"
LOCK_SHA = "f45ed76d6791cf72ff1265ee93511175bbbc2f18"
TDM_TARGETS = ("2c7bb1d0212c23234a9f85123eb7a36eecc76776",
               "18432203ad73e7a43af5a25973d8c8f0746a8121",
               "a3c82e3f4eda6662daba4bc5b67b4078cc76aa60")


class KernelSource(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.tmp = Path(temp.name)
        self.bin = self.tmp / "bin"
        self.bin.mkdir()
        self.calls = self.tmp / "calls"
        self.real_git = shutil.which("git")
        self.refs = self.tmp / "refs"
        self.write_mock_git()

    def write_mock_git(self):
        script = """#!/bin/sh
if [ "$1" = ls-remote ]; then
    printf '%s\\n' "$*" >> "$MOCK_GIT_CALLS"
    cat "$MOCK_GIT_REFS"
else
    exec "$REAL_GIT" "$@"
fi
"""
        git = self.bin / "git"
        git.write_text(script, encoding="utf-8")
        git.chmod(0o755)

    def env(self, **extra):
        return os.environ | {"PATH": str(self.bin) + os.pathsep + os.environ["PATH"],
                             "MOCK_GIT_CALLS": str(self.calls), "MOCK_GIT_REFS": str(self.refs),
                             "REAL_GIT": self.real_git} | extra

    def bash(self, body, *args, check=True, **env):
        result = subprocess.run(["bash", "-c", body, "test", str(SOURCE), *map(str, args)],
                                env=self.env(**env), text=True, capture_output=True)
        if check and result.returncode:
            self.fail(f"command failed ({result.returncode}): {result.stderr}\n{result.stdout}")
        return result

    def resolve(self, version="auto", source="kernel.org", refs="", check=True):
        self.refs.write_text(refs, encoding="ascii")
        return self.bash('source "$1" || exit $?; resolve_umi_linux "$2"', version, check=check, UMI_LINUX_SOURCE=source)

    def test_locked_identity_is_exact_and_offline(self):
        self.assertEqual(f"6.18.60\t{LOCK_SHA}\n", self.resolve("locked").stdout)
        self.assertFalse(self.calls.exists())
        self.assertEqual(f"6.18.60\t{LOCK_SHA}\n", self.resolve("6.18.60").stdout)

    def test_auto_selects_highest_final_tag_and_peeled_commit(self):
        refs = (f"{'a' * 40}\trefs/tags/v7.3.9\n{'b' * 40}\trefs/tags/v7.3.100\n"
                f"{'c' * 40}\trefs/tags/v7.3.100^{{}}\n{'d' * 40}\trefs/tags/v7.3.101-rc1\n"
                f"{'e' * 40}\trefs/tags/v7.4.1\n{'f' * 40}\trefs/tags/v6.18.68\n")
        self.assertEqual(f"7.3.100\t{'c' * 40}\n", self.resolve(refs=refs).stdout)
        self.assertEqual(f"6.18.68\t{'f' * 40}\n", self.resolve("auto-6.18", refs=refs).stdout)

    def test_concrete_tag_uses_peeled_commit(self):
        refs = f"{'a' * 40}\trefs/tags/v6.18.67\n{'b' * 40}\trefs/tags/v6.18.67^{{}}\n"
        self.assertEqual(f"6.18.67\t{'b' * 40}\n", self.resolve("6.18.67", refs=refs).stdout)

    def test_auto_rejects_only_rc_or_malformed_tag_refs(self):
        refs = (f"{'a' * 40}\trefs/tags/v7.3.101-rc1\n{'b' * 40}\trefs/tags/v7.3.010\n"
                f"{'c' * 39}\trefs/tags/v7.3.99\n")
        result = self.resolve(refs=refs, check=False)
        self.assertNotEqual(0, result.returncode)
        self.assertIn("no matching release", result.stderr)

    def test_invalid_version_and_source_fail_before_network(self):
        self.assertEqual(2, self.resolve("6.18.01", check=False).returncode)
        self.assertEqual(2, self.resolve(source="https://evil.test/linux.git", check=False).returncode)
        self.assertFalse(self.calls.exists())

    def test_kernel_org_and_stable_mirror_are_the_only_sources(self):
        for source, url in (("kernel.org", "git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git"),
                            ("stable-mirror", "github.com/gregkh/linux.git")):
            with self.subTest(source=source):
                self.calls.unlink(missing_ok=True)
                self.resolve(refs=f"{'a' * 40}\trefs/tags/v7.3.1\n", source=source)
                self.assertIn(url, self.calls.read_text(encoding="utf-8"))

    def test_local_pin_does_not_resolve_remote_tags(self):
        pin = self.tmp / "kernel-source.tsv"
        commit = TDM_TARGETS[1]
        pin.write_text(f"6.18.67\t{commit}\n", encoding="ascii")
        command = 'source "$1"; resolve_umi_linux "$2" "$3"'
        self.assertEqual(f"6.18.67\t{commit}\n", self.bash(command, "auto", pin).stdout)
        self.assertEqual(f"6.18.67\t{commit}\n", self.bash(command, "auto-6.18", pin).stdout)
        self.assertEqual(2, self.bash(command, "6.18.66", pin, check=False).returncode)
        pin.write_text(f"6.18.60\t{commit}\n", encoding="ascii")
        self.assertEqual(2, self.bash(command, "locked", pin, check=False).returncode)
        for content in ("", f"6.18.67 {commit}\n", f"6.18.67\t{commit}\n\n"):
            pin.write_text(content, encoding="ascii")
            self.assertEqual(2, self.bash(command, "auto", pin, check=False).returncode)
        pin.write_text(f"7.3.9\t{commit}\n", encoding="ascii")
        self.assertEqual(f"7.3.9\t{commit}\n", self.bash(command, "auto", pin).stdout)
        self.assertEqual(2, self.bash(command, "auto-6.18", pin, check=False).returncode)
        self.assertFalse(self.calls.exists())

    def fixture_patch(self):
        linux, patches = self.tmp / "linux", self.tmp / "patches"
        linux.mkdir()
        patches.mkdir()
        subprocess.run([self.real_git, "init", "-q", str(linux)], check=True)
        (linux / "sample.c").write_text("before\n", encoding="ascii")
        patch = patches / "0001-synthetic.patch"
        patch.write_text("--- a/sample.c\n+++ b/sample.c\n@@ -1 +1 @@\n-before\n+after\n", encoding="ascii")
        return linux, patches, patch

    def apply(self, linux, patches, selected="f" * 40, *, fail_step="", series_text=None):
        manifest = self.tmp / "manifest.tsv"
        series = self.tmp / "test.series"
        if series_text is None:
            series_text = "".join(f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.name}\n"
                                  for p in sorted(patches.glob("*.patch")))
        series.write_text(series_text, encoding="ascii")
        result = self.bash('source "$1"; apply_umi_armbian_patches "$2" "$3" "$4" "$5" "$6"',
                           linux, selected, patches, manifest, series, check=False,
                           REPLACEMENT=str(REPLACEMENT), FAIL_STEP=fail_step)
        return result, manifest

    def test_pinned_series_checks_all_inputs_before_applying(self):
        linux, patches, patch = self.fixture_patch()
        digest = hashlib.sha256(patch.read_bytes()).hexdigest()
        entry = f"{digest}  {patch.name}\n"
        missing = f"{'0' * 64}  0002-no-file.patch\n"
        stale = f"{'0' * 64}  {patch.name}\n"
        for series in (entry + missing, entry + entry, stale, "", "../bad.patch\n"):
            with self.subTest(series=series):
                result, _ = self.apply(linux, patches, series_text=series)
                self.assertNotEqual(0, result.returncode)
                self.assertEqual(b"before\n", (linux / "sample.c").read_bytes())
        (patches / "9999-do-not-run.patch").write_text("garbage", encoding="ascii")
        result, manifest = self.apply(linux, patches, series_text=entry)
        self.assertEqual(0, result.returncode, result.stderr)
        self.assertNotIn("9999-", manifest.read_text(encoding="ascii"))

    def test_patch_application_and_already_present_are_manifested(self):
        linux, patches, patch = self.fixture_patch()
        result, manifest = self.apply(linux, patches)
        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual("after\n", (linux / "sample.c").read_text(encoding="ascii"))
        digest = hashlib.sha256(patch.read_bytes()).hexdigest()
        self.assertIn(f"0001-synthetic.patch\t{digest}\tapplied\t\n", manifest.read_text())
        result, manifest = self.apply(linux, patches)
        self.assertEqual(0, result.returncode, result.stderr)
        self.assertIn("\talready-present\t\n", manifest.read_text())

    def test_reviewed_series_omission_checks_digest_and_records_reason(self):
        linux, patches, patch = self.fixture_patch()
        digest = hashlib.sha256(patch.read_bytes()).hexdigest()
        series = f"skip {digest}  {patch.name} Other board\n"
        result, manifest = self.apply(linux, patches, series_text=series)
        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(b"before\n", (linux / "sample.c").read_bytes())
        self.assertIn(f"{patch.name}\t{digest}\treviewed-skip\tOther board\n",
                      manifest.read_text())
        result, _ = self.apply(linux, patches, series_text=series.replace(digest, "0" * 64))
        self.assertNotEqual(0, result.returncode)

    def test_73_series_accounts_for_entire_vendored_inventory(self):
        series = SOURCE.parent / "patches"
        original = (series / "sm8250-6.18/armbian.series").read_text().splitlines()
        candidate = (series / "sm8250-7.3/armbian.series").read_text().splitlines()
        original = [line for line in original if line and not line.startswith("#")]
        reviewed = []
        for line in candidate:
            if line and not line.startswith("#"):
                fields = line.split()
                if fields[0] == "skip":
                    self.assertGreater(len(fields), 3)
                    fields = fields[1:3]
                reviewed.append("  ".join(fields[:2]))
        self.assertEqual(original, reviewed)

    def test_unknown_patch_conflict_fails(self):
        linux, patches, _ = self.fixture_patch()
        (linux / "sample.c").write_text("unrelated\n", encoding="ascii")
        result, manifest = self.apply(linux, patches)
        self.assertNotEqual(0, result.returncode)
        self.assertIn("\tconflict\tUnreviewed patch failure\n", manifest.read_text())

    def set_mock_apply(self):
        script = """#!/bin/sh
if [ "$1" = '-C' ] && [ "$3" = apply ]; then
    case "$#:$4:${5-}" in
        "5:--check:$REPLACEMENT") step=check ;;
        "4:$REPLACEMENT:") step=apply ;;
        *) exec "$REAL_GIT" "$@" ;;
    esac
    printf '%s\\n' "$step" >> "$MOCK_GIT_CALLS"
    [ "$step" != "$FAIL_STEP" ]
else
    exec "$REAL_GIT" "$@"
fi
"""
        git = self.bin / "git"
        git.write_text(script, encoding="utf-8")
        git.chmod(0o755)

    def test_tdm_replacement_records_real_commit_and_patch_digest(self):
        self.assertEqual(TDM_SHA, hashlib.sha256(TDM.read_bytes()).hexdigest())
        self.set_mock_apply()
        for selected in TDM_TARGETS:
            with self.subTest(selected=selected):
                self.calls.unlink(missing_ok=True)
                linux, patches = self.tmp / f"linux-{selected[:4]}", self.tmp / f"patches-{selected[:4]}"
                linux.mkdir()
                patches.mkdir()
                shutil.copyfile(TDM, patches / TDM.name)
                result, manifest = self.apply(linux, patches, selected)
                self.assertEqual(0, result.returncode, result.stderr)
                self.assertEqual(["check", "apply"], self.calls.read_text().splitlines())
                lines = manifest.read_text(encoding="utf-8").splitlines()
                self.assertEqual(f"{TDM.name}\t{TDM_SHA}\treplaced\tArmbian TDM retained with common SoundWire lifecycle", lines[1])
                replacement_sha = hashlib.sha256(REPLACEMENT.read_bytes()).hexdigest()
                self.assertEqual(f"{REPLACEMENT.name}\t{replacement_sha}\tapplied\tTDM-only hw_params callback on Linux {selected}", lines[2])

    def test_tdm_replacement_failure_records_real_commit(self):
        self.set_mock_apply()
        selected = TDM_TARGETS[1]
        linux, patches = self.tmp / "linux-fail", self.tmp / "patches-fail"
        linux.mkdir()
        patches.mkdir()
        shutil.copyfile(TDM, patches / TDM.name)
        for failure, steps in (("check", ["check"]), ("apply", ["check", "apply"])):
            with self.subTest(failure=failure):
                self.calls.unlink(missing_ok=True)
                result, manifest = self.apply(linux, patches, selected, fail_step=failure)
                self.assertNotEqual(0, result.returncode)
                self.assertEqual(steps, self.calls.read_text().splitlines())
                self.assertEqual([
                    "patch\tsha256\tstatus\treason",
                    f"{TDM.name}\t{TDM_SHA}\tconflict\tTDM rebase failed on Linux {selected}",
                ], manifest.read_text(encoding="utf-8").splitlines())

    def test_changed_tdm_digest_does_not_trigger_special_case(self):
        self.set_mock_apply()
        selected = TDM_TARGETS[0]
        linux, patches = self.tmp / "linux-changed", self.tmp / "patches-changed"
        linux.mkdir()
        patches.mkdir()
        changed = patches / TDM.name
        changed.write_bytes(TDM.read_bytes() + b"\n# synthetic edit\n")
        result, manifest = self.apply(linux, patches, selected)
        self.assertNotEqual(0, result.returncode)
        text = manifest.read_text(encoding="utf-8")
        self.assertIn("\tconflict\tUnreviewed patch failure\n", text)
        self.assertNotIn("\treplaced\t", text)
        self.assertFalse(self.calls.exists())

    def test_reviewed_dsi_skip_requires_exact_name_and_digest(self):
        original = ROOT / ("platforms/qualcomm/sm8250/sources/armbian-34f4924/patch/kernel/archive/"
                           "sm8250-6.18/0002-drm-dsi-emit-panel-turn-on-off-signal-to-touchscreen.patch")
        linux, patches = self.tmp / "linux-reviewed", self.tmp / "patches-reviewed"
        linux.mkdir()
        patches.mkdir()
        shutil.copyfile(original, patches / original.name)
        for commit in (LOCK_SHA, TDM_TARGETS[1]):
            with self.subTest(commit=commit):
                result, manifest = self.apply(linux, patches, commit)
                self.assertEqual(0, result.returncode, result.stderr)
                self.assertIn("\treviewed-skip\tNative Umi panel does not use the Armbian touchscreen notifier\n",
                              manifest.read_text(encoding="utf-8"))
        (patches / original.name).write_bytes(original.read_bytes() + b"\n# changed\n")
        result, manifest = self.apply(linux, patches, "e" * 40)
        self.assertNotEqual(0, result.returncode)
        self.assertNotIn("\treviewed-skip\t", manifest.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
