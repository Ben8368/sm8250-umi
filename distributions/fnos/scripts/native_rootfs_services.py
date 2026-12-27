# SPDX-License-Identifier: GPL-2.0-only
"""Service policy for adapting the audited fnOS donor to Umi."""
from pathlib import Path

from native_rootfs_paths import inside, replace_file
from native_rootfs_rpc import (
    AI_MANAGER_RPC_STARTUP, DSMGR_RPC_STARTUP, MULTIPLE_DOWNLOADS_RPC_STARTUP, TRIM_HTTP_CGI_RPC_STARTUP,
    TRIM_SAC_RPC_STARTUP, TRIM_TFA_RPC_STARTUP, WEB_DAV_RPC_STARTUP,
    WEB_DAV_RPC_READY_SERVICE, WEB_DAV_RPC_READY_UNIT,
)
from native_rootfs_startup import prepare_nfs
from native_rootfs_webdav import initialize_webdav_config


DONOR_GETTY = "serial-getty@ttyAMA0.service"
DONOR_GETTY_WANT = Path(f"etc/systemd/system/getty.target.wants/{DONOR_GETTY}")
WSD_UNIT = "etc/systemd/system/wsdd2.service"
WSD_DAEMON = "usr/trim/bin/wsdd2"
WSD_DROPIN = Path(f"{WSD_UNIT}.d/90-umi-donor-path.conf")
WSD_CONFIG = "[Service]\nExecStart=\nExecStart=/usr/trim/bin/wsdd2 -4\n"

RAID_GLIBC_DIR = "usr/lib/umi-raid456-glibc"
DOCKER_SOCKET_ENABLEMENT = Path("etc/systemd/system/sockets.target.wants/docker.socket")
DOCKER_SOCKET_TARGET = Path("/lib/systemd/system/docker.socket")

