#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Validate a Umi SMMU survey log without inferring context-bank ownership."""
import argparse
from pathlib import Path
import re
import struct
from zlib import crc32


def parse_frame(records, checked):
    if len(records) < 3 or records[0] != 'begin':
        raise ValueError('missing or damaged begin marker')
    header = re.fullmatch(r'CR0=([0-9a-fA-F]{8}) ID0=([0-9a-fA-F]{8}) ID1=([0-9a-fA-F]{8})', records[1])
    checksum = r' crc32=([0-9a-fA-F]{8})' if checked else ''
    end = re.fullmatch(r'end groups=(\d+) active=(\d+)' + checksum, records[-1])
    if not header or not end:
        raise ValueError('missing or damaged header/end marker')
    cr0, id0, id1 = (int(value, 16) for value in header.groups())
    groups, active = map(int, end.group(1, 2))
    if id0 == 0xFFFFFFFF or not id0 & (1 << 27) or cr0 & 8 or not 0 < groups <= 128 or groups != (id0 & 0xFF):
        raise ValueError('unsupported or inconsistent SMMU layout')
    slots = {}
    data = bytearray(struct.pack('<III', cr0, id0, id1))
    for record in records[2:-1]:
        match = re.fullmatch(r'slot=(\d+) SMR=([0-9a-fA-F]{8}) S2CR=([0-9a-fA-F]{8}) UFS=(\d+)', record)
        if not match:
            raise ValueError('damaged slot record')
        slot, smr, s2cr, reported = match.groups()
        slot, smr, s2cr, reported = int(slot), int(smr, 16), int(s2cr, 16), int(reported)
        mask = (smr >> 16) & 0x7FFF
        matches = sum((1 << bit) for bit, sid in enumerate((0xE0, 0x4E0))
                      if ((smr ^ sid) & 0x7FFF & ~mask) == 0)
        if slot >= groups or (slots and slot <= next(reversed(slots))) or not smr & 0x80000000 or matches != reported:
            raise ValueError('inconsistent slot record')
        slots[slot] = (smr, s2cr, reported)
        data.extend(struct.pack('<III', slot, smr, s2cr))
    if active != len(slots):
        raise ValueError('active slot count mismatch')
    if checked and crc32(data) != int(end[3], 16):
        raise ValueError('survey CRC mismatch')
    return cr0, id0, id1, groups, slots


def relay_records(text, source):
    """Select one complete transfer; never combine the archive with live pstore."""
    if source not in ('archive', 'current'):
        raise ValueError('unknown relay source')
    marker = f'UMI_RELAY {source} '
    lines = [line.split(marker, 1)[1] for line in text.splitlines() if marker in line]
    count = len(lines) - 1
    if not 0 < count <= 262 or lines[-1] != f'records={count}' or any(
            not line.startswith('UMI_SMMU_SURVEY v2.') for line in lines[:-1]):
        raise ValueError(f'missing, repeated or incomplete {source} transfer')
    return '\n'.join(lines[:-1])


def verify(text, require_crc=False, relay=None):
    if relay is not None:
        text = relay_records(text, relay)
        require_crc = True
    elif 'UMI_RELAY ' in text:
        raise ValueError('select --relay current or --relay archive for a relayed log')
    records = [line.split('UMI_SMMU_SURVEY ', 1)[1].strip()
               for line in text.splitlines() if 'UMI_SMMU_SURVEY ' in line]
    if not any(record.startswith('v2.') for record in records):
        if require_crc:
            raise ValueError('no checksummed survey')
        return parse_frame(records, False), 'legacy frame, no CRC'

    copies = {'v2.1': [], 'v2.2': []}
    previous = ''
    for record in records:
        tag, _, body = record.partition(' ')
        if tag not in copies or tag < previous or (body == 'begin' and 'begin' in copies[tag]):
            raise ValueError('mixed or repeated surveys, isolate a single boot')
        copies[tag].append(body)
        previous = tag

    valid = {}
    errors = []
    for tag, lines in copies.items():
        try:
            valid[tag] = parse_frame(lines, True)
        except ValueError as error:
            errors.append(f'{tag} {error}')
    if not valid:
        raise ValueError(', '.join(errors))
    result = next(iter(valid.values()))
    if any(value != result for value in valid.values()):
        raise ValueError('conflicting checksummed copies')
    return result, ', '.join([f'CRC verified on {" and ".join(valid)}', *errors])


def parse(text):
    return verify(text)[0]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('log', type=Path)
    parser.add_argument('--require-crc', action='store_true', help='reject legacy logs without a CRC')
    parser.add_argument('--relay', choices=('archive', 'current'), help='select one initramfs relay, requires CRC')
    args = parser.parse_args()
    try:
        result, detail = verify(args.log.read_text(encoding='utf-8', errors='replace'), args.require_crc, args.relay)
        cr0, id0, id1, groups, slots = result
    except (ValueError, OSError) as error:
        parser.exit(1, f'Survey not verified: {error}\n')
    print(detail)
    print(f'CR0={cr0:08X} ID0={id0:08X} ID1={id1:08X} groups={groups} active={len(slots)}')
    for slot, (smr, s2cr, matches) in slots.items():
        print(f'slot={slot} SMR={smr:08X} S2CR={s2cr:08X} UFS={matches}')
    print('Context-bank ownership is not established by this survey.')


if __name__ == '__main__':
    main()
