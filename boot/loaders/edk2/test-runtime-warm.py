#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Test the RAM-only warm reset probe generation and its fail-closed guards."""
from pathlib import Path
import os
import runpy
import shutil
import subprocess
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
TOOLS = runpy.run_path(str(HERE / 'linux-efi-payload.py'))
PROBE = HERE.parents[2] / 'devices/xiaomi/umi/boot/abl/tools/umi-ram-probe.sh'


class WarmProbeTest(unittest.TestCase):
    def test_trace_verification(self):
        verify = runpy.run_path(str(HERE / 'verify-runtime-warm.py'))['verify']
        trace = ('EFI_RUNTIME requesting warm reset\n'
                 'umi_efi_reset_type: (virt_efi_reset_system+0x0) type=1\n'
                 'umi_efi_reset: (virt_efi_reset_system+0x0)\n')
        verify(trace)
        for invalid in (trace.replace('type=1', 'type=0'), trace + 'umi_restart_fallback:',
                        trace + 'EFI_RUNTIME warm reboot returned', trace.splitlines()[0]):
            with self.assertRaises(ValueError):
                verify(invalid)

    def test_restart_block(self):
        original = PROBE.read_bytes().replace(b'reboot -n', b'reboot -f -n')
        result = TOOLS['warm_restart_script'](original)
        self.assertEqual(result.count(b'if request_warm_reset; then'), 1)
        self.assertEqual(result.count(b'reboot -f -n'), 1)
        self.assertLess(result.index(b'request_warm_reset()'), result.index(b'sleep 35'))
        self.assertNotIn(b'/proc/sysrq-trigger', result)
        self.assertNotIn(b'reboot -n', result)
        with self.assertRaises(ValueError):
            TOOLS['warm_restart_script'](original + original)
        with self.assertRaises(ValueError):
            TOOLS['generic_initrd'](None, None, None, None, runtime_warm=True)

    @unittest.skipUnless(os.name == 'posix' and shutil.which('sh'), 'requires POSIX sh')
    def test_guarded_request(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            tracing = root / 'tracing'
            mode = root / 'mode'
            for name in ('umi_efi_reset', 'umi_restart_fallback', 'umi_efi_reset_type'):
                path = tracing / 'events/kprobes' / name / 'enable'
                path.parent.mkdir(parents=True)
                path.write_text('1\n' if name != 'umi_efi_reset_type' else '0\n')
            (tracing / 'kprobe_events').touch()
            mode.write_text('cold\n')
            script = (HERE / 'efi-runtime-warm.sh').read_text().replace(
                '/sys/kernel/tracing', str(tracing)).replace('/sys/kernel/reboot/mode', str(mode))

            def request():
                return subprocess.run(['sh', '-c', 'log() { printf "%s\\n" "$*"; };\n'
                                       + script + '\nrequest_warm_reset'],
                                      capture_output=True, text=True, timeout=5)

            result = request()
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(mode.read_text(), 'warm\n')
            self.assertIn('type=%x0:u32', (tracing / 'kprobe_events').read_text())
            mode.write_text('cold\n')
            (tracing / 'events/kprobes/umi_restart_fallback/enable').write_text('0\n')
            result = request()
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(mode.read_text(), 'cold\n')
            self.assertIn('not requested', result.stdout)


if __name__ == '__main__':
    unittest.main()