DONOR_MODULE_REQUESTS = {
    "etc/modules": ("msr", "ftv310_vpu_driver", "ftg340", "ftd330-drm-dc"),
    "etc/modules-load.d/trim-fullconenat-nft.conf": ("nft_fullcone",),
    "etc/modules-load.d/trim-phytium-d3000m-drivers.conf": ("phytium_npu_heap",),
    "etc/modules-load.d/trim-zfs.conf": ("zfs",),
}
SHARE_TLS = "umi-share-tls.service"
SHARE_TLS_REQUIRED = f"[Unit]\nRequires={SHARE_TLS}\nAfter={SHARE_TLS}\n"
WEB_DAV_AUTOSTART = Path("etc/systemd/system/multi-user.target.wants/webdav.service")
WEB_DAV_AUTOSTART_TARGET = Path("/etc/systemd/system/webdav.service")
NATIVE_SERVICE_POLICY = {
    "etc/systemd/system/trim_init.service": (
        "/usr/trim/bin/triminit", "[Unit]\nWants=postgresql@15-main.service\nAfter=postgresql@15-main.service\n"),
    # Type=simple marks RPC clients started before their endpoints register.
    # WebDAV needs all three permission services, not only rpc_broker's socket.
    "etc/systemd/system/webdav.service": ("/usr/trim/bin/webdav", SHARE_TLS_REQUIRED + WEB_DAV_RPC_STARTUP),
    # Keep the TrimRPC gate. Docker's Type=notify start must also complete.
    "etc/systemd/system/dsmgr.service": (
        "/usr/trim/bin/dsmgr", DSMGR_RPC_STARTUP +
        "[Unit]\nAfter=docker.service\nPartOf=docker.service\n"
        "[Service]\nExecCondition=/usr/bin/systemctl is-active --quiet docker.service\n"
        "ExecCondition=/usr/bin/test -S /run/docker.sock\n"),
    "etc/systemd/system/ai_manager.service": (
        "/usr/trim/bin/ai_manager", AI_MANAGER_RPC_STARTUP),
    "etc/systemd/system/trim_sac.service": (
        "/usr/trim/bin/trim_sac", TRIM_SAC_RPC_STARTUP),
    "etc/systemd/system/multiple-downloads.service": (
        "/usr/trim/bin/multiple-downloads", MULTIPLE_DOWNLOADS_RPC_STARTUP),
    "etc/systemd/system/trim_tfa.service": (
        "/usr/trim/bin/trim_tfa", TRIM_TFA_RPC_STARTUP),
    "etc/systemd/system/trim_http_cgi.service": (
        "/usr/trim/bin/trim_http_cgi", TRIM_HTTP_CGI_RPC_STARTUP),
    # With no running containers the vendor invokes `docker stop` without
    # arguments, making an otherwise healthy Docker shutdown fail.
    "etc/systemd/system/docker.service": (
        "/usr/bin/dockerd --log-level=error --tls=false -H unix:///var/run/docker.sock",
        # The data-root preparation exits 1 until the user selects storage.
        # ExecCondition turns that expected state into a clean service skip.
        # dockerd does not need DNS to start; the donor wait script delays boot
        # and emits an error on Umi's intentionally DNS-free USB network.
        "[Unit]\nWants=dsmgr.service\n[Service]\nExecStartPre=\n"
        "ExecStart=\n"
        "ExecStart=/usr/bin/dockerd --log-level=error --tls=false -H unix:///var/run/docker.sock --userland-proxy-path=/usr/bin/docker-proxy\n"
        "ExecCondition=/usr/trim/bin/dockermgr --prepare-docker-config\n"
        # Keep a damaged runtime visible. A missing executable must fail
        # the start without triggering a restart loop.
        "RestartPreventExitStatus=203\n"
        "ExecStop=\n"
        "ExecStop=/bin/sh -ec 'ids=$$(/usr/bin/docker ps --quiet); "
        "[ -z \"$$ids\" ] || exec /usr/bin/docker stop --time 3 $$ids'\n"),
    # The ISO rootfs has no SSH host keys. Generate them on first start so
    # sshd's own ExecStartPre check runs only after device-local keys exist.
    "usr/lib/systemd/system/ssh.service": (
        "/usr/sbin/sshd -D $SSHD_OPTS",
        "[Unit]\nRequires=umi-ssh-hostkeys.service\nAfter=umi-ssh-hostkeys.service\n"),
    # Keep the daemon as the main PID so that Type=notify can accept READY=1.
    "etc/systemd/system/nmbd.service": (
        "/usr/sbin/nmbd -D $NMBDOPTIONS", "[Service]\nExecStart=\n"
        "ExecStart=/usr/sbin/nmbd --foreground --no-process-group $NMBDOPTIONS\n"),
    "etc/systemd/system/smbftpd.service": (
        "/usr/trim/bin/smbftpd -D", SHARE_TLS_REQUIRED + "[Service]\nType=forking\nPIDFile=/run/smbftpd.pid\n"),
    "etc/systemd/system/share_service.service": (
        "/usr/trim/bin/share_service", f"[Unit]\nWants={SHARE_TLS} {WEB_DAV_RPC_READY_UNIT}\nAfter={SHARE_TLS}\n"),
    "etc/systemd/system/led-set.service": (
        "/usr/trim/bin/system_setled.sh", "[Unit]\nConditionPathExists=/boot/board.json\n"),
    "etc/systemd/system/set_gpio-init.service": (
        "/usr/trim/bin/system_setgpio.sh", "[Unit]\nConditionPathExists=/boot/board.json\n"),
    "usr/lib/systemd/system/nut-server.service": (
        "/sbin/upsd -F", "[Service]\n"
        "ExecCondition=/bin/sh -c 'case \"$${MODE:-none}\" in standalone|netserver) exit 0;; *) exit 1;; esac'\n"
        "ExecCondition=/usr/bin/grep -Eq '^[[:space:]]*[[][^]]+[]]' /etc/nut/ups.conf\n"),
    "usr/lib/systemd/system/nut-monitor.service": (
        "/sbin/upsmon -F", "[Service]\n"
        "ExecCondition=/bin/sh -c 'case \"$${MODE:-none}\" in standalone|netserver|netclient) exit 0;; *) exit 1;; esac'\n"
        "ExecCondition=/usr/bin/grep -Eiq '^[[:space:]]*MONITOR[[:space:]]+' /etc/nut/upsmon.conf\n"),
    "usr/lib/systemd/system/nut-driver-enumerator.service": (
        "/usr/libexec/nut-driver-enumerator.sh", "[Service]\n"
        "ExecCondition=/bin/sh -c 'case \"$${MODE:-none}\" in standalone|netserver) exit 0;; *) exit 1;; esac'\n"
        "ExecCondition=/usr/bin/grep -Eq '^[[:space:]]*[[][^]]+[]]' /etc/nut/ups.conf\n"),
    # The donor starts this tracker with nfs-server but leaves it running
    # after rpc.nfsd closes the pipe. Propagate stop/restart and bound the
    # transient burst between the server stopping and the tracker exiting.
    "usr/lib/systemd/system/nfsdcld.service": (
        "/usr/sbin/nfsdcld", "[Unit]\nPartOf=nfs-server.service\n"
        "[Service]\nLogRateLimitIntervalSec=15s\nLogRateLimitBurst=200\n"),
    # Stop the client tracker before rpc.nfsd closes its pipe. The reverse
    # order produces a burst of broken-pipe errors during normal shutdown.
    "usr/lib/systemd/system/nfs-server.service": (
        "/usr/sbin/rpc.nfsd", "[Service]\nExecStop=\nExecStop=/usr/local/libexec/umi-nfs-stop\n"),
    # No supported SMART devices is normal on the internal UFS. Leave the
    # scan and actionable errors enabled, including those on external disks.
    "usr/lib/systemd/system/smartmontools.service": (
        "/usr/sbin/smartd -n $smartd_opts", "[Service]\nType=exec\nExecStart=\nExecStart=/usr/sbin/smartd -n -q errors,nodev0 $smartd_opts\n"),
    "etc/systemd/system/trim_trashbind.service": (
        "/usr/trim/bin/trashbind", "[Unit]\nConditionPathIsMountPoint=/fs\n"),
    # Do not substitute another libupnp SONAME or the system libc. The
    # loader checks the real ABI before these optional vendor programs run.
    "etc/systemd/system/upnp.service": (
        "/usr/trim/bin/upnp_service", "[Service]\nExecCondition=/lib/ld-linux-aarch64.so.1 --list /usr/trim/bin/upnp_service\n"),
    # The pinned donor's RAID456 helper imports __isoc23_strtoul@GLIBC_2.38.
    # Use the matching isolated loader only for this process.
    "etc/systemd/system/trim_raid_check.service": (
        "/usr/trim/bin/check_raid456_resync_status",
        "[Unit]\nConditionPathExistsGlob=/sys/block/md*/md/level\n"
        "[Service]\nExecCondition=/bin/sh -c 'grep -qsEx \"raid[456]\" /sys/block/md*/md/level'\n"
        "ExecStart=\n"
        f"ExecStart=/{RAID_GLIBC_DIR}/ld-linux-aarch64.so.1 --inhibit-cache "
        f"--library-path /{RAID_GLIBC_DIR} /usr/trim/bin/check_raid456_resync_status\n"),
}
FILE_MONITOR_UNIT = "etc/systemd/system/trim_file_monitor.service"
FILE_MONITOR_DBUS = "etc/dbus-1/system.d/90-umi-trim-file-monitor.conf"
# Only permit the donor's root service to own its exact name. Do not grant
# permission to call the service or override the system bus' default policy.
FILE_MONITOR_POLICY = (
    '<!DOCTYPE busconfig PUBLIC "-//freedesktop//DTD D-Bus Bus Configuration 1.0//EN" '
    '"http://www.freedesktop.org/standards/dbus/1.0/busconfig.dtd">\n'
    "<busconfig>\n"
    '  <policy user="root">\n'
    '    <allow own="trim.file_monitor"/>\n'
    "  </policy>\n"
    "</busconfig>\n"
)


