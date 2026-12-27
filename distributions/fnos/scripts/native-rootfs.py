#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Configure a pinned, extracted fnOS staging tree and check a built image."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import stat
import subprocess
import tarfile
import tempfile
import tomllib

from base_image import digest, mounted, open_disk, inventory
from native_cache import cached_tree, clone_tree
from native_rootfs_base import (
    BLUEZ_FILES, BLUEZ_SHA256, BLUEZ_VERSION, DONOR_HOOKS, RAID_GLIBC_FILES,
    base_inputs, build_base,
)
from native_rootfs_btrfs import verify_layout
from native_rootfs_rpc import WEB_DAV_RPC_READY_SERVICE, WEB_DAV_RPC_READY_UNIT
from native_rootfs_ffmpeg import verify_ffmpeg
from native_rootfs_network import check_tree as check_network_tree, verify_image as verify_network_image
from native_rootfs_firmware import (
    AUDIO_UCM_FILES, REQUIRED_FIRMWARE, UMI_ADSP, UMI_MODEM_EXES,
    UMI_MODEM_LIBEXEC, UMI_MODEM_LICENSES, UMI_MODEM_UNITS, ZAP_RUNTIME, ZAP_UMI,
    check_modem_firmware, install_audio_ucm, install_modem,
)
from native_rootfs_paths import inside, replace_file
from native_rootfs_regdb import FILES as REGDB_FILES
from native_rootfs_wifi import verify_wifi
from native_rootfs_qcom_va import install_qcom_va, iris_enabled, verify_qcom_va
from native_rootfs_startup import BLUEZ_DROPIN, BLUEZ_POLICY
from native_rootfs_services import (
    DOCKER_SOCKET_ENABLEMENT, DONOR_GETTY, DONOR_GETTY_WANT, DONOR_MODULE_REQUESTS,
    EXIM_LOG_POLICY, EXIM_TMPFILES,
    FILE_MONITOR_DBUS, FILE_MONITOR_POLICY,
    NATIVE_SERVICE_POLICY, WSD_CONFIG, WSD_DAEMON, WSD_DROPIN,
    WEB_DAV_AUTOSTART,
    apply_native_service_policy, fix_donor_boot_services, remove_donor_module_requests, service_dropin,
)
from native_rootfs_webdav import WEB_DAV_CONFIG


FSTAB = "UUID={uuid} / btrfs defaults,noatime,compress=zstd:1,subvolid=5 0 0\ntmpfs /tmp tmpfs defaults,nosuid 0 0\n"
NATIVE_MASKS = ("apt-daily.timer", "apt-daily-upgrade.timer", "apt-daily-upgrade.service",
                "resize-rootfs.service", "docker.socket")
