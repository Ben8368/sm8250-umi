#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Check Umi board reservations in DTBs prepared for Linux handoff."""

import argparse
import json
from pathlib import Path
import struct
import subprocess

DESCRIPTION = Path(__file__).with_name("memory-map.json")
RAMOOPS_SIZES = ("console-size", "pmsg-size", "record-size", "ecc-size")
PARENT = "/reserved-memory"


def load():
    data = json.loads(DESCRIPTION.read_text(encoding="utf-8"))
    for region in data.values():
        for key, value in region.items():
            region[key] = tuple(int(item, 16) for item in value) if isinstance(value, list) else int(value, 16)
    return data


def verify_dtb(dtb):
    data = load()

    def fdtget(*args):
        result = subprocess.run(["fdtget", *args], capture_output=True, text=True)
        if result.returncode:
            raise ValueError(result.stderr.strip())
        return result.stdout.split()

    def check(node, required, absent=()):
        properties = fdtget("-p", dtb, node)
        for prop, expected in required.items():
            actual = None
            if prop in properties:
                actual = bytes(int(value, 16) for value in fdtget("-t", "bx", dtb, node, prop))
            if actual != expected:
                got = "missing" if actual is None else actual.hex(" ") or "empty"
                want = expected.hex(" ") or "empty"
                raise ValueError(f"{node}/{prop}: expected {want}, got {got}")
        for prop in absent:
            if prop in properties:
                raise ValueError(f"{node}/{prop}: expected absent")
        if "status" in properties and fdtget("-t", "s", dtb, node, "status") not in (["ok"], ["okay"]):
            raise ValueError(f"{node}/status: expected enabled")

    check("/", {"#address-cells": struct.pack(">I", 2), "#size-cells": struct.pack(">I", 2)})
    check(PARENT, {
        "#address-cells": struct.pack(">I", 2),
        "#size-cells": struct.pack(">I", 2),
        "ranges": b"",
    })
    ramoops = data["ramoops"]
    check(f"{PARENT}/ramoops@{ramoops['base']:x}", {
        "reg": struct.pack(">QQ", ramoops["base"], ramoops["size"]),
        "compatible": b"ramoops\0",
        "no-map": b"",
        **{key: struct.pack(">I", ramoops[key]) for key in RAMOOPS_SIZES},
    }, absent=("reusable",))
    dfps = data["dfps-data"]
    check(f"{PARENT}/dfps-data@{dfps['base']:x}", {
        "reg": struct.pack(">QQ", dfps["base"], dfps["size"]),
    }, absent=("no-map", "reusable"))
    rpc = data["fastrpc"]
    check(f"{PARENT}/fastrpc", {
        "compatible": b"shared-dma-pool\0",
        "size": struct.pack(">Q", rpc["size"]),
        "alignment": struct.pack(">Q", rpc["alignment"]),
        "alloc-ranges": struct.pack(">QQ", *rpc["alloc-ranges"]),
        "reusable": b"",
    }, absent=("reg", "no-map", "linux,cma-default"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dtb", type=Path, nargs="+", help="Umi DTB(s) handed off to Linux, after applicable fixups")
    args = parser.parse_args()
    for dtb in args.dtb:
        try:
            verify_dtb(dtb)
        except (OSError, ValueError) as error:
            parser.exit(1, f"{dtb}: Umi board memory mismatch: {error}\n")
        print(f"PASS: {dtb}: Umi ramoops, DFPS and FastRPC memory")


if __name__ == "__main__":
    main()