def install_file_monitor_policy(root):
    unit = inside(root, FILE_MONITOR_UNIT)
    if unit.is_symlink() or not unit.is_file():
        raise ValueError(f"Expected a donor service at {FILE_MONITOR_UNIT}")
    directives = [line.strip() for line in unit.read_text(encoding="utf-8").splitlines()]
    starts = [line for line in directives if line.partition("=")[0].strip() == "ExecStart"]
    user = [line for line in directives if line.partition("=")[0].strip() == "User"]
    if starts != ["ExecStart=/usr/trim/bin/trim_file_monitor"] or user not in ([], ["User=root"]):
        raise ValueError(f"Donor file-monitor service changed: {FILE_MONITOR_UNIT}")
    target = inside(root, FILE_MONITOR_DBUS)
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("x", encoding="utf-8") as stream:
        stream.write(FILE_MONITOR_POLICY)
    target.chmod(0o644)


EXIM_TMPFILES = "etc/tmpfiles.d/90-umi-exim.conf"
# Debian exim4-base.postinst creates this directory; the donor archive omits it.
EXIM_LOG_POLICY = "d /var/log/exim4 2750 Debian-exim adm -\n"


def service_dropin(path):
    return f"etc/systemd/system/{Path(path).name}.d/90-umi-compat.conf"


