# SPDX-License-Identifier: GPL-2.0-only
"""Install a signed wireless regulatory database from a pinned archive."""
import shutil
import subprocess
import tempfile
from pathlib import Path

from base_image import digest
from native_rootfs_paths import inside

VERSION = "2026.05.30-0ubuntu1~24.04.1"
DEB = f"wireless-regdb_{VERSION}_all.deb"
SHA256 = "e4ee541d99f009f1225100fead946907afe3ad9b614fd5707f7363d7a9c03d39"
URL = f"https://archive.ubuntu.com/ubuntu/pool/main/w/wireless-regdb/{DEB}"
FILES = {
    "lib/firmware/regulatory.db": ("usr/lib/firmware/regulatory.db",
        "2fb33ca0074db573e05ef7dd50bb45b63c0ff98b7e852e1105ebad536fae8e6b"),
    "lib/firmware/regulatory.db.p7s": ("usr/lib/firmware/regulatory.db.p7s",
        "c941c08f51c93e46722293b85631604c3740d86c3de0c75f79aef50d2e919179"),
    "usr/share/doc/wireless-regdb/copyright": ("usr/share/doc/umi-wireless-regdb/copyright",
        "aac5441a2957ad9688be622b5c3e6f73df25b6947159e45bc20752a234ad597f"),
}


def install_regdb(root, archive=None):
    with tempfile.TemporaryDirectory(prefix="umi-regdb-") as scratch:
        scratch = Path(scratch)
        if archive is None:
            archive = scratch / DEB
            subprocess.run(["curl", "--fail", "--silent", "--show-error", "--location",
                            "--proto", "=https", "--proto-redir", "=https", "--retry", "3",
                            "--max-time", "120", "--output", archive, URL], check=True)
        if digest(archive, "sha256") != SHA256:
            raise ValueError("Wireless regulatory database archive SHA-256 mismatch")
        extracted = scratch / "data"
        subprocess.run(["dpkg-deb", "--extract", archive, extracted], check=True)
        for member, (name, expected) in FILES.items():
            source = extracted / member
            if source.is_symlink() or not source.is_file() or digest(source, "sha256") != expected:
                raise ValueError(f"Wireless regulatory database member mismatch: {member}")
            # The donor's alternatives may point outside the staging tree.
            target = inside(root, Path(name).parent) / Path(name).name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.unlink(missing_ok=True)
            shutil.copyfile(source, target)
            target.chmod(0o644)
    return {"deb": DEB, "sha256": SHA256, "source": URL,
            "files": {name: expected for name, expected in FILES.values()}}
