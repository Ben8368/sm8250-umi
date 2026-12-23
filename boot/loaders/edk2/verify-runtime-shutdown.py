#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Check EFI shutdown dispatch in a QEMU log or archived ramoops console."""
import argparse
from pathlib import Path
import re


def verify(text):
    request = text.find('EFI_SHUTDOWN requesting power off')
    handler = re.search(r'umi_efi_power_off:', text)
    types = list(re.finditer(r'umi_efi_reset_type:.*\btype=(0x[0-9a-fA-F]+|[0-9]+)\b', text))
    reset = re.search(r'umi_efi_reset:', text)
    if request < 0 or not handler or not types or not reset:
        raise ValueError('missing shutdown request or EFI dispatch trace')
    if any(int(match[1], 0) != 2 for match in types):
        raise ValueError('EFI reset type is not shutdown')
    if not request < handler.start() < types[0].start() < reset.start():
        raise ValueError('unexpected shutdown trace order')
    if any(marker in text for marker in ('umi_psci_power_off:', 'EFI_SHUTDOWN poweroff returned',
                                          'EFI_SHUTDOWN not requested', 'Kernel panic')):
        raise ValueError('shutdown returned, fell back to PSCI, or the kernel panicked')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('log', type=Path)
    args = parser.parse_args()
    try:
        verify(args.log.read_text(encoding='utf-8', errors='replace'))
    except ValueError as error:
        parser.exit(1, f'FAIL: {error}\n')
    print('PASS: EFI shutdown dispatch recorded without recorded PSCI fallback')


if __name__ == '__main__':
    main()
