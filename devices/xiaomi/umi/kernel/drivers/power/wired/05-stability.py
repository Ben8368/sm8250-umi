# SPDX-License-Identifier: GPL-2.0-only
"""Use the same patched working copy for Kbuild and the host transport tests."""
import subprocess

for name in ('pdphy-rx.patch', 'pps-stability.patch', 'pps-finish-diagnostics.patch',
             'pps-stability-tests.patch', 'pps-sensor-recovery.patch'):
    subprocess.run(['patch', '-p1', '--batch', '--forward', '--fuzz=0',
                    '--no-backup-if-mismatch', '-i', here / 'drivers/power/wired' / name],
                   cwd=inputs, check=True)
