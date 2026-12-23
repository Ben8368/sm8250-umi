#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Validate a Umi SMMU survey log without inferring context-bank ownership."""
import argparse
from pathlib import Path
import re


def parse(text):
    records = [line.split('UMI_SMMU_SURVEY ', 1)[1].strip()
               for line in text.splitlines() if 'UMI_SMMU_SURVEY ' in line]
    if len(records) < 3 or records[0] != 'begin':
        raise ValueError('missing or damaged begin marker')
    header = re.fullmatch(r'CR0=([0-9a-fA-F]{8}) ID0=([0-9a-fA-F]{8}) ID1=([0-9a-fA-F]{8})', records[1])
    end = re.fullmatch(r'end groups=(\d+) active=(\d+)', records[-1])
    if not header or not end:
        raise ValueError('missing or damaged header/end marker')
    cr0, id0, id1 = (int(value, 16) for value in header.groups())
    groups, active = map(int, end.groups())
    if id0 == 0xFFFFFFFF or not id0 & (1 << 27) or cr0 & 8 or not 0 < groups <= 128 or groups != (id0 & 0xFF):
        raise ValueError('unsupported or inconsistent SMMU layout')
    slots = {}
    for record in records[2:-1]:
        match = re.fullmatch(r'slot=(\d+) SMR=([0-9a-fA-F]{8}) S2CR=([0-9a-fA-F]{8}) UFS=(\d+)', record)
        if not match:
            raise ValueError('damaged slot record')
        slot, smr, s2cr, reported = match.groups()
        slot, smr, s2cr, reported = int(slot), int(smr, 16), int(s2cr, 16), int(reported)
        mask = (smr >> 16) & 0x7FFF
        matches = sum((1 << bit) for bit, sid in enumerate((0xE0, 0x4E0))
                      if ((smr ^ sid) & 0x7FFF & ~mask) == 0)
        if slot >= groups or slot in slots or not smr & 0x80000000 or matches != reported:
            raise ValueError('inconsistent slot record')
        slots[slot] = (smr, s2cr, reported)
    if active != len(slots):
        raise ValueError('active slot count mismatch')
    return cr0, id0, id1, groups, slots


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('log', type=Path)
    args = parser.parse_args()
    try:
        cr0, id0, id1, groups, slots = parse(args.log.read_text(encoding='utf-8', errors='replace'))
    except ValueError as error:
        parser.exit(1, f'Survey not verified: {error}\n')
    print(f'CR0={cr0:08X} ID0={id0:08X} ID1={id1:08X} groups={groups} active={len(slots)}')
    for slot, (smr, s2cr, matches) in slots.items():
        print(f'slot={slot} SMR={smr:08X} S2CR={s2cr:08X} UFS={matches}')
    print('Context-bank ownership is not established by this survey.')


if __name__ == '__main__':
    main()
