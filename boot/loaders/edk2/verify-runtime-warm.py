#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Check warm-reset trace evidence in a QEMU log or archived ramoops console."""
import argparse
from pathlib import Path
import re


def verify(text):
    request = text.find('EFI_RUNTIME requesting warm reset')
    types = list(re.finditer(r'umi_efi_reset_type:.*\btype=(0x[0-9a-fA-F]+|[0-9]+)\b', text))
    reset = re.search(r'umi_efi_reset:', text)
    if request < 0 or not types or not reset:
        raise ValueError('missing warm request or EFI reset trace')
    if any(int(match[1], 0) != 1 for match in types):
        raise ValueError('EFI reset type is not warm')
    if not request < types[0].start() < reset.start():
        raise ValueError('unexpected warm reset trace order')
    if any(marker in text for marker in ('umi_restart_fallback:', 'EFI_RUNTIME warm reboot returned',
                                          'EFI_RUNTIME warm reset not requested', 'Kernel panic')):
        raise ValueError('reset returned, fell back, or the kernel panicked')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('log', type=Path)
    args = parser.parse_args()
    try:
        verify(args.log.read_text(encoding='utf-8', errors='replace'))
    except ValueError as error:
        parser.exit(1, f'FAIL: {error}\n')
    print('PASS: warm EFI reset requested and entered without recorded Linux fallback')


if __name__ == '__main__':
    main()
