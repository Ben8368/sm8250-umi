# SPDX-License-Identifier: GPL-2.0-only
"""Create the kernel-, overlay- and UUID-independent fnOS base."""
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import tempfile

from base_image import digest
from native_cache import check_input, file_hashes, tool_versions
from native_rootfs_firmware import install_firmware
from native_rootfs_paths import inside, remove_path, replace_file
from native_rootfs_regdb import SHA256 as REGDB_SHA256, install_regdb
from native_rootfs_wifi import COMMIT as WIFI_COMMIT, install_wifi, read_inputs as read_wifi_inputs
from native_rootfs_services import RAID_GLIBC_DIR
from native_rootfs_startup import configure_bluez

DONOR_HOOKS = ("etc/kernel/postinst.d/10-sync-dtb", "etc/kernel/postinst.d/15-update-ukernel-ver",
               "etc/kernel/postinst.d/zz-update-grub", "etc/initramfs/post-update.d/99-uboot",
               "etc/initramfs/post-update.d/zz-update-uinitrd")
TRIAL_KERNEL_HEADERS = "linux-headers-6.18.18.c1193-trim"
BLUEZ_VERSION = "5.66-1+deb12u2"
BLUEZ_DEB = f"bluez_{BLUEZ_VERSION}_arm64.deb"
BLUEZ_SHA256 = "e99de09d48321f36f87d9e0017c57b57c6e38203b17b28640094a18c1d98905d"
BLUEZ_URL = f"https://deb.debian.org/debian/pool/main/b/bluez/{BLUEZ_DEB}"
BLUEZ_FILES = ("usr/bin/btmgmt", "usr/bin/bluetoothctl", "usr/libexec/bluetooth/bluetoothd",
               "usr/share/doc/bluez/copyright", "usr/share/dbus-1/system-services/org.bluez.service")

RAID_GLIBC_VERSION = "2.41-12+deb13u5"
RAID_GLIBC_DEB = f"libc6_{RAID_GLIBC_VERSION}_arm64.deb"
RAID_GLIBC_DEB_SHA256 = "0966fc3da1a26cc57647c68b5736f791b6e7eb498173a7993f63b6c89b4ed4f5"
RAID_GLIBC_URL = f"https://deb.debian.org/debian/pool/main/g/glibc/{RAID_GLIBC_DEB}"
RAID_GLIBC_FILES = {
    "usr/lib/aarch64-linux-gnu/ld-linux-aarch64.so.1": (
        RAID_GLIBC_DIR + "/ld-linux-aarch64.so.1", 0o755,
        "8839358cf3489b3399256c8ad6daff5147e61023cc3dd584966dfb3eb1928035"),
    "usr/lib/aarch64-linux-gnu/libc.so.6": (
        RAID_GLIBC_DIR + "/libc.so.6", 0o644,
        "8ca3645e66bacafe8f1f0d3a1919ec2b1f3931ec99015beec432a88ec5a4704e"),
    "usr/share/doc/libc6/copyright": (
        "usr/share/doc/umi-raid456-glibc/copyright", 0o644,
        "f5788886720a2605a946e81d571e6c8162b09f58d2e2ceb8d36e5768fccd850d"),
}


def install_raid_glibc(root, archive):
    with tempfile.TemporaryDirectory(prefix="umi-raid-glibc-") as scratch:
        scratch = Path(scratch)
        if archive is None:
            archive = scratch / RAID_GLIBC_DEB
            subprocess.run(["curl", "--fail", "--silent", "--show-error", "--location",
                            "--proto", "=https", "--proto-redir", "=https", "--retry", "3",
                            "--max-time", "120", "--output", archive, RAID_GLIBC_URL], check=True)
        if digest(archive, "sha256") != RAID_GLIBC_DEB_SHA256:
            raise ValueError("Debian RAID456 runtime archive SHA-256 mismatch")
        extracted = scratch / "data"
        subprocess.run(["dpkg-deb", "--extract", archive, extracted], check=True)
        for member, (name, mode, sha256) in RAID_GLIBC_FILES.items():
            source = extracted / member
            if source.is_symlink() or not source.is_file() or digest(source, "sha256") != sha256:
                raise ValueError(f"Debian RAID456 runtime member mismatch: {member}")
            target = inside(root, name)
            target.parent.mkdir(parents=True, exist_ok=True)
            with source.open("rb") as payload, target.open("xb") as stream:
                shutil.copyfileobj(payload, stream)
            target.chmod(mode)


