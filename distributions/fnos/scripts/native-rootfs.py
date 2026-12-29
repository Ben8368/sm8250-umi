#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Configure a pinned, extracted fnOS staging tree and check a built image."""
import argparse
import json
from pathlib import Path
import re
import stat
import subprocess
import tarfile

from base_image import digest
from native_cache import cached_tree, clone_tree
from native_rootfs_audit import verify
from native_rootfs_base import base_inputs, build_base
from native_rootfs_firmware import install_audio_ucm, install_modem
from native_rootfs_network import check_tree as check_network_tree
from native_rootfs_paths import inside, replace_file
from native_rootfs_policy import (
    BLUETOOTH_ADDRESS_FILE, CONSOLE_FILES, DONOR_RESIZE_GUARD, EARLY_API_MOUNTPOINTS, FSTAB,
    LEGACY_USB_GETTY_RULE, NATIVE_MASKS, NATIVE_SUPPORT_FILES, NATIVE_WANTS, OTA_TOOL, PSTORE_LINK,
    PSTORE_UNIT, RECORDER_UNIT, ROOT_GROW_UNIT, STAGING_MODES, USB_ACM_RULE, USB_ACM_UNIT,
    USB_GETTY_MASK, locked_iso_rootfs_source,
)
from native_rootfs_qcom_va import install_qcom_va
from native_rootfs_services import (
    DONOR_GETTY, DONOR_MODULE_REQUESTS, WSD_DAEMON, apply_native_service_policy,
    fix_donor_boot_services, remove_donor_module_requests,
)
from native_rootfs_startup import BLUEZ_DROPIN


def ensure_early_api_mountpoints(root):
    for name in EARLY_API_MOUNTPOINTS:
        path = inside(root, name)
        if path.is_symlink() or (path.exists() and not path.is_dir()):
            raise ValueError(f"Invalid early API filesystem mountpoint: /{name}")
        path.mkdir(mode=0o555, exist_ok=True)
        path.chmod(0o555)


def verify_iso_rootfs_archive(archive):
    archive = Path(archive)
    if archive.is_symlink() or not archive.is_file():
        raise ValueError("provide the regular fnOS ISO trimfs.tgz archive")
    source = locked_iso_rootfs_source()
    expected_sha256 = source["trimfs_sha256"]
    expected_bytes = source["trimfs_bytes"]
    if archive.stat().st_size != expected_bytes or digest(archive, "sha256") != expected_sha256:
        raise ValueError("trimfs.tgz does not match the locked fnOS UEFI ISO userland")
    return source


def installed_donor_kernel_packages(root):
    status = inside(root, "var/lib/dpkg/status")
    if status.is_symlink() or not status.is_file():
        raise ValueError("ISO userland is missing its dpkg package database")
    packages = set()
    for stanza in status.read_text(encoding="utf-8").split("\n\n"):
        fields = dict(line.split(": ", 1) for line in stanza.splitlines() if ": " in line)
        name = fields.get("Package", "")
        if (fields.get("Status") == "install ok installed" and
                name.startswith(("linux-image-", "linux-headers-", "linux-modules-"))):
            packages.add(name)
    if not packages:
        raise ValueError("ISO userland has no installed Linux kernel packages to hold")
    return sorted(packages)


def prepare(root, source_archive, firmware, firmware_sha256, uuid, raid_glibc=None,
            bluez_deb=None, audio=False, modem_bin=None, regdb_deb=None, qcom_va_dir=None):
    userland_source = verify_iso_rootfs_archive(source_archive)

    def populate(directory):
        record = build_base(directory, source_archive, firmware, firmware_sha256, audio,
                            modem_bin is not None, raid_glibc, bluez_deb, regdb_deb)
        (directory / "base.json").write_text(json.dumps(record))

    inputs = base_inputs(userland_source, firmware, firmware_sha256, audio, modem_bin is not None,
                         raid_glibc, bluez_deb, regdb_deb)
    with cached_tree("rootfs", inputs, populate) as entry:
        record = json.loads((entry / "base.json").read_text())
        clone_tree(entry / "tree", root)
    subprocess.run(["bash", Path(__file__).with_name("apply-files.sh"), root], check=True)
    configure(root, userland_source, record, uuid, audio, modem_bin, qcom_va_dir)


