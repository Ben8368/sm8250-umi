# SPDX-License-Identifier: GPL-2.0-only
"""Exercise donor name changes without requiring the private image inputs."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


RESOLVER = Path(__file__).resolve().parents[1] / "resolve-initramfs-modules.sh"


@unittest.skipUnless(sys.platform.startswith("linux"), "Linux shell fixture")
class InitramfsModules(unittest.TestCase):
    def setUp(self):
        cache = tempfile.TemporaryDirectory()
        self.addCleanup(cache.cleanup)
        self.root = Path(cache.name)
        self.tree = self.root / "lib/modules/test"
        (self.tree / "kernel/crypto").mkdir(parents=True)
        (self.tree / "modules.builtin").write_text("kernel/lib/raid/xor/xor.ko\n")
        (self.root / ".config").write_text("CONFIG_IPV6=y\n")
        (self.root / "System.map").write_text("ffff80008099a060 T __xor_neon_2\n")
        (self.tree / "kernel/crypto/blake2b.ko").touch()
        stub = self.root / "modprobe"
        stub.write_text("""#!/bin/bash
[[ $1 == --dirname && $2 == "$FIXTURE" && $3 == --set-version && $4 == test &&
   $5 == --ignore-install && $6 == --show-depends ]] || exit 2
case " $AVAILABLE " in
    *" $7 "*) echo "builtin $7" ;;
    *) echo "missing $7" >&2; exit 1 ;;
esac
""")
        stub.chmod(0o755)

    def resolve(self, available, names="blake2b_generic ipv6 xor-neon"):
        env = dict(os.environ, PATH=f"{self.root}:{os.environ['PATH']}",
                   AVAILABLE=available, FIXTURE=str(self.root))
        return subprocess.run(["bash", RESOLVER, self.root, "test"], env=env,
                              input="".join(f"{n}.ko\n" for n in names.split()),
                              text=True, capture_output=True)

    def test_native_module_names_win(self):
        result = self.resolve("blake2b_generic ipv6 xor-neon blake2b xor")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.splitlines(),
                         ["builtin blake2b_generic", "builtin ipv6", "builtin xor-neon"])

    def test_known_transitions(self):
        result = self.resolve("blake2b xor")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.splitlines(), ["builtin blake2b", "builtin xor"])

    def test_unproven_fallbacks_fail_together(self):
        (self.root / ".config").write_text("CONFIG_IPV6=m\n")
        (self.root / "System.map").write_text("")
        (self.tree / "kernel/crypto/blake2b.ko").unlink()
        result = self.resolve("blake2b xor")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stderr.splitlines(),
                         ["missing blake2b_generic", "missing ipv6", "missing xor-neon"])

    def test_unknown_module_stays_fatal_after_success(self):
        result = self.resolve("ext4", "other ext4")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("missing other", result.stderr)


if __name__ == "__main__":
    unittest.main()
