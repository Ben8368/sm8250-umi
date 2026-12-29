# SPDX-License-Identifier: GPL-2.0-only
import os
from pathlib import Path
import shutil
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
            scripts = root / "distributions/fnos/scripts"
            scripts.mkdir()
            tools = root / "tools/build"
            tools.mkdir(parents=True)
            binaries = root / "bin"
            binaries.mkdir()

            def script(path, body):
                path.write_text(textwrap.dedent(body).lstrip(), encoding="utf-8")
                path.chmod(0o755)

            script(tools / "kernel.sh", r'''
                #!/usr/bin/env bash
                set -eu
                python3 - "$2" <<'PY'
                import os, pathlib, struct, sys
                root = pathlib.Path(sys.argv[1])
                k = root / "kernel-out"
                version = os.environ.get("MOCK_VERSION", "7.3.11")
                files = {
                    "include/config/kernel.release": (version + "-csot-sm8250\n").encode(),
                    "arch/arm64/boot/Image": b"MZ" + bytes(54) + b"ARMd" + b"Linux version " + (version + "-csot-sm8250 ").encode(),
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
            script(scripts / "build-initramfs.sh", r'''
                #!/usr/bin/env bash
                set -eu
                grep -qx CONFIG_CRYPTO_USER_API_HASH=y "$2/.config"
                test "$(cat "$2/System.map")" = symbols
                python3 - "$6" <<'PY'
                import gzip, pathlib, sys
                pathlib.Path(sys.argv[1]).write_bytes(gzip.compress(b"070701test"))
                PY
            ''')
            script(binaries / "make", r'''
                #!/usr/bin/env bash
                set -eu
                for arg in "$@"; do
                    case "$arg" in INSTALL_MOD_PATH=*) mkdir -p -- "${arg#*=}" ;; esac
                done
            ''')
            script(binaries / "depmod", "#!/usr/bin/env bash\nexit 0\n")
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
            script(binaries / "unpack_bootimg", '#!/usr/bin/env bash\nmkdir -p "$4"\n')
            firmware = root / "firmware"
            zap = firmware / "usr/lib/firmware/qcom/sm8250/a650_zap.mbn"
            zap.parent.mkdir(parents=True)
            zap.write_bytes(b"firmware")
            boot = root / "boot.img"
            boot.touch()
            env = {**os.environ, "PATH": str(binaries) + os.pathsep + os.environ["PATH"],
                   "JOBS": "1"}
            env.pop("UMI_LINUX_PIN", None)
            command = ["bash", str(dest / "build-kernel.sh"), str(boot), str(firmware)]
            result = subprocess.run([*command, str(root / "output")], env=env, capture_output=True)
            self.assertEqual(result.returncode, 0, result.stderr.decode())
            self.assertTrue((root / "output/bundle/recovery.bin").is_file())
            self.assertIn("installer_sha256", (root / "output/bundle/recovery.json").read_text())
            env["MOCK_VERSION"] = "6.18.68"
            result = subprocess.run([*command, str(root / "wrong")], env=env, capture_output=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse((root / "wrong/bundle").exists())
