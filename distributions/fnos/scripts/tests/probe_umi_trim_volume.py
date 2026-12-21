#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Run as root on two empty, disposable Btrfs trimacl mounts in a booted guest."""

import argparse
import os
import re
import subprocess
import tempfile
import traceback
from pathlib import Path


APP_UID = 12341
OTHER_UID = 12342


def require_denied(label, operation):
    try:
        operation()
    except PermissionError:
        print(f"{label}: denied", flush=True)
        return
    raise RuntimeError(f"{label}: unexpectedly allowed")


def run_as(uid, operation):
    pid = os.fork()
    if pid == 0:
        status = 1
        try:
            os.setgroups([])
            os.setgid(uid)
            os.setuid(uid)
            operation()
            status = 0
        except Exception:
            traceback.print_exc()
        finally:
            os._exit(status)
    _, status = os.waitpid(pid, 0)
    if status != 0:
        raise RuntimeError(f"permission probe failed as UID {uid}")


def verify_mount(path):
    if not path.is_mount() or any(path.iterdir()):
        raise ValueError(f"{path} must be an empty, disposable mount")
    with open("/proc/self/mounts", encoding="utf-8") as mounts:
        for line in mounts:
            _, target, fstype, options, *_ = line.split()
            if target == str(path) and fstype == "btrfs" and "trimacl" in options.split(","):
                return
    raise ValueError(f"{path} is not mounted as Btrfs with trimacl")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("volume", type=Path, help="registered /volN mount")
    parser.add_argument("unregistered", type=Path, help="separate mount outside /volN")
    args = parser.parse_args()
    volume, unregistered = args.volume.resolve(), args.unregistered.resolve()
    if os.geteuid() != 0:
        parser.error("this probe requires root in a test guest")
    if not re.fullmatch(r"/vol[1-9][0-9]*", str(volume)):
        parser.error("volume must be a top-level /volN mount")
    if unregistered == Path("/") or re.match(r"/vol[0-9]+(?:/|$)", str(unregistered)):
        parser.error("unregistered mount must be outside /volN and distinct from /")
    verify_mount(volume)
    verify_mount(unregistered)
    if volume.stat().st_dev == unregistered.stat().st_dev:
        parser.error("test mounts must use distinct filesystems")

    # Match the failing installation's permissions. fnOS permits directory
    # traversal on a registered volume while still checking read and write ACLs.
    volume.chmod(0o000)
    unregistered.chmod(0o000)
    with tempfile.TemporaryDirectory(prefix="appcenter-downloads-", dir=volume) as path:
        downloads = Path(path)
        downloads.chmod(0o750)
        package = downloads / "probe-tpk"
        package.mkdir()
        os.chown(package, APP_UID, APP_UID)
        package.chmod(0o644)
        cmd = package / "cmd"
        cmd.mkdir()
        os.chown(cmd, APP_UID, APP_UID)
        cmd.chmod(0o755)
        script = cmd / "install_init"
        script.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        os.chown(script, APP_UID, APP_UID)
        script.chmod(0o700)

        def app_access():
            os.chdir(volume)
            os.chdir(package)
            subprocess.run([str(script)], check=True)
            print("app install_init: executed", flush=True)
            require_denied("list volume", lambda: list(volume.iterdir()))
            require_denied("list downloads", lambda: list(downloads.iterdir()))
            require_denied("write downloads", lambda: (downloads / "unexpected").touch())
            require_denied("unregistered volume traversal", lambda: os.chdir(unregistered))

        def other_access():
            require_denied("other user script read", script.read_bytes)
            require_denied("other user script exec", lambda: subprocess.run([str(script)], check=True))

        run_as(APP_UID, app_access)
        run_as(OTHER_UID, other_access)
    print("UMI_TRIM_VOLUME_PASS", flush=True)


if __name__ == "__main__":
    main()
