#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Write optional, bounded arguments to the kernel slot's verified DTB."""
from pathlib import Path
import re
import subprocess


PROPERTY = 'xiaomi,umi-bootargs'
CONFIG = 'etc/umi-ota-bootargs'
PATTERNS = {
    'loglevel': r'[0-8]',
    'consoleblank': r'[0-9]{1,5}',
    'rootdelay': r'[0-9]{1,2}',
}


def parse(text):
    seen = set()
    args = text.split()
    for arg in args:
        key, _, value = arg.partition('=')
        if key in seen or key not in PATTERNS or not re.fullmatch(PATTERNS[key], value):
            raise ValueError(f'unsupported or duplicate slot boot argument: {key}')
        seen.add(key)
    return ' '.join(args)


def configured(config):
    config = Path(config)
    return parse(config.read_text(encoding='ascii')) if config.is_file() else ''


def apply(dtb, config):
    args = configured(config)
    if args:
        subprocess.run(['fdtput', '-ts', dtb, '/chosen', PROPERTY, args], check=True)
    else:
        names = subprocess.check_output(['fdtget', '-p', dtb, '/chosen'], text=True).split()
        if PROPERTY in names:
            subprocess.run(['fdtput', '-d', dtb, '/chosen', PROPERTY], check=True)