def remove_donor_module_requests(root):
    for name, expected in DONOR_MODULE_REQUESTS.items():
        path = inside(root, name)
        if path.is_symlink() or not path.is_file():
            raise ValueError(f"Expected a donor module configuration file at {name}")
        lines = path.read_text().splitlines(keepends=True)
        active = tuple(line.strip() for line in lines if line.strip() and not line.lstrip().startswith("#"))
        if active != expected:
            raise ValueError(f"Donor module configuration changed: {name}")
        # Preserve the donor's comments and the /etc/modules alias.
        replace_file(path, "".join(f"# Umi: {line}" if line.strip() in expected else line for line in lines))
        path.chmod(0o644)


def apply_native_service_policy(root):
    # Warm the registration gate at boot without delaying share_service.
    ready = inside(root, f"etc/systemd/system/{WEB_DAV_RPC_READY_UNIT}")
    with ready.open("x", encoding="utf-8") as stream:
        stream.write(WEB_DAV_RPC_READY_SERVICE)
    ready.chmod(0o644)
    for path, (command, dropin) in NATIVE_SERVICE_POLICY.items():
        unit = inside(root, path)
        if (unit.is_symlink() or not unit.is_file() or
                [line for line in unit.read_text().splitlines() if line.startswith("ExecStart=")]
                != [f"ExecStart={command}"]):
            raise ValueError(f"Donor service changed; review before adapting {path}")
        if Path(path).name in {"nut-server.service", "nut-monitor.service"} and (
                "EnvironmentFile=-/etc/nut/nut.conf" not in unit.read_text().splitlines()):
            raise ValueError(f"Donor NUT environment changed: {path}")
        if unit.stat().st_mode & 0o111:
            # Replace, not chmod through a hardlinked sibling in the donor.
            replace_file(unit, unit.read_text())
            unit.chmod(0o644)
        target = inside(root, service_dropin(path))
        target.parent.mkdir(exist_ok=True)
        with target.open("x", encoding="utf-8") as stream:
            stream.write(dropin)
        target.chmod(0o644)
    for path, name in (("etc/passwd", "Debian-exim"), ("etc/group", "adm")):
        if not any(line.partition(":")[0] == name for line in inside(root, path).read_text().splitlines()):
            raise ValueError(f"Donor account missing: {name}")
    tmpfiles = inside(root, EXIM_TMPFILES)
    tmpfiles.parent.mkdir(exist_ok=True)
    with tmpfiles.open("x", encoding="utf-8") as stream:
        stream.write(EXIM_LOG_POLICY)
    tmpfiles.chmod(0o644)
    install_file_monitor_policy(root)
    prepare_nfs(root)
    remove_docker_socket_autoactivation(root)
    remove_webdav_autoactivation(root)
    initialize_webdav_config(root)
    install_pam_mkhomedir(root)


