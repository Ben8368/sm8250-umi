# SPDX-License-Identifier: GPL-2.0-only
import os
import gzip
import hashlib
import json
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import textwrap
import unittest

ROOT = Path(__file__).resolve().parents[3]
RECOVERY = Path("distributions/fnos/recovery")


@unittest.skipUnless(sys.platform.startswith("linux") and shutil.which("bash"), "requires Linux shell")
class RecoveryBuildFlowTests(unittest.TestCase):
    def test_shared_kernel_builder_and_bundle(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            dest = root / RECOVERY
            dest.mkdir(parents=True)
            for name in ("build-kernel.sh", "kernel_slot.py", "build.py", "init"):
                shutil.copyfile(ROOT / RECOVERY / name, dest / name)
            tools = root / "tools/build"
            tools.mkdir(parents=True)

            def script(path, body):
                path.write_text(textwrap.dedent(body).lstrip(), encoding="utf-8")
                path.chmod(0o755)

            script(tools / "kernel.sh", r'''
                #!/usr/bin/env bash
                set -eu
                test "$CSOT_RECOVERY" = 1
                test "$UMI_KERNEL_VERSION" = auto
                python3 - "$2" <<'PY'
                import os, pathlib, struct, sys
                root = pathlib.Path(sys.argv[1])
                k = root / "recovery-out"
                version = os.environ.get("MOCK_VERSION", "7.3.11")
                files = {
                    "include/config/kernel.release": (version + "-csot-recovery\n").encode(),
                    "arch/arm64/boot/Image": b"MZ" + bytes(54) + b"ARMd" + b"Linux version " + (version + "-csot-recovery ").encode(),
                    "boot-csot.dtb": bytes.fromhex("d00dfeed") + struct.pack(">I", 40) + bytes(32),
                    ".config": (b"CONFIG_CRYPTO_USER_API_HASH=y\nCONFIG_CRYPTO_SHA256=y\n"
                                b"CONFIG_BTRFS_FS=y\n"),
                    "System.map": b"symbols", "staged-source.sha256": b"source",
                    "kernel-source.tsv": (version + "\t" + "a" * 40 + "\n").encode(),
                }
                for name, data in files.items():
                    path = k / name
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_bytes(data)
                (root / "kernel-source.tsv").write_bytes(files["kernel-source.tsv"])
                PY
            ''')
            script(dest / "build-installer.sh", r'''
                #!/usr/bin/env bash
                python3 - "$1" <<'PY'
                import pathlib, struct, sys
                elf = bytearray(120)
                elf[:6] = b"\x7fELF\x02\x01"
                struct.pack_into("<H", elf, 18, 183)
                struct.pack_into("<Q", elf, 32, 64)
                struct.pack_into("<HH", elf, 54, 56, 1)
                struct.pack_into("<I", elf, 64, 1)
                pathlib.Path(sys.argv[1]).write_bytes(elf)
                PY
            ''')
            shutil.copyfile(dest / "build-installer.sh", dest / "build-menu.sh")
            notice = Path("devices/xiaomi/umi/menu/DejaVu-LICENSE.txt")
            (root / notice).parent.mkdir(parents=True)
            shutil.copyfile(ROOT / notice, root / notice)
            busybox = root / "busybox"
            binary = bytearray(120)
            binary[:6] = b"\x7fELF\x02\x01"
            struct.pack_into("<H", binary, 18, 183)
            struct.pack_into("<Q", binary, 32, 64)
            struct.pack_into("<HH", binary, 54, 56, 1)
            struct.pack_into("<I", binary, 64, 1)
            busybox.write_bytes(binary)
            sha = hashlib.sha256(binary).hexdigest()
            boot = root / "boot.img"
            boot.touch()
            env = {**os.environ, "JOBS": "1"}
            env.pop("UMI_LINUX_PIN", None)
            command = ["bash", str(dest / "build-kernel.sh"), str(boot), str(busybox)]
            output = root / "output"
            result = subprocess.run([*command, sha, str(output)], env=env, capture_output=True)
            self.assertEqual(result.returncode, 0, result.stderr.decode())
            self.assertTrue((output / "bundle/recovery.bin").is_file())
            manifest = json.loads((output / "bundle/recovery.json").read_text())
            self.assertEqual(manifest["kernel_release"], "7.3.11-csot-recovery")
            self.assertEqual(manifest["busybox_sha256"], sha)
            self.assertIn("installer_sha256", manifest)
            self.assertEqual(manifest["menu_sha256"], hashlib.sha256(binary).hexdigest())
            payload = (output / "bundle/recovery.bin").read_bytes()
            self.assertIn(b"umi-menu\0", payload)
            self.assertIn(b"DejaVu-LICENSE.txt\0", payload)
            archive = gzip.decompress((output / "initrd.img").read_bytes())
            self.assertIn(b"bin/busybox\0", archive)
            self.assertIn(b"bin/sh\0", archive)
            self.assertNotIn(b"lib/modules", archive)
            result = subprocess.run([*command, "0" * 64, str(root / "bad-busybox")],
                                    env=env, capture_output=True)
            self.assertIn(b"BusyBox digest mismatch", result.stderr)
            self.assertFalse((root / "bad-busybox/linux").exists())
            env["MOCK_VERSION"] = "6.18.68"
            result = subprocess.run([*command, sha, str(root / "wrong")], env=env, capture_output=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse((root / "wrong/bundle").exists())
