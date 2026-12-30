# SPDX-License-Identifier: GPL-2.0-only
"""Plan a reinstall against the known 256 GB Umi layout without opening devices."""
from uuid import UUID

SECTOR_BYTES = 4096
SYSTEM_START = 2883584
SYSTEM_BYTES = 64 * 1024 ** 3
REFERENCE_UFS_BYTES = 62_201_856 * SECTOR_BYTES


def integer(value, label):
    if type(value) is not int or value < 0:
        raise ValueError(f"Invalid {label}")
    return value


def identifier(value, label):
    if not isinstance(value, str):
        raise ValueError(f"Invalid {label}")
    result = UUID(value)
    if not result.int:
        raise ValueError(f"Empty {label}")
    return result


def validated_userdata(document):
    """Check logical sfdisk JSON only. This cannot authorize physical writes."""
    table = document["partitiontable"]
    if (table["label"] != "gpt" or table["unit"] != "sectors"
            or integer(table["sectorsize"], "sector size") != SECTOR_BYTES):
        raise ValueError("Expected a 4 KiB GPT layout")
    first = integer(table["firstlba"], "first usable LBA")
    end = integer(table["lastlba"], "last usable LBA") + 1
    if first >= end:
        raise ValueError("Invalid usable GPT range")
    parts = table["partitions"]
    if not isinstance(parts, list) or not parts:
        raise ValueError("Missing GPT partitions")
    nodes, ids, targets = set(), set(), []
    ranges = []
    for part in parts:
        node = part["node"]
        if not isinstance(node, str) or not node or node in nodes:
            raise ValueError("Duplicate or invalid partition node")
        nodes.add(node)
        part_id = identifier(part["uuid"], "partition UUID")
        identifier(part["type"], "partition type")
        if part_id in ids:
            raise ValueError("Duplicate or empty partition UUID")
        ids.add(part_id)
        start = integer(part["start"], "partition start")
        size = integer(part["size"], "partition size")
        if not size or start < first or start + size > end:
            raise ValueError("Partition outside usable GPT range")
        ranges.append((start, start + size))
        if part.get("name") == "userdata":
            targets.append(part)
    previous_end = first
    for start, stop in sorted(ranges):
        if start < previous_end:
            raise ValueError("Overlapping GPT partitions")
        previous_end = stop
    if len(targets) != 1:
        raise ValueError("Expected exactly one userdata partition")
    return parts, targets[0], end


def plan_layout(document):
    parts, target, _ = validated_userdata(document)
    if target["start"] != SYSTEM_START or target["size"] * SECTOR_BYTES != SYSTEM_BYTES:
        raise ValueError("Unsupported userdata geometry; initialize layout separately")
    return {
        "mode": "offline-plan-only",
        "sector_bytes": SECTOR_BYTES,
        "system": {"name": "userdata", "node": target["node"], "partuuid": target["uuid"],
                   "start_lba": target["start"], "sectors": target["size"],
                   "bytes": SYSTEM_BYTES},
        "protected_partitions": len(parts) - 1,
        "requires_device_validation": True,
    }


def plan_first_install(document, disk_bytes, device):
    """Describe a destructive Android userdata split without changing the GPT."""
    parts, target, end = validated_userdata(document)
    system_sectors = SYSTEM_BYTES // SECTOR_BYTES
    start, size = target["start"], target["size"]
    system_end = start + system_sectors
    suffix = "p" if device[-1:].isdigit() else ""
    if (disk_bytes != REFERENCE_UFS_BYTES or target["node"] != f"{device}{suffix}34"
            or start != SYSTEM_START or start + size != end or system_end >= end):
        raise ValueError("Expected the stock 256 GB layout with userdata #34 spanning the disk tail")
    return {
        "mode": "first-install-plan-only",
        "sector_bytes": SECTOR_BYTES,
        "android_userdata_replaced": True,
        "protected_partitions": len(parts) - 1,
        "system": {"name": "userdata", "node": target["node"], "partuuid": target["uuid"],
                   "start_lba": start, "old_sectors": size, "sectors": system_sectors,
                   "bytes": SYSTEM_BYTES},
        "unallocated_tail": {"start_lba": system_end, "sectors": end - system_end,
                             "bytes": (end - system_end) * SECTOR_BYTES},
    }
