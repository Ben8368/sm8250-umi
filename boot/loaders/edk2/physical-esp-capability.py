#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Bind the physical ESP pre-start gate capability to build outputs."""
from hashlib import sha256
import json
from pathlib import Path
import sys

MARKER = 'UMI_PHYSICAL_ESP_PRESTART_QUIESCE_V1'.encode('utf-16le')
RECORD = 'physical-esp-capability.json'
LAUNCHER = 'AARCH64/UmiPhysicalEspBoot.efi'
FILES = ('SILICIUM_UEFI.fd', LAUNCHER, 'overlay-manifest.json')


def capability(read):
    manifest = json.loads(read(FILES[2]))
    if (manifest.get('umi_ufs_handoff_identity') is not True or
            not manifest.get('fnos_esp_uuid') or not manifest.get('runtime_reset')):
        raise ValueError('expected a physical ESP UFS firmware build')
    if MARKER not in read(LAUNCHER):
        raise ValueError('launcher lacks the pre-start quiesce capability')
    return {'schema': 1, 'capability': 'physical-esp-prestart-quiesce-v1',
            'sha256': {name: sha256(read(name)).hexdigest() for name in FILES}}


def verify(build, recorded_file):
    def read(name):
        return recorded_file(build, name)

    expected = capability(read)
    if json.loads(read(RECORD)) != expected:
        raise ValueError('physical ESP capability does not match the firmware build')


def main(build):
    # Called by the build script after copying outputs from the same build.
    # The record provides build integrity, not an authenticated signature.
    result = capability(lambda name: (build / name).read_bytes())
    (build / RECORD).write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')


if __name__ == '__main__':
    main(Path(sys.argv[1]))
