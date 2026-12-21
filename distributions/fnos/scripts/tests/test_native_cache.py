# SPDX-License-Identifier: GPL-2.0-only
"""Exercise private image caches without vendor payloads or network."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import importlib.util
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

scripts = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(scripts))
import native_cache as cache
import native_qcom_va_cache as va
import native_rootfs_base as base

spec = importlib.util.spec_from_file_location("native", scripts / "native-rootfs.py")
native = importlib.util.module_from_spec(spec)
spec.loader.exec_module(native)


@unittest.skipUnless(sys.platform == "linux", "Linux build host")
class NativeCacheTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name)
        self.cache = self.work / "cache"
        env = patch.dict(os.environ, FNOS_CACHE_DIR=str(self.cache))
        env.start()
        self.addCleanup(env.stop)
        self.builds = 0

    def populate(self, directory):
        self.builds += 1
        tree = directory / "tree"
        tree.mkdir()
        (tree / "data").write_text("base")
        (tree / "linked").hardlink_to(tree / "data")
        (tree / "relative").symlink_to("data")
        (tree / "data").chmod(0o640)
        os.setxattr(tree / "data", "user.umi", b"preserved")

    def test_parallel_build_clone_and_invalidation(self):
        def stage(index):
            dest = self.work / str(index)
            with cache.cached_tree("rootfs", {"input": 1}, self.populate) as entry:
                cache.clone_tree(entry / "tree", dest)
            return dest

        with ThreadPoolExecutor(max_workers=2) as pool:
            first, second = pool.map(stage, (1, 2))
        self.assertEqual(self.builds, 1)
        self.assertTrue((first / "data").samefile(first / "linked"))
        self.assertFalse((first / "data").samefile(second / "data"))
        self.assertEqual((first / "relative").readlink(), Path("data"))
        self.assertEqual(os.getxattr(second / "data", "user.umi"), b"preserved")
        (first / "data").write_text("changed")
        self.assertEqual((stage(3) / "linked").read_text(), "base")
        with cache.cached_tree("rootfs", {"input": 2}, self.populate):
            self.assertEqual(self.builds, 2)

    def test_corrupt_content_metadata_or_manifest_is_rebuilt(self):
        def get():
            with cache.cached_tree("rootfs", {}, self.populate) as entry:
                return entry

        entry = get()
        data = entry / "tree/data"
        before = data.stat()
        data.write_text("fake")
        os.utime(data, ns=(before.st_atime_ns, before.st_mtime_ns))
        get()
        self.assertEqual(data.read_text(), "base")
        data.chmod(0o777)
        get()
        self.assertEqual(data.stat().st_mode & 0o777, 0o640)
        os.removexattr(data, "user.umi")
        get()
        (entry.parent / "manifest.json").write_text("invalid")
        get()
        self.assertEqual(self.builds, 5)

    def test_failed_build_never_publishes_partial_payload(self):
        def fail(entry):
            self.populate(entry)
            raise RuntimeError("interrupted")

        with self.assertRaisesRegex(RuntimeError, "interrupted"):
            with cache.cached_tree("rootfs", {}, fail):
                self.fail()
        with cache.cached_tree("rootfs", {}, self.populate):
            self.assertEqual(self.builds, 2)

    def test_rejects_shared_or_symlinked_cache(self):
        self.cache.mkdir(mode=0o755)
        self.cache.chmod(0o755)
        with self.assertRaises(ValueError):
            cache.cache_root()
        self.cache.rmdir()
        self.cache.symlink_to(self.work)
        with self.assertRaises(ValueError):
            cache.cache_root()

    def test_prepare_reuses_base_only_and_checks_supplied_inputs_on_hits(self):
        firmware = self.work / "firmware"
        firmware.write_bytes(b"firmware")
        sha = hashlib.sha256(firmware.read_bytes()).hexdigest()
        source = {"trimfs_sha256": "locked"}

        def build(directory, *args):
            self.populate(directory)
            return {"bluez": {}}

        def apply(command, check):
            if command[0] == "bash":
                (command[-1] / "overlay").write_text(str(self.builds))
            else:
                run(command, check=check)

        run = native.subprocess.run
        with patch.object(native, "verify_iso_rootfs_archive", return_value=source) as verify, \
                patch.object(native, "build_base", side_effect=build), \
                patch.object(base, "tool_versions", return_value={}), \
                patch.object(native.subprocess, "run", side_effect=apply), \
                patch.object(native, "configure") as configure:
            def prepare(name, **kwargs):
                target = self.work / name
                native.prepare(target, self.work, firmware, sha, name, **kwargs)
                return target

            first = prepare("first")
            (first / "data").write_text("overlay")
            second = prepare("second", qcom_va_dir=self.work)
            self.assertEqual((second / "data").read_text(), "base")
            self.assertTrue((second / "overlay").is_file())
            self.assertEqual(self.builds, 1)
            self.assertEqual(verify.call_count, 2)
            self.assertEqual([call.args[3] for call in configure.call_args_list], ["first", "second"])
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                prepare("bad-deb", bluez_deb=firmware)
            prepare("audio", audio=True)
            source["trimfs_sha256"] = "new"
            prepare("new-iso")
            self.assertEqual(self.builds, 3)
            firmware.write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                prepare("bad-firmware")

    def test_driver_hit_still_validates_and_checks_pins(self):
        source = self.work / "driver.tar.gz"
        source.write_bytes(b"bad")
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            va.build_inputs(source)
        with patch.dict(os.environ, FNOS_OFFLINE="1"):
            with self.assertRaisesRegex(ValueError, "UMI_QCOM_VA_SOURCE"):
                va.build_inputs(None)

        def compile_driver(command, **kwargs):
            self.builds += 1
            command[-1].mkdir()
            (command[-1] / "build.json").write_text("{}")

        run = va.subprocess.run
        with patch.dict(os.environ, UMI_QCOM_VA_SOURCE=str(source)), \
                patch.object(va, "build_inputs", return_value={"tools": "1", "libraries": {}}) as inputs, \
                patch.object(va, "validate_build") as validate, \
                patch.object(va.subprocess, "run", side_effect=lambda cmd, **kwargs:
                             compile_driver(cmd, **kwargs) if cmd[0] == "bash" else run(cmd, **kwargs)):
            va.build_driver(self.work / "one")
            va.build_driver(self.work / "two")
            self.assertEqual(self.builds, 1)
            self.assertEqual(validate.call_count, 3)
            self.assertEqual(inputs.call_count, 2)
            inputs.return_value = {"tools": "2", "libraries": {}}
            va.build_driver(self.work / "three")
            self.assertEqual(self.builds, 2)