PAM_COMMON_SESSION = "etc/pam.d/common-session"
PAM_MKHOMEDIR_MODULE = "usr/lib/aarch64-linux-gnu/security/pam_mkhomedir.so"
PAM_MKHOMEDIR_LINE = "session required pam_mkhomedir.so skel=/etc/skel umask=0077"


def install_pam_mkhomedir(root):
    session = inside(root, PAM_COMMON_SESSION)
    module = inside(root, PAM_MKHOMEDIR_MODULE)
    if session.is_symlink() or not session.is_file():
        raise ValueError(f"Expected a donor PAM session stack at {PAM_COMMON_SESSION}")
    if module.is_symlink() or not module.is_file():
        raise ValueError(f"Missing ARM64 PAM home creation module: {PAM_MKHOMEDIR_MODULE}")

    lines = session.read_text(encoding="utf-8").splitlines(keepends=True)
    existing = [line.strip() for line in lines if "pam_mkhomedir.so" in line]
    if existing:
        if existing != [PAM_MKHOMEDIR_LINE]:
            raise ValueError(f"Unexpected PAM home creation policy in {PAM_COMMON_SESSION}")
        return

    insertion = next((index + 1 for index, line in enumerate(lines)
                      if line.split()[:2] == ["session", "required"] and
                      "pam_unix.so" in line.split()), None)
    if insertion is None:
        raise ValueError(f"Donor PAM session stack changed: {PAM_COMMON_SESSION}")
    lines.insert(insertion, PAM_MKHOMEDIR_LINE + "\n")
    mode = session.stat().st_mode & 0o777
    replace_file(session, "".join(lines))
    session.chmod(mode)


def remove_docker_socket_autoactivation(root):
    want = inside(root, DOCKER_SOCKET_ENABLEMENT.parent) / DOCKER_SOCKET_ENABLEMENT.name
    if not want.is_symlink() or want.readlink() != DOCKER_SOCKET_TARGET:
        raise ValueError("Donor Docker socket enablement changed; review Docker startup policy")
    # Also mask the socket in the image so a later preset or dependency
    # cannot re-enable activation. dockerd binds /run/docker.sock itself
    # after storage is selected. The eager socket repeatedly activates a
    # service whose data-root ExecCondition is expected to skip on first boot.
    want.unlink()


def remove_webdav_autoactivation(root):
    want = inside(root, WEB_DAV_AUTOSTART.parent) / WEB_DAV_AUTOSTART.name
    if not want.is_symlink() or want.readlink() != WEB_DAV_AUTOSTART_TARGET:
        raise ValueError("Donor WebDAV autostart changed; review service ownership before adapting")
    # fnOS share_service owns WebDAV enablement. An eager donor target link
    # races its first-boot protocol-state reconciliation and cancels ExecStartPre.
    want.unlink()


def fix_donor_boot_services(root, system):
    want = inside(root, DONOR_GETTY_WANT.parent) / DONOR_GETTY_WANT.name
    if not want.is_symlink() or want.readlink() != Path("/lib/systemd/system/serial-getty@.service"):
        raise ValueError("Donor serial-getty enablement changed; review ttyAMA0 before porting")
    mask = system / DONOR_GETTY
    if mask.exists() or mask.is_symlink():
        raise ValueError("Unexpected donor ttyAMA0 override")
    unit = inside(root, WSD_UNIT)
    daemon = inside(root, WSD_DAEMON)
    if (not unit.is_file() or unit.is_symlink() or
            [line for line in unit.read_text().splitlines() if line.startswith("ExecStart=")]
            != ["ExecStart=/usr/trim/bin/wsdd2 -4"] or not daemon.is_file() or daemon.is_symlink()
            or not daemon.stat().st_mode & 0o111):
        raise ValueError("Donor wsdd2 service or installed executable changed; review before porting")
    dropin_dir = inside(root, WSD_DROPIN.parent)
    dropin_dir.mkdir(exist_ok=True)
    with (dropin_dir / WSD_DROPIN.name).open("x", encoding="utf-8") as stream:
        stream.write(WSD_CONFIG)
    (dropin_dir / WSD_DROPIN.name).chmod(0o644)
    want.unlink()
    mask.symlink_to("/dev/null")
