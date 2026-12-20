#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Reassemble a stock Umi split ZAP image without changing signed segments."""
import argparse
import hashlib
import json
from pathlib import Path
import struct


def assemble(directory):
    names = ["a650_zap.mdt", *(f"a650_zap.b{i:02}" for i in range(3))]
    parts = {name: (directory / name).read_bytes() for name in names}
    metadata, *segments = (parts[name] for name in names)
    if not 52 <= len(metadata) <= 1024 * 1024 or metadata[:6] != b"\x7fELF\x01\x01":
        raise ValueError("Expected ELF32 little-endian ZAP metadata")
    offset, = struct.unpack_from("<I", metadata, 28)
    stride, count = struct.unpack_from("<HH", metadata, 42)
    if offset < 52 or stride != 32 or count != 3 or offset + count * stride > len(metadata):
        raise ValueError("Expected three ZAP program headers")
    headers = [struct.unpack_from("<8I", metadata, offset + i * stride) for i in range(count)]
    if (headers[0][0] == 1 or headers[0][1] != 0 or
            headers[1][6] & (7 << 24) != 2 << 24 or headers[2][0] != 1 or
            metadata != segments[0] + segments[1]):
        raise ValueError("Unexpected ZAP header or packed metadata")
    end = 0
    for header, segment in zip(headers, segments):
        start, size = header[1], header[4]
        if not size or size != len(segment) or start < end or start + size > 1024 * 1024:
            raise ValueError("Invalid or overlapping ZAP segment")
        end = start + size
    image = bytearray(end)
    for header, segment in zip(headers, segments):
        image[header[1]:header[1] + len(segment)] = segment
    return bytes(image), {name: hashlib.sha256(data).hexdigest() for name, data in parts.items()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    image, inputs = assemble(args.directory)
    with args.output.open("xb") as stream:
        stream.write(image)
    print(json.dumps({"inputs_sha256": inputs, "output_sha256": hashlib.sha256(image).hexdigest()}, indent=2))


if __name__ == "__main__":
    main()
