#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Inspect a Umi Recovery target or stream a verified install image over USB ACM."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys
from time import monotonic

from prepare import read_lock
from recovery_layout import SECTOR_BYTES, SYSTEM_BYTES

CHUNK = 1 << 20
SUPERBLOCKS = (64 << 10, 64 << 20)
OFFER = re.compile(rb"(UMI_INSTALL/1|UMI_FIRST_INSTALL/1) ([a-f0-9-]{36}) ([0-9]+) ([a-f0-9]{64})")


def wait_line(port, predicate, timeout=60):
    end = monotonic() + timeout
    pending = bytearray()
    while monotonic() < end:
        pending.extend(port.read_until(size=512))
        if len(pending) >= 512:
            pending.clear()
        if not pending.endswith(b"\n"):
            continue
        line = pending.strip()
        pending.clear()
        if line.startswith(b"ERROR"):
            raise ValueError(line.decode("ascii", "replace"))
        if predicate(line):
            return line
    raise TimeoutError("No expected reply from Umi EFI Recovery")


def offer(port):
    port.write(b"\n")  # Refresh an idle menu even if its first prompt was missed.
    wait_line(port, lambda line: line == b"Select:")
    port.write(b"3\n")
    line = wait_line(port, lambda item: OFFER.fullmatch(item) is not None)
    protocol, uuid, size, gpt = OFFER.fullmatch(line).groups()
    return uuid.decode("ascii"), int(size), gpt.decode("ascii"), protocol == b"UMI_FIRST_INSTALL/1"


def check_port(device, ports):
    path = os.path.normcase(os.path.realpath(device))
    if not any(os.path.normcase(os.path.realpath(port.device)) == path
               and (port.vid, port.pid) == (0x1D6B, 0x0104)
               and (port.serial_number or "").upper() == "UMI-EFI-RECOVERY"
               for port in ports):
        raise ValueError("Choose the USB ACM port marked UMI-EFI-RECOVERY")


def inspect_image(stream, manifest):
    image = manifest["image"]
    lock = read_lock()
    info = os.fstat(stream.fileno())
    size, digest = image["bytes"], image["sha256"]
    if (manifest["format"] != 1 or manifest["release"] != "6.18.18.c1193-trim"
            or manifest["source"]["iso_sha256"] != lock["sha256"]
            or manifest["source"]["archive"]["sha256"] != lock["trimfs_sha256"]
            or type(size) is not int or not stat.S_ISREG(info.st_mode) or info.st_size != size
            or not (128 << 20) <= size <= SYSTEM_BYTES or size % SECTOR_BYTES
            or hashlib.file_digest(stream, "sha256").hexdigest() != digest):
        raise ValueError("Install media does not match the locked c1193 ISO and image manifest")
    return size, digest


def transfer(port, stream, uuid, size, digest):
    port.write(f"INSTALL {uuid} {size} {digest}\n".encode("ascii"))
    wait_line(port, lambda line: line == b"HEADERS")
    for offset in SUPERBLOCKS:
        stream.seek(offset)
        header = stream.read(SECTOR_BYTES)
        if len(header) != SECTOR_BYTES:
            raise ValueError("Install media changed during transfer")
        port.write(header)
    wait_line(port, lambda line: line == b"READY")
    stream.seek(0)
    zero = bytes(CHUNK)
    for offset in range(0, size, CHUNK):
        length = min(CHUNK, size - offset)
        data = stream.read(length)
        if len(data) != length:
            raise ValueError("Install media changed during transfer")
        port.write(b"\0" if data == zero[:length] else b"\x01" + data)
        if offset and offset % (256 << 20) == 0:
            print(f"Sent {offset >> 20} / {size >> 20} MiB", flush=True)
    port.write(b"END!")
    wait_line(port, lambda line: line == b"VERIFY")
    wait_line(port, lambda line: line == b"DONE", timeout=900)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", required=True, help="USB ACM port of UMI-EFI-RECOVERY")
    parser.add_argument("--partuuid", help="exact userdata PARTUUID from an inspection session")
    parser.add_argument("media", type=Path, nargs="?", help="install media directory; omit to inspect")
    args = parser.parse_args()
    if bool(args.media) != bool(args.partuuid):
        parser.error("provide both the media directory and --partuuid to replace the system")
    try:
        import serial
        from serial.tools.list_ports import comports

        check_port(args.port, comports())
        if not args.media:
            with serial.Serial(args.port, baudrate=115200, timeout=1, write_timeout=30) as port:
                target, capacity, gpt, first_install = offer(port)
                if not first_install:
                    port.write(b"QUIT\n")
                print(f"userdata PARTUUID={target} bytes={capacity} GPT_SHA256={gpt}")
                if first_install:
                    print(f"Layout initialization required. System: {SYSTEM_BYTES} bytes. "
                          f"Unallocated tail after split: {capacity - SYSTEM_BYTES} bytes. "
                          "Installation will replace Android userdata.")
            return
        manifest = json.loads((args.media / "install.json").read_text(encoding="utf-8"))
        with (args.media / "rootfs.img").open("rb") as stream:
            size, digest = inspect_image(stream, manifest)
            print(f"Verified {size} bytes sha256={digest}", flush=True)
            with serial.Serial(args.port, baudrate=115200, timeout=1, write_timeout=30) as port:
                target, capacity, gpt, first_install = offer(port)
                if first_install:
                    raise ValueError("Stock userdata requires separate first-install layout initialization")
                if target != args.partuuid or size > capacity:
                    port.write(b"QUIT\n")
                    raise ValueError(f"Unexpected target userdata PARTUUID={target} bytes={capacity}")
                print(f"Replacing userdata PARTUUID={target} GPT_SHA256={gpt}", flush=True)
                transfer(port, stream, target, size, digest)
        print("Recovery verified the installed system. Select Reboot on the phone or USB console.")
    except (ImportError, OSError, ValueError, KeyError, TypeError) as error:
        parser.exit(1, f"Recovery install failed: {error}\n")


if __name__ == "__main__":
    main()
