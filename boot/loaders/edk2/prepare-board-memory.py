# SPDX-License-Identifier: GPL-2.0-only
"""Bind the generated Umi EDK2 package to the shared memory description."""

from pathlib import Path
import re

BOARD_MEMORY = Path(__file__).resolve().parents[3] / "devices/xiaomi/umi/hardware/memory_map.py"
HEADER_NAME = "UmiBoardMemory.h"


def prepare(target, data, replace_once):
    ramoops = data["ramoops"]
    rpc = data["fastrpc"]
    dfps = data["dfps-data"]
    rpc_base, rpc_span = rpc["alloc-ranges"]

    # The firmware window scan indexes aligned starts from zero.
    if (rpc_base != 0 or rpc_span > 0xffffffff or not 0 < rpc["size"] <= rpc_span
            or not 0 < rpc["alignment"] <= rpc["size"]
            or rpc["alignment"] & (rpc["alignment"] - 1)
            or rpc["alignment"] < 4096 or rpc["size"] % 4096):
        raise SystemExit("Umi EDK2 FastRPC scan cannot represent these allocation constraints")

    # This pinned writer has a fixed ECC-free split and must agree with Linux
    # before any generated diagnostic profile can use it.
    serial = target / "Library/RamoopsSerialPortLib/RamoopsSerialPortLib.c"
    definitions = serial.read_text(encoding="utf-8")
    for name, expected in (
        ("UMI_RAMOOPS_CONSOLE_BASE", ramoops["base"]),
        ("UMI_RAMOOPS_CONSOLE_SIZE", ramoops["console-size"]),
        ("UMI_RAMOOPS_PMSG_BASE", ramoops["base"] + ramoops["console-size"]),
    ):
        values = re.findall(rf"^#define\s+{name}\s+(0x[0-9a-fA-F]+)U[L]*[ \t]*$", definitions, re.M)
        if len(values) != 1 or int(values[0], 16) != expected:
            raise SystemExit(f"{serial}: pinned {name} disagrees with Umi board memory")
    if (ramoops["record-size"] or ramoops["ecc-size"]
            or ramoops["console-size"] + ramoops["pmsg-size"] != ramoops["size"]):
        raise SystemExit("Umi board ramoops layout is incompatible with the pinned EDK2 writer")

    memory_map = target / "Library/MemoryMapLib/MemoryMapLib.c"
    original = memory_map.read_text(encoding="utf-8")
    rows = {}
    for name, region, fields in (
        ("Ramoops", ramoops, "AddMem, MEM_RES, UNCACHEABLE, Reserv, UNCACHED_UNBUFFERED_XN"),
        ("Display DFPS", dfps, "AddMem, MEM_RES, SYS_MEM_CAP, Reserv, WRITE_THROUGH_XN"),
    ):
        row = f'{{"{name}", {region["base"]:#x}, {region["size"]:#x}, {fields}}}'
        if original.count(row) != 1:
            raise SystemExit(f"{memory_map}: pinned {name} row disagrees with Umi board memory")
        rows[name] = row
    # A mapped, fixed DT reservation stays allocated through boot services.
    dfps_row = rows["Display DFPS"]
    replace_once(memory_map, dfps_row, dfps_row.replace("MEM_RES", "SYS_MEM").replace("Reserv,", "BsData,"))

    values = {
        "RPC_BYTES": rpc["size"],
        "RPC_ALIGN": rpc["alignment"],
        "RPC_LIMIT": rpc_span,
        "UMI_RAMOOPS_BASE": ramoops["base"],
        "UMI_RAMOOPS_BYTES": ramoops["size"],
        "UMI_RAMOOPS_CONSOLE_BYTES": ramoops["console-size"],
        "UMI_RAMOOPS_PMSG_BYTES": ramoops["pmsg-size"],
        "UMI_RAMOOPS_RECORD_BYTES": ramoops["record-size"],
        "UMI_RAMOOPS_ECC_BYTES": ramoops["ecc-size"],
    }
    path = target / "Application/LinuxFdtDiag" / HEADER_NAME
    path.write_text(
        "// SPDX-License-Identifier: BSD-2-Clause-Patent\n"
        "// Generated from Umi hardware/memory-map.json.\n"
        "#ifndef UMI_BOARD_MEMORY_H\n#define UMI_BOARD_MEMORY_H\n\n"
        f'#define UMI_RAMOOPS_PATH "/reserved-memory/ramoops@{ramoops["base"]:x}"\n'
        + "".join(f"#define {name}  {value:#x}ULL\n" for name, value in values.items())
        + "\n#endif\n",
        encoding="utf-8",
    )
