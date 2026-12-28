#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Create a private Linux staging tree for the experimental Umi trial service."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import shutil

import official_c1193_bsp as bsp

ROOT = Path(__file__).resolve().parents[3]
BOARD = ROOT / 'devices/xiaomi/umi'
OVERLAY = BOARD / 'rootfs-overlay'
SCRIPTS = Path(__file__).resolve().parent


def project_files():
    yield ROOT / 'boot/loaders/u-boot/publish-slot.py'
    yield bsp.BSP
    yield bsp.PON_PATCH
    yield BOARD / 'kernel/drivers/boot/umi-trial-memory.c'
    for name in ('umi-uboot-slot', 'umi_uboot_initrd', 'umi_official_compat',
                 'umi_trial', 'umi_ota_trial', 'umi_ota_health', 'umi_ota_status',
                 'umi_ota_preflight', 'umi_ota_status_http', 'umi_slot_bootargs',
                 'official_c1193_bsp'):
        yield SCRIPTS / (name + '.py')
    for name in ('source_layout.py', 'apply_adc5_fix.py'):
        yield bsp.DISPLAY90 / 'tools' / name
    for name in ('panel-xiaomi-umi-csot.c', 'umi_csot_commands.h', 'umi_csot_rate_90.h'):
        yield bsp.DISPLAY / name
    for name in ('qcom_fg', 'qcom_pm8150b_charger'):
        for stem in bsp.COMPOSITES[name]:
            yield bsp.POWER / (stem + '.c')
    for name in (*bsp.POWER_LAYOUT['POWER_HEADERS'], 'adc5_configure.inc'):
        yield bsp.POWER / name


def prepare(linux, output):
    # Deploy with ``tar --no-same-owner --no-same-permissions`` or by copying
    # into place as root: the staging owner (builder) must never leak into /.
    output.mkdir(mode=0o755)
    output.chmod(0o755)
    base = output / 'usr/lib/umi'

    def install(src, dest, executable=False):
        dest.parent.mkdir(parents=True, exist_ok=True)
        for directory in reversed(dest.parents):
            if directory == output or output in directory.parents:
                directory.chmod(0o755)
        shutil.copyfile(src, dest)
        dest.chmod(0o755 if executable else 0o644)

    lock = json.loads(bsp.BSP.read_text())
    for name, digest in lock['files'].items():
        install(linux / name, base / name)
        if bsp.sha(base / name) != digest:
            raise ValueError('unverified Linux input: ' + name)
    for source in project_files():
        install(source, base / source.relative_to(ROOT))
    for name in ('etc/kernel/postinst.d/zz-umi-uboot-slot',
                 'etc/systemd/system/umi-ota-enroll.service',
                 'etc/systemd/system/umi-ota-confirm.service',
                 'etc/systemd/system/umi-ota-stage.service',
                 'etc/systemd/system/umi-ota-status.socket',
                 'etc/systemd/system/umi-ota-status@.service'):
        install(OVERLAY / name, output / name, 'postinst.d' in name)
    manifest = []
    for entry in sorted(output.rglob('*')):
        if entry.is_file():
            manifest.append(f'{sha256(entry.read_bytes()).hexdigest()}  {entry.relative_to(output)}')
    (base / 'SHA256SUMS').write_text('\n'.join(manifest) + '\n')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('linux', type=Path, help='BSP source per sm8250-bsp.lock')
    parser.add_argument('output', type=Path, help='new private directory')
    args = parser.parse_args()
    prepare(args.linux, args.output)
