#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Verify fnOS on the running candidate without relying on management links."""
import http.client
import ipaddress
import os
from pathlib import Path
import re
import ssl
import subprocess
import time


SERVICES = ('trim_init', 'trim_nginx', 'usersrv')
HEALTH_SECONDS = 140
VOLUME = re.compile(r'/vol(?:0|[1-9][0-9]*)')


def mounted_volumes(mountinfo):
    """Return real data mounts and their type/options, excluding root bind mounts."""
    entries = [line.split(' ') for line in mountinfo.splitlines()]
    root = next(entry[2] for entry in entries if entry[4] == '/')
    return {entry[4]: (entry[entry.index('-') + 1], entry[5].split(','))
            for entry in entries if VOLUME.fullmatch(entry[4]) and entry[2] != root}


def filesystem_uuid(path):
    # Device-mapper names and mountinfo device numbers can change after reboot.
    return subprocess.check_output(
        ['findmnt', '-nro', 'UUID', '--mountpoint', path], text=True, timeout=3).strip().lower()


def volume_id(path, kind):
    if kind != 'zfs':
        return filesystem_uuid(path)
    # ZFS is mounted by dataset name and usually has no findmnt UUID.
    # Names may be reused on a different pool. Match both immutable GUIDs.
    source = subprocess.check_output(
        ['findmnt', '-nro', 'SOURCE', '--mountpoint', path], text=True, timeout=3).strip()
    dataset, bracket, subdir = source.partition('[')
    if bracket and (not subdir.startswith('/') or not subdir.endswith(']') or '\n' in subdir):
        return ''
    if not re.fullmatch(r'[A-Za-z][A-Za-z0-9.:_/-]*', dataset):
        return ''
    guids = []
    for command, name in [('zpool', dataset.split('/')[0]), ('zfs', dataset)]:
        guid = subprocess.check_output(
            [command, 'get', '-Hp', '-o', 'value', 'guid', name], text=True, timeout=3).strip()
        if not re.fullmatch('[1-9][0-9]{0,19}', guid):
            return ''
        guids.append(guid)
    return 'zfs:' + ':'.join(guids) + bracket + subdir


def snapshot(mountinfo=Path('/proc/self/mountinfo'), fstab=Path('/etc/fstab')):
    volumes = {}
    for path, (fs, _) in mounted_volumes(mountinfo.read_text()).items():
        uuid = volume_id(path, fs)
        if not uuid or len(uuid.split()) != 1:
            raise ValueError(f'cannot identify filesystem at {path}')
        volumes[path] = {'type': fs, 'uuid': uuid}
    for line in fstab.read_text().splitlines():
        fields = line.partition('#')[0].split()
        if len(fields) >= 4 and VOLUME.fullmatch(fields[1]) and 'noauto' not in fields[3].split(','):
            source, path, fs = fields[:3]
            if source.startswith(('UUID=', '/dev/disk/by-uuid/')):
                uuid = source.removeprefix('UUID=').removeprefix('/dev/disk/by-uuid/')
                volumes.setdefault(path, {'type': fs, 'uuid': uuid.strip('"').lower()})
            else:
                volumes.setdefault(path, fs)
    return volumes


def volumes_ready(expected, mountinfo=Path('/proc/self/mountinfo')):
    actual = mounted_volumes(mountinfo.read_text())
    for path, volume in expected.items():
        if not VOLUME.fullmatch(path) or path not in actual:
            return False
        kind, options = actual[path]
        # Older trial reports and unmounted fstab entries may only have a type.
        fs = volume if isinstance(volume, str) else volume['type']
        if (fs not in ('auto', kind) or 'rw' not in options or
                os.statvfs(path).f_flag & os.ST_RDONLY):
            return False
        if isinstance(volume, dict) and (not volume['uuid'] or volume_id(path, kind) != volume['uuid']):
            return False
        with os.scandir(path) as entries:
            next(entries, None)
    return True


def listeners(output, pid):
    """Use only the listening TCP sockets owned by the active fnOS nginx master."""
    for line in output.splitlines():
        fields = line.split(maxsplit=5)
        if len(fields) < 6 or not re.search(rf'\bpid={pid},', fields[5]):
            continue
        address, sep, port = fields[3].rpartition(':')
        if not sep or not port.isdecimal() or not 1 <= int(port) <= 65535:
            continue
        address = address.strip('[]')
        if address == '*':
            yield '127.0.0.1', int(port)
            yield '::1', int(port)
            continue
        try:
            ip = ipaddress.ip_address(address)
        except ValueError:
            continue
        if ip.is_unspecified:
            ip = ipaddress.ip_address('127.0.0.1' if ip.version == 4 else '::1')
        yield str(ip), int(port)


def web_ready():
    pid = subprocess.check_output(
        ['systemctl', 'show', '-p', 'MainPID', '--value', 'trim_nginx.service'],
        text=True, timeout=3).strip()
    if not pid.isdecimal() or int(pid) <= 1:
        return False
    sockets = subprocess.check_output(['ss', '-H', '-ltnp'], text=True, timeout=3)
    deadline = time.monotonic() + 8
    for host, port in dict.fromkeys(listeners(sockets, int(pid))):
        for tls in (False, True):
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return False
            # The socket is owned by local nginx. An HTTPS-only UI can use a
            # user-managed certificate with a name other than this local IP.
            if tls:
                context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
                context.check_hostname = False
                context.verify_mode = ssl.CERT_NONE
                connection = http.client.HTTPSConnection(host, port, timeout=min(2, remaining),
                                                         context=context)
            else:
                connection = http.client.HTTPConnection(host, port, timeout=min(2, remaining))
            try:
                connection.request('GET', '/login')
                response = connection.getresponse()
                if response.status == 200 and response.read(1):
                    return True
            except (OSError, http.client.HTTPException):
                continue
            finally:
                connection.close()
    return False


def readiness(release, volumes):
    try:
        for service in SERVICES:
            if subprocess.run(['systemctl', 'is-active', '--quiet', service],
                              timeout=3).returncode:
                return f'{service} is not active'
        if not (Path('/usr/lib/modules') / release / 'modules.dep').is_file():
            return 'missing kernel module dependencies'
        if not volumes_ready(volumes):
            return 'a configured fnOS data volume is missing, mismatched or read-only'
        if not web_ready():
            return 'fnOS WebUI did not respond on its local nginx listeners'
    except (OSError, subprocess.SubprocessError) as error:
        return f'health probe failed: {error}'
    return None


def wait(release, volumes):
    deadline = time.monotonic() + HEALTH_SECONDS
    reason = None
    while time.monotonic() < deadline:
        reason = readiness(release, volumes)
        if reason is None:
            time.sleep(5)
            reason = readiness(release, volumes)
            if reason is None and time.monotonic() < deadline:
                return
        if reason:
            print(reason, flush=True)
        time.sleep(3)
    raise TimeoutError(reason or 'fnOS health confirmation timed out')