USB_ACM_UNIT = "umi-usb-acm.service"
USB_ACM_RULE = "etc/udev/rules.d/86-umi-usb-acm.rules"
ROOT_GROW_UNIT = "umi-grow-rootfs.service"
RECORDER_UNIT = "umi-charge-recorder.service"
ISO_ROOTFS_LOCK = Path(__file__).resolve().parents[1] / "sources/fnos-arm64-uefi-iso.lock"
DONOR_RESIZE_GUARD = "etc/systemd/system/resize-rootfs.service.d/90-umi-layout.conf"
NATIVE_WANTS = "etc/systemd/system/multi-user.target.wants"
USB_GETTY_MASK = "etc/systemd/system/serial-getty@ttyGS0.service"
LEGACY_USB_GETTY_RULE = "etc/udev/rules.d/99-umi-serial.rules"
CONSOLE_FILES = {
    f"usr/lib/systemd/system/{USB_ACM_UNIT}": 0o644,
    USB_ACM_RULE: 0o644,
    "usr/local/sbin/umi-usb-acm": 0o755,
    "usr/local/sbin/umi-usb-network": 0o755,
    "usr/local/sbin/umi-usb-bootlog": 0o755,
    "usr/lib/systemd/system/umi-usb-network.service": 0o644,
    "usr/lib/systemd/system/umi-usb-bootlog.service": 0o644,
    "etc/NetworkManager/conf.d/90-umi-usb-setup.conf": 0o644,
    "etc/NetworkManager/system-connections/umi-usb-setup.nmconnection": 0o600,
    "etc/udev/rules.d/80-umi-csot-backlight.rules": 0o644,
    "etc/systemd/network/10-umi-usb-setup.link": 0o644,
    "usr/local/sbin/umi-serial-console": 0o755,
    "usr/local/sbin/umi-power": 0o755,
    "etc/systemd/system/serial-getty@ttyGS0.service.d/50-umi-console.conf": 0o644,
    "etc/systemd/journald.conf.d/90-umi-boot-log.conf": 0o644,
    "etc/systemd/pstore.conf.d/90-umi-boot-log.conf": 0o644,
}
NATIVE_SUPPORT_FILES = {
    DONOR_RESIZE_GUARD: 0o644,
    "etc/systemd/system.conf.d/90-umi-watchdog.conf": 0o644,
    "etc/systemd/system/umi-restore-clock.service": 0o644,
    "etc/systemd/system/umi-save-clock.service": 0o644,
    "etc/systemd/system/systemd-journald.service.d/90-umi-clock-restore.conf": 0o644,
    "etc/NetworkManager/dispatcher.d/90-umi-usb-network": 0o755,
    "etc/kernel/postinst.d/zz-umi-uboot-slot": 0o755,
    "etc/network/interfaces": 0o644,
    "etc/tmpfiles.d/10-umi-networkmanager-resolv.conf": 0o644,
    "usr/local/sbin/umi-restore-clock": 0o755,
    "usr/local/sbin/umi-save-clock": 0o755,
    "etc/modprobe.d/80-umi-wifi.conf": 0o644,
    "etc/modules-load.d/90-umi-netfilter-cttimeout.conf": 0o644,
    "etc/modules-load.d/91-umi-nfs-blocklayout.conf": 0o644,
    "usr/local/libexec/umi-reconcile-module-loads": 0o755,
    f"usr/lib/systemd/system/{ROOT_GROW_UNIT}": 0o644,
    f"usr/lib/systemd/system/{RECORDER_UNIT}": 0o644,
    "usr/local/libexec/umi-charge-recorder": 0o755,
    "usr/local/libexec/umi-grow-rootfs": 0o755,
    "etc/systemd/system/pwm-fancontrol.service.d/90-umi-board-config.conf": 0o644,
    "usr/local/libexec/umi-nfs-stop": 0o755,
    "usr/local/libexec/umi-webdav-transports": 0o755,
    "etc/udev/rules.d/85-umi-bluetooth-address.rules": 0o644,
    "usr/local/libexec/umi-bluetooth-address": 0o755,
    "usr/lib/systemd/system/umi-bluetooth-address@.service": 0o644,
    "etc/udev/rules.d/90-umi-ufs-protect.rules": 0o644,
    "usr/local/libexec/umi-share-tls": 0o755,
    "usr/lib/systemd/system/umi-share-tls.service": 0o644,
    "usr/lib/systemd/system/umi-ssh-hostkeys.service": 0o644,
}
PSTORE_LINK = Path("etc/systemd/system/sysinit.target.wants/systemd-pstore.service")
PSTORE_UNIT = "/lib/systemd/system/systemd-pstore.service"
OTA_TOOL = "usr/local/sbin/umi-ota"
STAGING_MODES = {"/": 0o755, "/etc": 0o755, "/usr": 0o755, "/root": 0o700}
EARLY_API_MOUNTPOINTS = ("proc", "sys")

BLUETOOTH_ADDRESS_FILE = "etc/umi-bluetooth-address"
def ensure_early_api_mountpoints(root):
    for name in EARLY_API_MOUNTPOINTS:
        path = inside(root, name)
        if path.is_symlink() or (path.exists() and not path.is_dir()):
            raise ValueError(f"Invalid early API filesystem mountpoint: /{name}")
        path.mkdir(mode=0o555, exist_ok=True)
        path.chmod(0o555)

def locked_iso_rootfs_source():
    with ISO_ROOTFS_LOCK.open("rb") as stream:
        source = tomllib.load(stream)["source"]
    return {
        "kind": "fnos-uefi-iso-trimfs",
        "vendor": source["vendor"],
        "architecture": source["architecture"],
        "version": source["version"],
        "iso_artifact": source["artifact"],
        "iso_bytes": source["bytes"],
        "iso_sha256": source["sha256"],
        "trimfs_archive": source["trimfs_archive"],
        "trimfs_bytes": source["trimfs_bytes"],
        "trimfs_sha256": source["trimfs_sha256"],
    }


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