def install_bluez(root, archive):
    # Install through the donor's dpkg, so maintainer scripts, conffiles and
    # package metadata agree and the target's package manager can update it.
    # A native ARM64 host or registered qemu-aarch64 binfmt is required.
    tmpdir = inside(root, "tmp")
    tmpdir.mkdir(exist_ok=True)
    inside(root, "run").mkdir(exist_ok=True)
    log = inside(root, "var/log/dpkg.log")
    log.parent.mkdir(parents=True, exist_ok=True)
    log.touch(exist_ok=True)
    no_start = inside(root, "usr/sbin") / "policy-rc.d"
    devnull = inside(root, "dev") / "null"
    devnull.parent.mkdir(exist_ok=True)
    if any(path.exists() or path.is_symlink() for path in (no_start, devnull)):
        raise ValueError("Unexpected daemon start policy or /dev/null in donor staging")
    with tempfile.TemporaryDirectory(prefix="umi-bluez-", dir=tmpdir) as tmp:
        deb = Path(tmp) / BLUEZ_DEB
        if archive is None:
            subprocess.run(["curl", "--fail", "--silent", "--show-error", "--location",
                            "--proto", "=https", "--proto-redir", "=https", "--retry", "3",
                            "--max-time", "120", "--output", deb, BLUEZ_URL], check=True)
        else:
            shutil.copyfile(archive, deb)
        if digest(deb, "sha256") != BLUEZ_SHA256:
            raise ValueError("Debian BlueZ ARM64 archive SHA-256 mismatch")
        try:
            os.mknod(devnull, stat.S_IFCHR | 0o666, os.makedev(1, 3))
            devnull.chmod(0o666)
            with no_start.open("x", encoding="ascii") as policy:
                policy.write("#!/bin/sh\nexit 101\n")
            no_start.chmod(0o755)
            command = ["chroot", root]
            subprocess.run([*command, "/usr/bin/dpkg", "-i", "/" + str(deb.relative_to(root))], check=True)
            status = subprocess.check_output([*command, "/usr/bin/dpkg-query", "-W",
                                              "-f=${Status}\t${Version}", "bluez"], text=True)
            if status != f"install ok installed\t{BLUEZ_VERSION}":
                raise ValueError("BlueZ installation was not fully configured")
        finally:
            no_start.unlink(missing_ok=True)
            devnull.unlink(missing_ok=True)
    configure_bluez(root)
    return {"deb": BLUEZ_DEB, "sha256": BLUEZ_SHA256, "version": BLUEZ_VERSION,
            "source": f"https://sources.debian.org/src/bluez/{BLUEZ_VERSION}/",
            "files": {name: digest(inside(root, name), "sha256") for name in BLUEZ_FILES}}


def preserve_trial_kernel_headers(root):
    source = inside(root, "usr/src")
    headers = source / TRIAL_KERNEL_HEADERS
    if headers.is_symlink() or not headers.is_dir():
        raise ValueError("Locked fnOS userland is missing c1193 headers required by U-Boot OTA")
    for child in source.glob("linux-headers-*"):
        if child.name != TRIAL_KERNEL_HEADERS:
            remove_path(child)
    resolved_headers = headers.resolve()
    for path in headers.rglob("*"):
        if not path.is_symlink():
            continue
        try:
            path.resolve(strict=False).relative_to(resolved_headers)
        except (OSError, RuntimeError, ValueError):
            remove_path(path)


