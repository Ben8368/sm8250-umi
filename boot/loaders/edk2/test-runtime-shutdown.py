#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Test the shutdown probe generation and trace verifier."""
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


class ShutdownProbeTest(unittest.TestCase):
    @unittest.skipUnless(os.name == 'posix' and shutil.which('sh'), 'requires POSIX sh')
    def test_guard(self):
        with tempfile.TemporaryDirectory() as tmp:
            tracing = Path(tmp) / 'tracing'
            for name in ('umi_efi_reset', 'umi_restart_fallback', 'umi_efi_reset_type',
                         'umi_efi_power_off', 'umi_psci_power_off'):
                enable = tracing / 'events/kprobes' / name / 'enable'
                enable.parent.mkdir(parents=True)
                enable.write_text('1\n')
            (tracing / 'kprobe_events').touch()
            script = (HERE / 'efi-runtime-shutdown.sh').read_text().replace('/sys/kernel/tracing', str(tracing))

            def request():
                return subprocess.run(['sh', '-c', 'log() { printf "%s\\n" "$*"; };\n'
                                       + script + '\nrequest_efi_shutdown'],
                                      capture_output=True, text=True, timeout=5)

            self.assertEqual(request().returncode, 0)
            self.assertIn('type=%x0:u32', (tracing / 'kprobe_events').read_text())
            (tracing / 'events/kprobes/umi_efi_reset/enable').write_text('0\n')
            result = request()
            self.assertNotEqual(result.returncode, 0)
            self.assertIn('not requested', result.stdout)

    def test_script(self):
        original = PROBE.read_bytes().replace(b'reboot -n', b'reboot -f -n')
        result = TOOLS['shutdown_script'](original)
        self.assertEqual(result.count(b'poweroff -f -n'), 1)
        self.assertLess(result.index(b'request_efi_shutdown()'), result.index(b'sleep 35'))
        self.assertNotIn(b'/proc/sysrq-trigger', result)
        self.assertNotIn(b'reboot -f -n', result)
        with self.assertRaises(ValueError):
            TOOLS['shutdown_script'](original + original)
        with self.assertRaises(ValueError):
            TOOLS['generic_initrd'](None, None, None, None, runtime_shutdown=True)
        with self.assertRaises(ValueError):
            TOOLS['generic_initrd'](None, None, None, None, True, True, True)

    def test_trace(self):
        verify = runpy.run_path(str(HERE / 'verify-runtime-shutdown.py'))['verify']
        trace = ('EFI_SHUTDOWN requesting power off\n'
                 'umi_efi_power_off: (efi_power_off+0x0)\n'
                 'umi_efi_reset_type: (virt_efi_reset_system+0x0) type=2\n'
                 'umi_efi_reset: (virt_efi_reset_system+0x0)\n')
        verify(trace)
        for invalid in (trace.replace('type=2', 'type=1'), trace + 'umi_psci_power_off:',
                        trace + 'EFI_SHUTDOWN poweroff returned', trace.splitlines()[0]):
            with self.assertRaises(ValueError):
                verify(invalid)


if __name__ == '__main__':
    unittest.main()