def verify(image, kernel, uuid):
    release = (kernel / "include/config/kernel.release").read_text().strip()
    local_build = kernel / "local-build.json"
    profile = json.loads(local_build.read_text())["profile"] if local_build.is_file() else None
    modem = profile == "csot-touch-audio-lte"
    audio = modem or profile in {"csot-audio", "csot-touch-audio"}
    with tempfile.TemporaryDirectory(prefix="umi-module-audit-") as scratch:
        archive_path = Path(scratch) / "modules.tar"
        root = Path(scratch) / "modules"
        with open_disk(image) as (guest, _):
            disk, = guest.list_devices()
            part = {"filesystem": "btrfs", "device": disk}
            if guest.blkid(disk).get("UUID") != uuid:
                raise ValueError("RootFS filesystem UUID mismatch")
            with mounted(guest, part):
                verify_network_image(guest)
                verify_ffmpeg(guest)
                verify_layout(guest)
                for name in EARLY_API_MOUNTPOINTS:
                    path = f"/{name}"
                    if guest.is_symlink(path) or not guest.is_dir(path):
                        raise ValueError(f"Missing early API filesystem mountpoint: {path}")
                address = f"/{BLUETOOTH_ADDRESS_FILE}"
                if guest.is_symlink(address) or guest.exists(address):
                    raise ValueError("Device-specific Bluetooth address file is present in the output image")
                policy = json.loads(guest.cat("/etc/umi-build/rootfs-policy.json"))
                if policy.get("root_uuid") != uuid:
                    raise ValueError("RootFS policy UUID does not match the image")
                if policy.get("userland_source") != locked_iso_rootfs_source():
                    raise ValueError("RootFS userland source does not match the locked fnOS UEFI ISO")
                bluez = policy.get("bluez", {})
                verify_qcom_va(guest, policy.get("qcom_va"), iris_enabled(kernel))
                for name, expected in REGDB_FILES.values():
                    path = f"/{name}"
                    if guest.is_symlink(path) or guest.checksum("sha256", path) != expected:
                        raise ValueError(f"On-image wireless regulatory database mismatch: {name}")
                hashes = bluez.get("files", {})
                if (bluez.get("sha256") != BLUEZ_SHA256 or bluez.get("version") != BLUEZ_VERSION
                        or hashes.keys() != set(BLUEZ_FILES) or any(
                            guest.is_symlink(f"/{name}") or guest.checksum("sha256", f"/{name}") != sha
                            for name, sha in hashes.items())):
                    raise ValueError("BlueZ runtime or copyright bytes mismatch")
                if guest.readlink("/etc/systemd/system/bluetooth.target.wants/bluetooth.service") not in {
                    "/lib/systemd/system/bluetooth.service", "/usr/lib/systemd/system/bluetooth.service"
                }:
                    raise ValueError("BlueZ service not enabled")
                firmware = json.loads(guest.cat("/etc/umi-build/firmware.json"))["files"]
                if not REQUIRED_FIRMWARE <= firmware.keys():
                    raise ValueError("Incomplete on-image firmware manifest")
                if modem:
                    check_modem_firmware(firmware.keys())
                    hashes = json.loads(guest.cat("/etc/umi-build/modem.json"))
                    expected_paths = {f"{UMI_MODEM_LIBEXEC}/{name}" for name in UMI_MODEM_EXES} | {
                        f"usr/lib/systemd/system/{unit}" for unit in UMI_MODEM_UNITS
                    } | set(UMI_MODEM_LICENSES.values())
                    if hashes.keys() != expected_paths or any(
                            guest.is_symlink(f"/{name}") or guest.checksum("sha256", f"/{name}") != sha
                            for name, sha in hashes.items()):
                        raise ValueError("Umi LTE runtime bytes mismatch")
                    print("Verified Umi LTE runtime configuration and binaries")
                if audio:
                    if UMI_ADSP not in firmware:
                        raise ValueError("Missing on-image stock Umi ADSP firmware")
                    ucm_dir = Path(__file__).resolve().parents[3] / "devices/xiaomi/umi/userspace/audio"
                    for filename, name in AUDIO_UCM_FILES.items():
                        expected = hashlib.sha256((ucm_dir / filename).read_text().encode("utf-8")).hexdigest()
                        if guest.is_symlink(f"/{name}") or guest.checksum("sha256", f"/{name}") != expected:
                            raise ValueError(f"On-image audio configuration mismatch: {name}")
                    print("Verified Umi ALSA UCM configuration")
                for name, sha256 in sorted(firmware.items()):
                    path = f"/usr/lib/firmware/{name}"
                    if guest.is_symlink(path) or guest.checksum("sha256", path) != sha256:
                        raise ValueError(f"On-image firmware bytes mismatch: {name}")
                    print(f"{sha256}  {path}")
                info, _, _, modules = inventory(guest)
                if (modules != [release] or guest.ls("/lib/modules") != [release] or guest.ls("/boot")
                        or info["fstab"] != FSTAB.format(uuid=uuid)):
                    raise ValueError("Wrong RootFS modules, fstab or stale boot files")
                for path in DONOR_MODULE_REQUESTS:
                    if any(line.strip() and not line.lstrip().startswith("#")
                           for line in guest.cat(f"/{path}").splitlines()):
                        raise ValueError(f"Unresolved donor module load requests: {path}")
                for path, mode in STAGING_MODES.items():
                    if (guest.statns(path)["st_mode"] & 0o7777) != mode:
                        raise ValueError(f"RootFS directory mode mismatch: {path}")
                for name in DONOR_HOOKS:
                    if guest.is_file(f"/{name}") and (guest.statns(f"/{name}")["st_mode"] & 0o111):
                        raise ValueError(f"Incompatible donor boot hook is still executable: {name}")
                for unit in (*NATIVE_MASKS, DONOR_GETTY):
                    if guest.readlink(f"/etc/systemd/system/{unit}") != "/dev/null":
                        raise ValueError(f"Update mask lost: {unit}")
                if "ConditionPathExists=!/etc/umi-build/rootfs-policy.json" not in guest.cat(
                        f"/{DONOR_RESIZE_GUARD}").splitlines():
                    raise ValueError("Umi resize policy is missing its native layout guard")
                usb_want = f"/{NATIVE_WANTS}/{USB_ACM_UNIT}"
                if guest.is_symlink(usb_want) or guest.exists(usb_want):
                    raise ValueError("Umi USB gadget must be started by the UDC event")
                webdav_want = f"/{WEB_DAV_AUTOSTART}"
                if guest.is_symlink(webdav_want) or guest.exists(webdav_want):
                    raise ValueError("fnOS share_service must control WebDAV activation")
                ready_unit = f"/etc/systemd/system/{WEB_DAV_RPC_READY_UNIT}"
                if not guest.is_file(ready_unit) or guest.cat(ready_unit) != WEB_DAV_RPC_READY_SERVICE:
                    raise ValueError("WebDAV TrimRPC readiness gate is missing or changed")
                webdav_config = f"/{WEB_DAV_CONFIG}"
                if (guest.is_symlink(webdav_config) or not guest.is_file(webdav_config)
                        or not guest.statns(webdav_config)["st_mode"] & 0o200):
                    raise ValueError("WebDAV global configuration is missing or not writable")
                for unit in (ROOT_GROW_UNIT, RECORDER_UNIT):
                    if guest.readlink(f"/{NATIVE_WANTS}/{unit}") != f"/usr/lib/systemd/system/{unit}":
                        raise ValueError(f"Umi service is not enabled: {unit}")
                if guest.readlink(f"/{PSTORE_LINK}") != PSTORE_UNIT or not guest.is_file(PSTORE_UNIT):
                    raise ValueError("systemd-pstore service is not enabled")
                if (guest.readlink(f"/{USB_GETTY_MASK}") != "/dev/null"
                        or guest.exists(f"/{LEGACY_USB_GETTY_RULE}")
                        or not guest.is_file("/usr/sbin/dnsmasq")
                        or not guest.statns("/usr/sbin/dnsmasq")["st_mode"] & 0o111):
                    raise ValueError("Umi read-only USB setup or DHCP dependency is missing")
                if (guest.is_symlink(f"/{DONOR_GETTY_WANT}") or guest.exists(f"/{DONOR_GETTY_WANT}")
                        or guest.cat(f"/{WSD_DROPIN}") != WSD_CONFIG or not guest.is_file(f"/{WSD_DAEMON}")
                        or not guest.statns(f"/{WSD_DAEMON}")["st_mode"] & 0o111):
                    raise ValueError("Donor getty or wsdd2 correction was not preserved")
                if guest.cat(f"/{BLUEZ_DROPIN}") != BLUEZ_POLICY:
                    raise ValueError("BlueZ plugin policy missing")
                for path, (_, contents) in NATIVE_SERVICE_POLICY.items():
                    dropin = f"/{service_dropin(path)}"
                    if (guest.is_symlink(dropin) or guest.cat(dropin) != contents
                            or guest.statns(dropin)["st_mode"] & 0o7777 != 0o644
                            or guest.statns(f"/{path}")["st_mode"] & 0o111):
                        raise ValueError(f"Umi service compatibility policy missing: {path}")
                for binary in ("/usr/bin/docker", "/usr/bin/dockerd",
                               "/usr/bin/docker-proxy", "/usr/bin/python3.11"):
                    if (guest.is_symlink(binary) or not guest.is_file(binary)
                            or not guest.statns(binary)["st_mode"] & 0o111):
                        raise ValueError(f"Missing native executable: {binary}")
                docker_socket_want = f"/{DOCKER_SOCKET_ENABLEMENT}"
                if guest.is_symlink(docker_socket_want) or guest.exists(docker_socket_want):
                    raise ValueError("Docker socket remains enabled before its data root is selected")
                if (guest.is_symlink(f"/{EXIM_TMPFILES}") or guest.cat(f"/{EXIM_TMPFILES}") != EXIM_LOG_POLICY
                        or guest.statns(f"/{EXIM_TMPFILES}")["st_mode"] & 0o7777 != 0o644):
                    raise ValueError("Exim log directory policy was not preserved")
                monitor_policy = f"/{FILE_MONITOR_DBUS}"
                if (guest.is_symlink(monitor_policy) or guest.cat(monitor_policy) != FILE_MONITOR_POLICY
                        or guest.statns(monitor_policy)["st_mode"] & 0o7777 != 0o644):
                    raise ValueError("File monitor D-Bus policy was not preserved")
                for name, mode, sha256 in RAID_GLIBC_FILES.values():
                    path = f"/{name}"
                    if (guest.is_symlink(path) or not guest.is_file(path)
                            or guest.statns(path)["st_mode"] & 0o7777 != mode
                            or guest.checksum("sha256", path) != sha256):
                        raise ValueError(f"RAID456 compatibility runtime mismatch: {name}")
                for name, mode in (CONSOLE_FILES | NATIVE_SUPPORT_FILES | {OTA_TOOL: 0o755}).items():
                    if (guest.is_symlink(f"/{name}") or not guest.is_file(f"/{name}")
                            or (guest.statns(f"/{name}")["st_mode"] & 0o7777) != mode):
                        raise ValueError(f"Umi overlay file missing or wrong mode: {name}")
                policy = json.loads(guest.cat("/etc/umi-build/rootfs-policy.json"))
                if policy.get("root_uuid") != uuid:
                    raise ValueError("RootFS policy UUID does not match the image")
                firmware = json.loads(guest.cat("/etc/umi-build/firmware.json"))
                verify_wifi(guest)
                source = ZAP_UMI if ZAP_UMI in firmware["files"] else ZAP_RUNTIME
                if (firmware.get("zap_source") != source or
                        firmware["files"].get(ZAP_RUNTIME) != firmware["files"].get(source)):
                    raise ValueError("RootFS Adreno ZAP selection mismatch")
                if not REQUIRED_FIRMWARE <= firmware["files"].keys() or any(
                    guest.checksum("sha256", f"/usr/lib/firmware/{name}") != sha
                    for name, sha in firmware["files"].items()
                ):
                    raise ValueError("RootFS firmware mismatch")
                guest.tar_out(f"/lib/modules/{release}", str(archive_path))
        with tarfile.open(archive_path) as archive:
            archive.extractall(root, filter="data")
        count = 0
        for file in root.rglob("*.ko*"):
            if not re.search(r"\.ko(?:\.(?:gz|xz|zst))?$", file.name):
                continue
            magic = subprocess.check_output(["modinfo", "-F", "vermagic", file], text=True).split()
            reference = kernel / "lib/modules" / release / file.relative_to(root)
            if not magic or magic[0] != release or digest(file, "sha256") != digest(reference, "sha256"):
                raise ValueError(f"Module vermagic or bytes mismatch: {file.name}")
            count += 1
        original = [file for file in (kernel / "lib/modules" / release).rglob("*.ko*")
                    if re.search(r"\.ko(?:\.(?:gz|xz|zst))?$", file.name)]
        if not count or count != len(original) or not (root / "modules.dep").is_file():
            raise ValueError("Incomplete RootFS module tree")
        print(f"Verified {count} on-image modules and vermagic for {release}; Btrfs UUID {uuid}, default id 5")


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