def configure(root, userland_source, record, uuid, audio=False, modem_bin=None, qcom_va_dir=None):
    address = inside(root, BLUETOOTH_ADDRESS_FILE)
    if address.is_symlink() or address.exists():
        raise ValueError("Device-specific Bluetooth address file is present in the staging image")
    fstab = inside(root, "etc/fstab")
    if fstab.is_symlink() or not fstab.is_file():
        raise ValueError("ISO userland is missing a regular /etc/fstab")
    original = fstab.read_text()
    mounts = [line.split() for line in original.splitlines() if line.strip() and not line.lstrip().startswith("#")]
    if not any(len(entry) >= 3 and entry[1] == "/" for entry in mounts):
        raise ValueError("ISO userland fstab has no root filesystem entry")
    ensure_early_api_mountpoints(root)
    mode_changes = {}
    for relative, mode in STAGING_MODES.items():
        path = inside(root, relative.lstrip("/"))
        if path.is_dir() and not path.is_symlink():
            original_mode = stat.S_IMODE(path.stat().st_mode)
            if original_mode != mode:
                path.chmod(mode)
                mode_changes[relative] = [oct(original_mode), oct(mode)]
    replace_file(fstab, FSTAB.format(uuid=uuid))
    system = inside(root, "etc/systemd/system")
    for unit in NATIVE_MASKS:
        path = system / unit
        if path.exists() or path.is_symlink():
            if unit == "docker.socket":
                raise ValueError("Unexpected local Docker socket override")
            path.unlink()
        path.symlink_to("/dev/null")
    fix_donor_boot_services(root, system)
    apply_native_service_policy(root)
    remove_donor_module_requests(root)
    for name, mode in (CONSOLE_FILES | NATIVE_SUPPORT_FILES).items():
        path = inside(root, name)
        if not path.is_file() or path.is_symlink():
            raise ValueError(f"Umi board file is missing from the board overlay: {name}")
        path.chmod(mode)
    ota_tool = inside(root, Path(OTA_TOOL).parent) / "umi-ota"
    replace_file(ota_tool, Path(__file__).with_name("umi-ota.py").read_text(encoding="utf-8"))
    ota_tool.chmod(0o755)
    for name in ("usr/sbin/dnsmasq", "usr/sbin/NetworkManager", "usr/bin/nmcli",
                 "usr/bin/docker", "usr/bin/dockerd", "usr/bin/docker-proxy",
                 "usr/bin/python3.11"):
        dependency = inside(root, name)
        if not dependency.is_file() or not dependency.stat().st_mode & 0o111:
            raise ValueError(f"Missing native executable: {name}")
    # The board overlay's enrolment getty is for the legacy Debian image only.
    # Drop its udev trigger and mask only this tty, not other consoles.
    rule = Path(LEGACY_USB_GETTY_RULE)
    (inside(root, rule.parent) / rule.name).unlink(missing_ok=True)
    getty_path = Path(USB_GETTY_MASK)
    getty = inside(root, getty_path.parent) / getty_path.name
    if getty.is_symlink() and getty.readlink() == Path("/dev/null"):
        pass
    elif getty.exists() or getty.is_symlink():
        raise ValueError("Unexpected pre-existing Umi USB getty instance")
    else:
        getty.symlink_to("/dev/null")
    pstore_link = inside(root, PSTORE_LINK.parent) / PSTORE_LINK.name
    if not pstore_link.is_symlink() or pstore_link.readlink() != Path(PSTORE_UNIT):
        raise ValueError("The pinned donor must enable systemd-pstore")
    wants = inside(root, NATIVE_WANTS)
    wants.mkdir(exist_ok=True)
    # The USB gadget is activated by udev when the controller enters device mode.
    for unit in (USB_ACM_UNIT, ROOT_GROW_UNIT, RECORDER_UNIT):
        link = wants / unit
        if link.exists() or link.is_symlink():
            raise ValueError(f"Unexpected pre-existing Umi enablement: {unit}")
    for unit in (ROOT_GROW_UNIT, RECORDER_UNIT):
        (wants / unit).symlink_to(f"/usr/lib/systemd/system/{unit}")
    # Pin out donor kernel packages without rewriting dpkg's installed metadata.
    held = installed_donor_kernel_packages(root)
    preferences = inside(root, "etc/apt/preferences.d")
    preferences.mkdir(exist_ok=True)
    replace_file(preferences / "99-umi-no-donor-kernel", f"Package: {' '.join(held)}\nPin: version *\nPin-Priority: -1\n")
    for name in ("usr/bin/openssl", "usr/bin/python3", "usr/bin/findmnt", "usr/bin/btrfs", "usr/sbin/blockdev"):
        path = inside(root, name)
        if not path.is_file() or not path.stat().st_mode & 0o111:
            raise ValueError(f"Missing executable Umi userspace dependency: {name}")
    check_network_tree(root)
    if modem_bin is not None:
        install_modem(root, modem_bin)
    if audio:
        install_audio_ucm(root)
    qcom_va = install_qcom_va(root, qcom_va_dir) if qcom_va_dir else None
    policy = {"root_uuid": uuid, "userland_source": userland_source,
              **record,
              "original_fstab": original, "corrected_modes": mode_changes,
              "disabled_donor_module_requests": DONOR_MODULE_REQUESTS,
              "masked_units": (*NATIVE_MASKS, DONOR_GETTY),
              "donor_wsdd2_exec": f"/{WSD_DAEMON} -4", "apt_pinned_packages": held,
              "qcom_va": qcom_va,
              "ota": "native OTA kernel activation is unverified; review the Umi OTA acceptance record"}
    replace_file(inside(root, "etc/umi-build") / "rootfs-policy.json", json.dumps(policy, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    source = commands.add_parser("verify-source")
    source.add_argument("archive", type=Path)
    stage = commands.add_parser("prepare")
    for name in ("root", "source_archive", "firmware"):
        stage.add_argument(name, type=Path)
    stage.add_argument("firmware_sha256")
    stage.add_argument("uuid")
    stage.add_argument("--raid-glibc", type=Path, help="use a cached copy of the pinned Debian ARM64 archive")
    stage.add_argument("--bluez-deb", type=Path, help="use a cached copy of the pinned BlueZ ARM64 archive")
    stage.add_argument("--regdb-deb", type=Path, help="use a cached copy of the pinned wireless-regdb archive")
    stage.add_argument("--qcom-va-dir", type=Path, help="install a locally built qcom-va-driver")
    stage.add_argument("--audio", action="store_true", help="install ALSA UCM for the local Umi audio profile")
    stage.add_argument("--modem-bin", type=Path, help="install the LTE userspace from a local ARM64 build")
    check = commands.add_parser("verify")
    check.add_argument("image", type=Path)
    check.add_argument("kernel", type=Path)
    check.add_argument("uuid")
    args = parser.parse_args()
    if args.command != "verify-source" and not re.fullmatch(
            r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", args.uuid):
        parser.error("expected a lowercase UUID")
    try:
        if args.command == "verify-source":
            print(json.dumps(verify_iso_rootfs_archive(args.archive), sort_keys=True))
        elif args.command == "prepare":
            root = args.root.resolve()
            if root.exists() or args.root.is_symlink():
                raise ValueError("use a new staging directory")
            prepare(root, args.source_archive, args.firmware, args.firmware_sha256, args.uuid,
                    args.raid_glibc, args.bluez_deb, args.audio, args.modem_bin, args.regdb_deb, args.qcom_va_dir)
        else:
            verify(args.image, args.kernel, args.uuid)
    except (OSError, KeyError, ValueError, RuntimeError, StopIteration, subprocess.CalledProcessError, tarfile.TarError) as error:
        parser.exit(1, f"Native fnOS RootFS: {error}\n")
