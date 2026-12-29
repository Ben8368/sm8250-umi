# SPDX-License-Identifier: GPL-2.0-only
import gzip
import hashlib
import importlib.util
import json
from pathlib import Path
import struct
import tempfile
import unittest

PATH = Path(__file__).resolve().parents[3] / "distributions/fnos/recovery/build.py"
spec = importlib.util.spec_from_file_location("umi_recovery_build", PATH)
bundle = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bundle)


def make_slot(path):
    path.mkdir()
    image = bytearray(128)
    image[:2], image[56:60] = b"MZ", b"ARMd"
    image[64:96] = b"Linux version 7.3.10-csot-sm8250 "
    dtb = bytearray(40)
    dtb[:4] = bytes.fromhex("d00dfeed")
    struct.pack_into(">I", dtb, 4, len(dtb))
    files = {"Image": bytes(image), "initramfs": gzip.compress(b"070701test", mtime=0),
             "umi.dtb": bytes(dtb)}
    for name, data in files.items():
        (path / name).write_bytes(data)
    manifest = {"files": {name: {"size": len(data), "sha256": hashlib.sha256(data).hexdigest()}
                          for name, data in files.items()}}
    (path / "boot.json").write_text(json.dumps(manifest), encoding="utf-8")
    return files


class RecoveryBundleTests(unittest.TestCase):
    def test_bundle_and_header(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            slot, output = root / "slot", root / "bundle"
            files = make_slot(slot)
            result = bundle.build(slot, output)
            data = (output / "recovery.bin").read_bytes()
            self.assertEqual(len(data) % 4096, 0)
            self.assertEqual(result["bundle_sha256"], hashlib.sha256(data).hexdigest())
            self.assertEqual(data[:len(files["Image"])], files["Image"])
            initrd = result["files"]["initramfs"]
            payload = data[initrd["offset"]:initrd["offset"] + initrd["size"]]
            self.assertIn(b"070701", payload[len(files["initramfs"]):])
            self.assertIn(b"Umi Recovery - read-only diagnostics", payload)
            self.assertEqual(len(bundle.header(output).splitlines()), 4)
            (output / "recovery.bin").write_bytes(data[:-1] + b"x")
            with self.assertRaisesRegex(ValueError, "digest"):
                bundle.header(output)

    def test_reject_changed_slot_and_existing_output(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            slot, output = root / "slot", root / "bundle"
            make_slot(slot)
            (slot / "Image").write_bytes(b"changed")
            with self.assertRaises(ValueError):
                bundle.build(slot, output)
            self.assertFalse(output.exists())
            make_slot(root / "valid")
            output.mkdir()
            with self.assertRaises(FileExistsError):
                bundle.build(root / "valid", output)

    def test_reject_invalid_initrd(self):
        with self.assertRaises(ValueError):
            bundle.recovery_initrd(b"not an initramfs")

    def test_reject_other_kernel_families(self):
        with self.assertRaisesRegex(ValueError, "7.3.y"):
            bundle.kernel_release(b"Linux version 6.18.68-csot-sm8250 ")
