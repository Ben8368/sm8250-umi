# SPDX-License-Identifier: GPL-2.0-only
"""Shared fnOS source lock and on-image layout for staging and verification."""
import tomllib
from pathlib import Path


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