def base_inputs(source, firmware, firmware_sha256, audio, modem, raid_glibc, bluez_deb, regdb_deb):
    check_input(firmware, firmware_sha256)
    if os.environ.get("UMI_QCA6390_FIRMWARE_DIR") or os.environ.get("FNOS_OFFLINE") == "1":
        read_wifi_inputs()
    for archive, expected in ((raid_glibc, RAID_GLIBC_DEB_SHA256), (bluez_deb, BLUEZ_SHA256),
                              (regdb_deb, REGDB_SHA256)):
        if archive is not None:
            check_input(archive, expected)
    scripts = Path(__file__).resolve().parent
    return {
        "source": source, "firmware": firmware_sha256, "audio": audio, "modem": modem,
        "raid_glibc": RAID_GLIBC_DEB_SHA256, "raid_dir": RAID_GLIBC_DIR,
        "bluez": BLUEZ_SHA256, "wireless_regdb": REGDB_SHA256, "qca6390": WIFI_COMMIT,
        "tools": tool_versions(["tar", "dpkg-deb", "chroot", "gzip"]),
        "scripts": file_hashes(scripts, ["native_rootfs_base.py", "native_rootfs_firmware.py",
                                         "native_rootfs_paths.py", "native_rootfs_regdb.py", "native_rootfs_wifi.py",
                                         "native_rootfs_startup.py", "native_cache.py",
                                         "../sources/fnos-arm64-uefi-iso.lock"]),
    }


def build_base(directory, source_archive, firmware, firmware_sha256, audio, modem,
               raid_glibc, bluez_deb, regdb_deb):
    tree = directory / "tree"
    tree.mkdir()
    subprocess.run(["tar", "--numeric-owner", "--xattrs", "--xattrs-include=*",
                    "--acls", "--selinux", "--exclude=./dev/*", "--exclude=dev/*",
                    "-xzpf", source_archive, "-C", tree], check=True)
    return prepare_base(tree, firmware, firmware_sha256, audio, modem,
                        raid_glibc, bluez_deb, regdb_deb)


def prepare_base(root, firmware, firmware_sha256, audio, modem, raid_glibc, bluez_deb, regdb_deb):
    modules = inside(root, "lib/modules")
    if modules.is_symlink() or not modules.is_dir():
        raise ValueError("ISO userland is missing its kernel module directory")
    module_versions = sorted(child.name for child in modules.iterdir()
                             if child.is_dir() and not child.is_symlink())
    for child in modules.iterdir():
        remove_path(child)
    for child in inside(root, "boot").iterdir():
        remove_path(child)
    for top in ("vmlinuz", "vmlinuz.old", "initrd.img", "initrd.img.old"):
        remove_path(root / top)
    disabled_hooks = []
    for name in DONOR_HOOKS:
        hook = inside(root, name)
        if hook.is_file() and not hook.is_symlink():
            hook.chmod(stat.S_IMODE(hook.stat().st_mode) & ~0o111)
            disabled_hooks.append(name)
        elif hook.exists() or hook.is_symlink():
            raise ValueError(f"Unexpected kernel hook type: {name}")
    preserve_trial_kernel_headers(root)
    config = inside(root, "etc/initramfs-tools/update-initramfs.conf")
    if config.is_file():
        new, changed = re.subn(r"^update_initramfs=.*$", "update_initramfs=no", config.read_text(), flags=re.M)
        if changed != 1:
            raise ValueError("Donor update-initramfs policy changed")
        replace_file(config, new)
    install_firmware(root, firmware, firmware_sha256, audio, modem)
    wifi = install_wifi(root)
    install_raid_glibc(root, raid_glibc)
    bluez = install_bluez(root, bluez_deb)
    regdb = install_regdb(root, regdb_deb)
    return {"removed_donor_module_versions": module_versions, "disabled_donor_hooks": disabled_hooks,
            "raid_glibc": {"deb": RAID_GLIBC_DEB, "sha256": RAID_GLIBC_DEB_SHA256,
                           "source": f"https://sources.debian.org/src/glibc/{RAID_GLIBC_VERSION}/"},
            "bluez": bluez, "wireless_regdb": regdb, "qca6390_wifi": wifi}
