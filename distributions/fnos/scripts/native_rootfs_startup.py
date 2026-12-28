# SPDX-License-Identifier: GPL-2.0-only
"""Configure optional services in a freshly extracted fnOS image."""
from pathlib import Path

from native_rootfs_paths import inside


BLUEZ_DROPIN = "etc/systemd/system/bluetooth.service.d/90-umi-compat.conf"
BLUEZ_START = "/usr/libexec/bluetooth/bluetoothd"
BLUEZ_POLICY = f"[Service]\nExecStart=\nExecStart={BLUEZ_START} --noplugin=sap,vcp,mcp,bap\n"


def configure_bluez(root):
    unit = inside(root, "usr/lib/systemd/system/bluetooth.service")
    if [s for s in unit.read_text().splitlines() if s.startswith("ExecStart=")] != [f"ExecStart={BLUEZ_START}"]:
        raise ValueError("Unexpected BlueZ ExecStart")
    config_dir = inside(root, "etc/bluetooth")
    if config_dir.is_symlink() or not config_dir.is_dir():
        raise ValueError("BlueZ configuration directory is missing or unsafe")
    config_dir.chmod(0o555)
    dropin = inside(root, BLUEZ_DROPIN)
    dropin.parent.mkdir(exist_ok=True)
    with dropin.open("x", encoding="ascii") as stream:
        stream.write(BLUEZ_POLICY)
    dropin.chmod(0o644)


def prepare_nfs(root):
    # Missing state follows nsm_get_state's first-boot path. Preserve real state.
    state = inside(root, "var/lib/nfs/state")
    if state.is_symlink() or (state.exists() and not state.is_file()):
        raise ValueError("Unexpected NSM state file")
    if state.exists() and state.stat().st_size == 0:
        state.unlink()
    # Avoid racing share_service stopping an unconfigured server at boot.
    # Keep the service available for explicit starts and configured exports.
    exports = inside(root, "etc/exports")
    if (not exports.is_file() or any(line.partition("#")[0].strip() for line in exports.read_text().splitlines())
            or any(inside(root, "etc/exports.d").glob("*.exports"))):
        return
    want = inside(root, "etc/systemd/system/multi-user.target.wants") / "nfs-server.service"
    if not want.is_symlink() or want.readlink() != Path("/lib/systemd/system/nfs-server.service"):
        raise ValueError("Unexpected donor NFS server enablement")
    want.unlink()
