# SPDX-License-Identifier: GPL-2.0-only
"""Install the pinned upstream QCA6390 PCIe firmware and its notice."""
import base64
import hashlib
import json
import os
from pathlib import Path
import urllib.request

from native_rootfs_paths import inside, replace_file

COMMIT = "99d64b4f788c16e81b6550ef94f43c6b91cfad2d"
SOURCE = ("https://kernel.googlesource.com/pub/scm/linux/kernel/git/firmware/"
          "linux-firmware/+/" + COMMIT + "/ath11k/QCA6390/hw2.0/")
FIRMWARE_DIR = "usr/lib/firmware/ath11k/QCA6390/hw2.0"
NOTICE = "usr/share/doc/umi-qca6390-firmware/Notice.txt"
FILES = {
    "amss.bin": "8ab2a06422e3989012df423bb6a156fde2c3feb4cd5db4c5d3588f674dc872ff",
    "m3.bin": "1921d25edb52f90a7a0acc7275861e14399f904d579aae9f7ab1c4d28533fad6",
    "board-2.bin": "dd865b73d172c224a6e8a998dd05342b0294883e5f8514fae663d357e9be7725",
    "Notice.txt": "2facd28901420b9b58248ec3c17d4ea4693165b72f36106d5537ea4bb9380f1b",
}


def read_inputs():
    directory = os.environ.get("UMI_QCA6390_FIRMWARE_DIR")
    if os.environ.get("FNOS_OFFLINE") == "1" and not directory:
        raise ValueError("Offline builds require UMI_QCA6390_FIRMWARE_DIR")
    result = {}
    for name, expected in FILES.items():
        if directory:
            path = Path(directory) / name
            if path.is_symlink() or not path.is_file():
                raise ValueError(f"Invalid QCA6390 input: {name}")
            data = path.read_bytes()
        else:
            with urllib.request.urlopen(SOURCE + name + "?format=TEXT", timeout=120) as response:
                data = base64.b64decode(response.read(), validate=True)
        if hashlib.sha256(data).hexdigest() != expected:
            raise ValueError(f"QCA6390 firmware digest mismatch: {name}")
        result[name] = data
    return result


def install_wifi(root):
    for name, data in read_inputs().items():
        destination = NOTICE if name == "Notice.txt" else f"{FIRMWARE_DIR}/{name}"
        target = inside(root, Path(destination).parent) / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.unlink(missing_ok=True)
        target.write_bytes(data)
        target.chmod(0o644)
    record = {"commit": COMMIT, "source": SOURCE, "files": FILES}
    replace_file(inside(root, "etc/umi-build") / "qca6390-wifi.json", json.dumps(record, indent=2) + "\n")
    manifest = inside(root, "etc/umi-build/firmware.json")
    if manifest.is_file():
        inventory = json.loads(manifest.read_text())
        for name in ("amss.bin", "m3.bin", "board-2.bin"):
            relative = f"ath11k/QCA6390/hw2.0/{name}"
            if relative in inventory["files"]:
                inventory["files"][relative] = FILES[name]
        replace_file(manifest, json.dumps(inventory, indent=2) + "\n")
    return record


def verify_wifi(guest):
    for name, expected in FILES.items():
        path = "/" + (NOTICE if name == "Notice.txt" else f"{FIRMWARE_DIR}/{name}")
        if guest.is_symlink(path) or not guest.is_file(path) or guest.checksum("sha256", path) != expected:
            raise ValueError(f"QCA6390 firmware missing or changed: {name}")
    record = json.loads(guest.cat("/etc/umi-build/qca6390-wifi.json"))
    if record != {"commit": COMMIT, "source": SOURCE, "files": FILES}:
        raise ValueError("QCA6390 firmware provenance mismatch")
