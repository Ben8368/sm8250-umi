# SPDX-License-Identifier: GPL-2.0-only
"""Check the native image prerequisites for SSH-driven enterprise Wi-Fi setup."""
from native_rootfs_paths import inside

EXECUTABLES = (
    "usr/bin/python3", "usr/bin/nmcli", "usr/bin/sudo",
    "usr/sbin/NetworkManager", "usr/sbin/wpa_supplicant",
)
CA_BUNDLE = "etc/ssl/certs/ca-certificates.crt"


def check_tree(root):
    for name in EXECUTABLES:
        path = inside(root, name)
        if not path.is_file() or not path.stat().st_mode & 0o111:
            raise ValueError(f"Missing network executable: {name}")
        if name == "usr/bin/sudo" and not path.stat().st_mode & 0o4000:
            raise ValueError("sudo must retain its setuid mode")
    bundle = inside(root, CA_BUNDLE)
    if not bundle.is_file() or not bundle.stat().st_size:
        raise ValueError("Missing network CA bundle")


def verify_image(guest):
    for name in EXECUTABLES:
        path = "/" + name
        if not guest.is_file(path, followsymlinks=True) or not guest.statns(path)["st_mode"] & 0o111:
            raise ValueError(f"Missing network executable: {name}")
        if name == "usr/bin/sudo" and not guest.statns(path)["st_mode"] & 0o4000:
            raise ValueError("sudo must retain its setuid mode")
    path = "/" + CA_BUNDLE
    if not guest.is_file(path, followsymlinks=True) or not guest.statns(path)["st_size"]:
        raise ValueError("Missing network CA bundle")
