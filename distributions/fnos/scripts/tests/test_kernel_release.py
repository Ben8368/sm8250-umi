"""Regression tests for selecting and consuming released Umi kernels."""

import importlib.util
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import tarfile
from types import SimpleNamespace as Namespace
import unittest
from unittest.mock import patch


build_tools = Path(__file__).resolve().parents[4] / "tools/build"
sys.path.insert(0, str(build_tools))
import kernel_catalog
import kernel_package

spec = importlib.util.spec_from_file_location(
    "kernel_release", build_tools / "kernel-release.py"
)
kernel_release = importlib.util.module_from_spec(spec)
spec.loader.exec_module(kernel_release)


def SimpleNamespace(**overrides):
    return Namespace(**{"source_repo": "owner/repo", "source_branch": "main", **overrides})

def asset(version, state="uploaded"):
    return {"name": f"{version}-qualcomm-sm8250-xiaomi-umi-csot.tar.gz", "state": state}


class KernelReleaseTests(unittest.TestCase):
    def test_cli_from_external_working_directory(self):
        with tempfile.TemporaryDirectory() as cwd:
            result = subprocess.run(
                [sys.executable, "-B", build_tools / "kernel-release.py", "--help"],
                cwd=cwd, capture_output=True, text=True, check=True,
            )
        for command in ("pack", "fetch-local", "fetch-candidate", "audit-tag", "promote"):
            self.assertIn(command, result.stdout)

    def test_only_accepted_releases_are_selected_numerically(self):
        def release(version, rate="90"):
            source = "a" * 40
            data = {"schema": 1, "repository": "owner/repo", "build_repository": "owner/repo",
                    "branch": "main",
                    "version": version, "profile": "csot" if rate == "90" else "csot-60", "source_commit": source,
                    "linux_commit": "b" * 40, "patches_sha256": "c" * 64,
                    "run_id": 42, "run_attempt": 1, "package_sha256": "d" * 64}
            data["acceptance"] = {**data, "device": "xiaomi-umi", "scope": "kernel", "result": "pass",
                                  "method": "fastboot-boot", "operator": "test", "tested_at": "test",
                                  "evidence_sha256": "e" * 64}
            return {"tag_name": kernel_release.tag_for(version, source), "body": json.dumps(data),
                    "draft": False, "prerelease": False, "assets": [
                        {**asset(version), "digest": "sha256:" + "d" * 64},
                        {"name": "device-evidence.log", "state": "uploaded", "digest": "sha256:" + "e" * 64}]}

        local = release("6.18.12")
        local_data = json.loads(local["body"])
        for entry in (local_data, local_data["acceptance"]):
            del entry["run_id"], entry["run_attempt"]
            entry.update(build_origin="local", schema=2)
        local["body"] = json.dumps(local_data)
        with patch.object(kernel_catalog, "release_api", return_value={"object": {"type": "commit", "sha": "a" * 40}}):
            self.assertEqual(kernel_release.describe_release("owner/repo", local, "90", "auto")[0], "6.18.12")
            local_data["run_id"] = 10
            self.assertIsNone(kernel_release.describe_release("owner/repo", {**local, "body": json.dumps(local_data)}, "90", "auto"))

        rejected = release("6.18.99")
        rejected["body"] = rejected["body"].replace('"result": "pass"', '"result": "fail"')
        with patch.object(kernel_catalog, "release_api", side_effect=[
            [rejected, release("6.18.99", "60"), release("6.18.11"), release("6.18.9"), release("6.18.10")],
            {"object": {"type": "commit", "sha": "f" * 40}}, # moved tag
            {"object": {"type": "commit", "sha": "a" * 40}},
            {"object": {"type": "commit", "sha": "a" * 40}},
        ]):
            self.assertEqual(kernel_release.select_asset("owner/repo", "90", "auto")[0], "6.18.10")
        with patch.object(kernel_catalog, "release_api", return_value=[rejected]):
            with self.assertRaisesRegex(ValueError, "no accepted"):
                kernel_release.select_asset("owner/repo", "90", "auto")
        with patch.object(kernel_catalog, "release_api", side_effect=[
            [release("6.18.68"), release("7.3.9"), release("7.3.10")],
            *[{"object": {"type": "commit", "sha": "a" * 40}}] * 3,
        ]):
            self.assertEqual(kernel_release.select_asset("owner/repo", "90", "auto")[0], "7.3.10")

    def test_promotion_rejects_wrong_source_or_attempt_before_download(self):
        p = kernel_release
        source = "a" * 40
        destination = {"private": False, "owner": {"login": "owner"}, "full_name": "owner/repo"}
        valid = {"head_repository": {"full_name": "owner/repo"}, "head_branch": "main",
                 "head_sha": source, "conclusion": "success", "event": "push", "path": p.WORKFLOW,
                 "id": 123, "run_attempt": 2}
        request = SimpleNamespace(source=source, profile="csot", run_id=123, run_attempt=2,
                                  release_repo=None, publish=False, local_package=None, linux_commit=None,
                                  package_sha256=None)
        for name, rejected in {"head_branch": "pr/qualcomm-test", "head_sha": "b" * 40,
                               "run_attempt": 1, "conclusion": "failure", "event": "pull_request"}.items():
            with self.subTest(name=name), patch.object(p, "gh", side_effect=[json.dumps(destination),
                    json.dumps({**valid, name: rejected})]) as gh:
                with self.assertRaisesRegex(ValueError, "Not a successful build"):
                    p.promote(request)
                self.assertEqual(gh.call_count, 2)  # Never download, tag or publish.

    def test_dispatch_checks_explicit_repository_branch_and_ancestry(self):
        p = kernel_release
        source, tip = "a" * 40, "b" * 40
        run = {"head_repository": {"full_name": "example/mobile"}, "head_branch": "next/release",
               "head_sha": source, "conclusion": "success", "event": "workflow_dispatch",
               "path": p.WORKFLOW, "id": 55, "run_attempt": 2}
        args = SimpleNamespace(source_repo="example/mobile", source_branch="next/release",
                               source=source, profile="csot", run_id=55, run_attempt=2)
        repo = "repos/example/mobile"
        replies = [json.dumps(run), json.dumps({"commit": {"sha": tip}}),
                   json.dumps({"status": "ahead", "merge_base_commit": {"sha": source}})]
        with patch.object(p, "gh", side_effect=replies) as gh:
            p.check_run(args)
            gh.assert_any_call("api", f"{repo}/branches/next%2Frelease")
            gh.assert_any_call("api", f"{repo}/compare/{source}...{tip}?per_page=1")
        replies[-1] = json.dumps({"status": "diverged", "merge_base_commit": {"sha": "c" * 40}})
        with patch.object(p, "gh", side_effect=replies):
            with self.assertRaisesRegex(ValueError, "no longer on"):
                p.check_run(args)

    def test_acceptance_must_name_the_exact_package(self):
        p = kernel_release
        identity = {"run_id": 123, "run_attempt": 2, "source_commit": "a" * 40,
                    "linux_commit": "b" * 40, "profile": "csot", "package_sha256": "c" * 64}
        stale = {**identity, "package_sha256": "d" * 64}
        with self.assertRaisesRegex(ValueError, "exact build and package"):
            p.acceptance_record(stale, identity)

    def test_native_acceptance_requires_device_recovery_and_exact_images(self):
        p = kernel_release
        identity = {"run_id": 123, "run_attempt": 1, "source_commit": "a" * 40, "linux_commit": "b" * 40,
                    "version": "6.18.65", "profile": "csot", "package_sha256": "c" * 64}
        record = {**identity, "device": "xiaomi-umi", "scope": "kernel", "result": "pass",
                  "method": "native-fastboot-flash", "operator": "operator", "tested_at": "date",
                  "evidence_sha256": "e" * 64, "dtbo_index": 11, "dtbo_sha256": "d" * 64,
                  "boot_sha256": "e" * 64, "rootfs_sha256": "f" * 64}
        p.acceptance_record(record, identity)
        lines = ["UMI_NATIVE: kernel=6.18.65-csot-sm8250", f"UMI_NATIVE: artifact_sha256={'c' * 64}",
                 *(f"UMI_NATIVE: {key}={record[key]}" for key in
                   ("dtbo_index", "dtbo_sha256", "boot_sha256", "rootfs_sha256"))]
        with self.assertRaisesRegex(ValueError, "incomplete for native-fastboot-flash"):
            p.verify_evidence(record, identity, "\n".join([*lines, "Android sys.boot_completed=1"]))
        p.verify_evidence(record, identity, "\n".join([*lines, "UMI_NATIVE: recovery=fastboot-to-fnos"]))
        with self.assertRaisesRegex(ValueError, "image pair and stock DTBO"):
            p.acceptance_record({**record, "rootfs_sha256": "invalid"}, identity)

    def test_package_round_trip_and_digest_mismatch(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            kernel = root / "build"
            version, rate = "6.18.65", "90"
            release = f"{version}-csot-sm8250"
            for name in kernel_package.FILES:
                file = kernel / name
                file.parent.mkdir(parents=True, exist_ok=True)
                file.write_text(name)
            (kernel / "kernel-source.tsv").write_text(f"{version}\t{'a' * 40}\n")
            (kernel / "refresh").write_text(rate + "\n")
            (kernel / "include/config/kernel.release").write_text(release + "\n")
            (kernel / "SHA256SUMS").write_text("".join(
                f"{kernel_release.sha256(kernel / name)}  {name}\n" for name in kernel_package.BOOT_FILES
            ))
            modules = root / "module-root"
            module = Path("lib/modules") / release / "modules.dep"
            (modules / module).parent.mkdir(parents=True)
            (modules / module).touch()
            info = asset(version)
            p = kernel_release
            with self.assertRaisesRegex(ValueError, "Build profile"):
                p.pack(kernel, modules, root, "csot-touch", "f" * 40)
            (kernel / "touch-profile").write_text("st-fts\n")
            with self.assertRaisesRegex(ValueError, "Build profile"):
                p.pack(kernel, modules, root, "csot", "f" * 40)
            touch = root / "touch"
            touch.mkdir()
            p.pack(kernel, modules, touch, "csot-touch", "f" * 40)
            candidate = touch / info["name"]
            local_touch = SimpleNamespace(output=root / "local-touch", local_package=candidate,
                                          source="f" * 40, linux_commit="a" * 40,
                                          profile="csot", package_sha256=p.sha256(candidate))
            with self.assertRaisesRegex(ValueError, "provenance do not match"):
                p.fetch_local(local_touch)
            local_touch.profile = "csot-touch"
            p.fetch_local(local_touch)
            self.assertEqual(json.loads((local_touch.output / "local-build.json").read_text())["profile"],
                             "csot-touch")
            (kernel / "touch-profile").write_text("off\n")
            with self.assertRaisesRegex(ValueError, "Build profile"):
                p.pack(kernel, modules, root, "csot-audio", "f" * 40)
            (kernel / "audio-profile").write_text("1\n")
            with self.assertRaisesRegex(ValueError, "Build profile"):
                p.pack(kernel, modules, root, "csot", "f" * 40)
            audio = root / "audio"
            audio.mkdir()
            p.pack(kernel, modules, audio, "csot-audio", "f" * 40)
            candidate = audio / info["name"]
            local_audio = SimpleNamespace(output=root / "local-audio", local_package=candidate,
                                          source="f" * 40, linux_commit="a" * 40,
                                          profile="csot", package_sha256=p.sha256(candidate))
            with self.assertRaisesRegex(ValueError, "provenance do not match"):
                p.fetch_local(local_audio)
            local_audio.profile = "csot-audio"
            p.fetch_local(local_audio)
            self.assertEqual(json.loads((local_audio.output / "local-build.json").read_text())["profile"],
                             "csot-audio")
            combined = root / "combined"
            combined.mkdir()
            with self.assertRaisesRegex(ValueError, "Build profile"):
                p.pack(kernel, modules, combined, "csot-touch-audio", "f" * 40)
            (kernel / "touch-profile").write_text("st-fts\n")
            p.pack(kernel, modules, combined, "csot-touch-audio", "f" * 40)
            candidate = combined / info["name"]
            local_combined = SimpleNamespace(output=root / "local-combined", local_package=candidate,
                                             source="f" * 40, linux_commit="a" * 40,
                                             profile="csot-touch-audio", package_sha256=p.sha256(candidate))
            p.fetch_local(local_combined)
            self.assertEqual(json.loads((local_combined.output / "local-build.json").read_text())["profile"],
                             "csot-touch-audio")
            (kernel / "touch-profile").write_text("off\n")
            (kernel / "audio-profile").write_text("0\n")
            p.pack(kernel, modules, root, "csot", "f" * 40)
            provenance = {"source_commit": "f" * 40, "version": version, "profile": "csot",
                          "linux_commit": "a" * 40, "patches_sha256": kernel_release.sha256(kernel / "armbian-patches.tsv")}
            tag = kernel_release.tag_for(version, "f" * 40)
            bundle = root / info["name"]
            info.update(size=bundle.stat().st_size, digest="sha256:" + kernel_release.sha256(bundle))
            with patch.object(kernel_catalog, "urlopen", return_value=io.BytesIO(bundle.read_bytes())):
                kernel_release.fetch("owner/repo", version, rate, info, tag, provenance, root / "unpacked")
            self.assertTrue((root / "unpacked" / module).is_file())
            self.assertEqual(kernel_package.read_kernel(root / "unpacked"), (version, rate, release))

            info["digest"] = "sha256:" + "0" * 64
            with patch.object(kernel_catalog, "urlopen", return_value=io.BytesIO(bundle.read_bytes())):
                with self.assertRaisesRegex(ValueError, "digest or size mismatch"):
                    kernel_release.fetch("owner/repo", version, rate, info, tag, provenance, root / "bad")
            self.assertFalse((root / "bad").exists())

            candidate = SimpleNamespace(output=root / "candidate", profile="csot", package_sha256="0" * 64)
            data = {**provenance, "package_sha256": kernel_release.sha256(bundle)}
            with patch.object(kernel_release, "check_run"), \
                 patch.object(kernel_release, "download_candidate", return_value=(bundle, data)):
                with self.assertRaisesRegex(ValueError, "package SHA-256 mismatch"):
                    kernel_release.fetch_candidate(candidate)
                self.assertFalse(candidate.output.exists())
                candidate.package_sha256 = data["package_sha256"]
                kernel_release.fetch_candidate(candidate)
            self.assertFalse((candidate.output / "promotion.json").exists())
            self.assertEqual(json.loads((candidate.output / "candidate.json").read_text())["status"], "debug-candidate")

            local = SimpleNamespace(output=root / "local", local_package=bundle, profile="csot",
                                    source="f" * 40, linux_commit="a" * 40, package_sha256="0" * 64,
                                    release_repo=None, publish=False, run_id=None, run_attempt=None)
            p = kernel_release
            with patch.object(p, "gh", side_effect=AssertionError("local flow must not call GitHub")):
                with self.assertRaisesRegex(ValueError, "Local package SHA-256 mismatch"):
                    p.fetch_local(local)
                local.package_sha256 = p.sha256(bundle)
                local.linux_commit = "b" * 40
                with self.assertRaisesRegex(ValueError, "provenance do not match"):
                    p.fetch_local(local)
                self.assertFalse(local.output.exists())
                local.linux_commit = "a" * 40
                p.fetch_local(local)
                record = json.loads((local.output / "local-build.json").read_text())
                self.assertEqual(record["build_origin"], "local")
                self.assertEqual(record["status"], "local-debug")
                self.assertNotIn("run_id", record)
                local.evidence = root / "device-evidence.log"
                local.evidence.write_text("\n".join((
                    f"UMI_PROBE: PID1 kernel={release}", f"UMI_PROBE: artifact_sha256={local.package_sha256}",
                    "UMI_PROBE_REPORT_END", "Android sys.boot_completed=1")) + "\n")
                local.acceptance = root / "acceptance.json"
                acceptance = {**record, "device": "xiaomi-umi", "scope": "kernel", "result": "pass",
                              "method": "fastboot-boot", "operator": "operator", "tested_at": "date",
                              "evidence_sha256": p.sha256(local.evidence)}
                local.acceptance.write_text(json.dumps({**acceptance, "run_id": 123}))
                with self.assertRaisesRegex(ValueError, "must not claim a CI run"):
                    p.promote(local)
                local.acceptance.write_text(json.dumps(acceptance))
                p.promote(local)  # verify only: local artifacts + actual evidence fields, no CI lookup
                local.evidence.write_text("missing recovery marker\n")
                with self.assertRaisesRegex(ValueError, "evidence digest mismatch"):
                    p.promote(local)



    def test_kernel_archive_rejects_path_traversal(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            bundle = root / "malicious.tar.gz"
            with tarfile.open(bundle, "w:gz") as archive:
                member = tarfile.TarInfo("../outside")
                member.size = 1
                archive.addfile(member, io.BytesIO(b"x"))
            with self.assertRaisesRegex(ValueError, "Unexpected kernel archive member"):
                kernel_release.unpack_kernel(bundle, "6.18.65", "90", {}, root / "out")
            self.assertFalse((root / "outside").exists())


if __name__ == "__main__":
    unittest.main()
