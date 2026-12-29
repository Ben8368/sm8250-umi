# SPDX-License-Identifier: GPL-2.0-only
"""Audit a completed native fnOS image through read-only guestfs mounts."""
import hashlib
import json
from pathlib import Path
import re
import subprocess
import tarfile
import tempfile

from base_image import digest, mounted, open_disk, inventory
from native_rootfs_base import BLUEZ_FILES, BLUEZ_SHA256, BLUEZ_VERSION, DONOR_HOOKS, RAID_GLIBC_FILES
from native_rootfs_btrfs import verify_layout
from native_rootfs_ffmpeg import verify_ffmpeg
from native_rootfs_firmware import (
    AUDIO_UCM_FILES, REQUIRED_FIRMWARE, UMI_ADSP, UMI_MODEM_EXES, UMI_MODEM_LIBEXEC,
    UMI_MODEM_LICENSES, UMI_MODEM_UNITS, ZAP_RUNTIME, ZAP_UMI, check_modem_firmware,
)
from native_rootfs_network import verify_image as verify_network_image
from native_rootfs_policy import (
    BLUETOOTH_ADDRESS_FILE, CONSOLE_FILES, DONOR_RESIZE_GUARD, EARLY_API_MOUNTPOINTS, FSTAB,
    LEGACY_USB_GETTY_RULE, NATIVE_MASKS, NATIVE_SUPPORT_FILES, NATIVE_WANTS, OTA_TOOL, PSTORE_LINK,
    PSTORE_UNIT, RECORDER_UNIT, ROOT_GROW_UNIT, STAGING_MODES, USB_ACM_UNIT, USB_GETTY_MASK,
    locked_iso_rootfs_source,
)
from native_rootfs_qcom_va import iris_enabled, verify_qcom_va
from native_rootfs_regdb import FILES as REGDB_FILES
from native_rootfs_rpc import WEB_DAV_RPC_READY_SERVICE, WEB_DAV_RPC_READY_UNIT
from native_rootfs_services import (
    DOCKER_SOCKET_ENABLEMENT, DONOR_GETTY, DONOR_GETTY_WANT, DONOR_MODULE_REQUESTS, EXIM_LOG_POLICY,
    EXIM_TMPFILES, FILE_MONITOR_DBUS, FILE_MONITOR_POLICY, NATIVE_SERVICE_POLICY, WSD_CONFIG,
    WSD_DAEMON, WSD_DROPIN, WEB_DAV_AUTOSTART, service_dropin,
)
from native_rootfs_startup import BLUEZ_DROPIN, BLUEZ_POLICY
from native_rootfs_webdav import WEB_DAV_CONFIG
from native_rootfs_wifi import verify_wifi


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
