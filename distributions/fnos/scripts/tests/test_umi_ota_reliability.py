# SPDX-License-Identifier: GPL-2.0-only
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile
from threading import Thread
import unittest
from unittest.mock import Mock, patch


HERE = Path(__file__).resolve().parents[1]
with patch.object(sys, 'path', [str(HERE), *sys.path]):
    import umi_ota_health as health
    import umi_ota_preflight as preflight
    import umi_ota_status as status
    import umi_ota_status_http as status_http
    import umi_ota_trial as ota
    import umi_slot_bootargs as bootargs

MOUNTS = ('31 0 0:23 / / rw - btrfs /dev/root rw\n'
          '42 31 0:24 / /vol1 rw - btrfs /dev/dm-1 rw\n'
          '43 31 0:23 /tmp /vol2 rw - btrfs /dev/root rw\n'
          '45 31 0:25 / /vol3 ro - ext4 /dev/dm-3 ro\n')
BODY = b'UMISLOT1' + bytes(status.MANIFEST_SIZE - 40)
MANIFEST = BODY + sha256(BODY).digest()


class HealthTests(unittest.TestCase):
    def test_nginx_effective_ports_filter_other_processes_and_retry_https(self):
        sockets = ('LISTEN 0 5 0.0.0.0:12345 0.0.0.0:* users:(("nginx",pid=20,fd=5))\n'
                   'LISTEN 0 5 [::]:54321 [::]:* users:(("nginx",pid=20,fd=7))\n'
                   'LISTEN 0 5 *:22 *:* users:(("sshd",pid=42,fd=4))\n')
        self.assertEqual(list(health.listeners(sockets, 20)), [('127.0.0.1', 12345), ('::1', 54321)])
        with patch.object(health.subprocess, 'check_output', side_effect=['20\n', sockets]), \
                patch.object(health.http.client, 'HTTPConnection') as http, \
                patch.object(health.http.client, 'HTTPSConnection') as https:
            http.return_value.getresponse.return_value.status = 301
            https.return_value.getresponse.return_value.status = 200
            https.return_value.getresponse.return_value.read.return_value = b'<'
            self.assertTrue(health.web_ready())
        https.return_value.request.assert_called_once_with('GET', '/login')
        self.assertEqual(https.call_args.args, ('127.0.0.1', 12345))

    def test_volume_snapshot_records_fstab_and_mounts(self):
        mountinfo, fstab = Mock(), Mock()
        mountinfo.read_text.return_value = MOUNTS
        fstab.read_text.return_value = 'UUID=x /vol4 auto rw 0 0\nUUID=y /vol5 ext4 noauto 0 0\n'
        with patch.object(health.subprocess, 'check_output', side_effect=['one\n', 'three\n']):
            self.assertEqual(health.snapshot(mountinfo, fstab),
                             {'/vol1': {'type': 'btrfs', 'uuid': 'one'},
                              '/vol3': {'type': 'ext4', 'uuid': 'three'},
                              '/vol4': {'type': 'auto', 'uuid': 'x'}})

    def test_same_mount_and_type_require_original_filesystem(self):
        mountinfo = Mock()
        mountinfo.read_text.return_value = MOUNTS
        expected = {'/vol1': {'type': 'btrfs', 'uuid': 'original'}}
        with patch.object(health.os, 'statvfs', create=True, return_value=Mock(f_flag=0)), \
                patch.object(health.os, 'ST_RDONLY', 1, create=True), \
                patch.object(health.os, 'scandir') as scan, \
                patch.object(health.subprocess, 'check_output',
                             side_effect=['other\n', '\n', 'original\n']):
            scan.return_value.__enter__.return_value = iter(())
            self.assertFalse(health.volumes_ready(expected, mountinfo))
            self.assertFalse(health.volumes_ready(expected, mountinfo))
            self.assertTrue(health.volumes_ready(expected, mountinfo))
            scan.assert_called_once_with('/vol1')

    def test_mounted_volume_requires_unambiguous_uuid_at_queue_time(self):
        mountinfo = Mock()
        mountinfo.read_text.return_value = MOUNTS
        for value in ('\n', 'one\ntwo\n'):
            with patch.object(health.subprocess, 'check_output', return_value=value), \
                    self.assertRaisesRegex(ValueError, '/vol1'):
                health.snapshot(mountinfo, Mock())

    def test_volume_probe_refuses_missing_root_bind_and_readonly(self):
        mountinfo = Mock()
        mountinfo.read_text.return_value = MOUNTS
        for path in ('/vol2', '/vol3', '/vol4'):
            self.assertFalse(health.volumes_ready({path: 'btrfs'}, mountinfo))
        with patch.object(health.os, 'statvfs', create=True, return_value=Mock(f_flag=0)), \
                patch.object(health.os, 'ST_RDONLY', 1, create=True), \
                patch.object(health.os, 'scandir') as scan:
            scan.return_value.__enter__.return_value = iter(())
            self.assertTrue(health.volumes_ready({'/vol1': 'btrfs'}, mountinfo))
            scan.assert_called_once_with('/vol1')


class StatusHTTPTests(unittest.TestCase):
    def request(self, method, path, peer='172.16.42.2'):
        connection, client = socket.socketpair()
        with client:
            client.settimeout(4)
            connection.settimeout(4)

            def serve():
                with connection:
                    status_http.StatusHandler(connection, (peer, 12345), None)

            server = Thread(target=serve)
            server.start()
            try:
                client.sendall(f'{method} {path} HTTP/1.0\r\n\r\n'.encode())
                with client.makefile('rb') as response:
                    return response.read()
            finally:
                server.join(5)

    def test_reads_only_the_status_page_and_rejects_writes(self):
        with tempfile.TemporaryDirectory() as directory:
            page = Path(directory) / 'status.html'
            with patch.object(status_http, 'PAGE', page):
                self.assertIn(b' 503 ', self.request('GET', '/'))
                page.write_bytes(b'current kernel status')
                for method in ('GET', 'HEAD'):
                    denied = self.request(method, '/', '172.16.42.3')
                    self.assertIn(b' 403 ', denied)
                    self.assertNotIn(b'current kernel status', denied)
                reply = self.request('GET', '/umi-ota-status.html')
                self.assertIn(b'Cache-Control: no-store', reply)
                self.assertTrue(reply.endswith(b'current kernel status'))
                self.assertTrue(self.request('HEAD', '/').endswith(b'\r\n\r\n'))
                self.assertIn(b' 404 ', self.request('GET', '/../passwd'))
                self.assertIn(b' 501 ', self.request('POST', '/'))


@unittest.skipUnless(os.name == 'posix', 'needs Linux filesystem synchronization')
class TrialReliabilityTests(unittest.TestCase):
    def test_watchdog_magic_close_after_durable_commit_and_before_status_check(self):
        steps = []
        release = '6.18.18.c1275-trim'
        params = dict.fromkeys(('umi.trial', 'umi.slot'), 'a' * 64)

        class Watchdog(io.BytesIO):
            def write(self, data):
                steps.append(('magic', data))
                return super().write(data)

            def close(self):
                if not self.closed:
                    steps.append('close')
                return super().close()

        watchdog = Watchdog()
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory)
            (target / 'trial.bin').touch()
            report = target / 'trial.json'
            report.write_text(json.dumps({'bsp': {'modules': {}}, 'release': release,
                                          'slot': params['umi.slot'], 'volumes': {'/vol1': 'btrfs'}}))
            identity = Path.read_text

            def read(path, *args, **kwargs):
                if path.name == 'identity':
                    return 'qcom_wdt'
                if path.name == 'state':
                    steps.append('state')
                    return 'inactive' if watchdog.closed else 'active'
                return identity(path, *args, **kwargs)

            def finish(*args):
                self.assertFalse(watchdog.closed)
                steps.append('promote')
                return 'confirmed'

            with patch.multiple(ota, DIR=target, REPORT=report), \
                    patch.object(ota, 'running', return_value=(params, 'uuid', release)), \
                    patch.object(ota, 'installed'), patch.object(health, 'wait') as wait, \
                    patch.object(Path, 'read_text', read), patch.object(ota, 'open', create=True,
                                                                      return_value=watchdog), \
                    patch.object(ota.trial, 'finish', side_effect=finish), \
                    patch.object(status, 'show'):
                ota.confirm()
                wait.assert_called_once_with(release, {'/vol1': 'btrfs'})
        self.assertEqual(steps, ['promote', ('magic', b'V'), 'close', 'state'])

    def test_status_is_atomic_and_escapes_contents(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            page = root / 'status.html'
            status.publish(root, 'rolled-back', '<script>', page=page)
            self.assertIn('rolled back', page.read_text())
            self.assertIn('&lt;script&gt;', page.read_text())
            self.assertEqual(page.stat().st_mode & 0o777, 0o644)
            self.assertEqual(status.read(root)['state'], 'rolled-back')

    def test_status_recovers_after_power_loss_following_promotion(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'confirmed.bin').write_bytes(MANIFEST)
            report = root / 'trial.json'
            report.write_text(json.dumps({'slot': MANIFEST[-32:].hex(), 'release': '2-trim'}))
            with patch.object(status, 'show'):
                status.publish(root, 'checking', '2-trim')
                status.refresh(root, report)
            self.assertEqual(status.read(root)['state'], 'confirmed')

    def test_boot_diagnostic_requires_one_known_stage_and_matching_candidate(self):
        digest = bytes(range(32))
        manifest = b'\0' * (status.MANIFEST_SIZE - 32) + digest
        header = 'rootwait umi.bootdiag='
        for stage in status.SLOT_DIAGNOSTICS:
            value = header + stage + '.' + digest.hex()
            self.assertEqual(status.boot_diagnostic(value, manifest), stage)
            self.assertIsNone(status.boot_diagnostic(value, manifest[:-1]))
            self.assertIsNone(status.boot_diagnostic(value + '0', manifest))
            self.assertIsNone(status.boot_diagnostic(value + ' ' + value, manifest))
        self.assertEqual(status.boot_diagnostic(header + 'request-missing', b''),
                         'request-missing')
        self.assertIsNone(status.boot_diagnostic(header + 'watchdog-reset', manifest))
        self.assertIsNone(status.boot_diagnostic(header + 'request-missing.extra', manifest))

    def test_status_refresh_preserves_recorded_rollback_diagnostic(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            digest = MANIFEST[-32:]
            (root / 'rolled-back.bin').write_bytes(MANIFEST)
            confirmed = root / 'confirmed.bin'
            confirmed.write_bytes(MANIFEST)
            os.utime(confirmed, (1, 1))
            report = root / 'trial.json'
            report.write_text(json.dumps({'slot': digest.hex(), 'release': '2-trim'}))
            with patch.object(status, 'show'):
                status.publish(root, 'rolled-back', '2-trim', diagnostic='efi-returned')
                status.refresh(root, report)
                self.assertEqual(status.read(root)['boot_diagnostic'], 'efi-returned')
                status.publish(root, 'armed', '2-trim')
                status.refresh(root, report)
                self.assertEqual(status.read(root)['state'], 'rolled-back')
                self.assertNotIn('boot_diagnostic', status.read(root))
                status.publish(root, 'confirmed', '2-trim')
                status.refresh(root, report)
                self.assertEqual(status.read(root)['state'], 'confirmed')

    @unittest.skipUnless(all(shutil.which(tool) for tool in ('dtc', 'fdtget', 'fdtput')),
                         'needs device tree compiler tools')
    def test_missing_and_empty_config_remove_inherited_arguments_identically(self):
        with tempfile.TemporaryDirectory() as directory:
            dtb = Path(directory) / 'umi.dtb'
            config = Path(directory) / 'args'
            source = b'/dts-v1/; / { chosen { xiaomi,umi-bootargs = "rootdelay=99"; }; };'
            subprocess.run(['dtc', '-O', 'dtb', '-o', dtb], input=source, check=True)
            original = dtb.read_bytes()
            bootargs.apply(dtb, config)
            cleaned = dtb.read_bytes()
            self.assertNotIn(bootargs.PROPERTY, subprocess.check_output(
                ['fdtget', '-p', dtb, '/chosen'], text=True).split())
            dtb.write_bytes(original)
            config.touch()
            bootargs.apply(dtb, config)
            self.assertEqual(dtb.read_bytes(), cleaned)

    def test_offline_approval_requires_exact_running_candidate_inputs(self):
        release = '2-trim'
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            dtb = root / 'umi.dtb'
            preflight.require_approval(root, release, dtb)
            (root / preflight.APPROVALS).mkdir(parents=True)
            (root / preflight.REQUIRE).touch()
            with self.assertRaisesRegex(ValueError, 'no offline conversion'):
                preflight.require_approval(root, release, dtb)
            for name in ('boot/vmlinuz-2-trim', 'boot/config-2-trim',
                         'boot/initrd.img-2-trim', 'umi.dtb',
                         'usr/src/linux-headers-2-trim/Module.symvers'):
                file = root / name
                file.parent.mkdir(parents=True, exist_ok=True)
                file.write_bytes(name.encode())
            report = {'schema': 2, 'release': release,
                      'inputs': preflight.input_hashes(root, release, dtb)}
            (root / preflight.APPROVALS / '2-trim.json').write_text(json.dumps(report))
            preflight.require_approval(root, release, dtb)
            for path in (root / 'boot/vmlinuz-2-trim', root / 'boot/initrd.img-2-trim', dtb):
                original = path.read_bytes()
                path.write_bytes(b'different')
                with self.assertRaisesRegex(ValueError, 'does not match'):
                    preflight.require_approval(root, release, dtb)
                path.write_bytes(original)

    def test_slot_args_only_accept_bounded_known_parameters(self):
        self.assertEqual(bootargs.parse('loglevel=4\nconsoleblank=30 rootdelay=2\n'),
                         'loglevel=4 consoleblank=30 rootdelay=2')
        for text in ('loglevel=9', 'loglevel=3 loglevel=4', 'consoleblank=-1',
                     'rootdelay=200', 'root=/dev/other', 'init=/bin/sh'):
            with self.subTest(text=text), self.assertRaises(ValueError):
                bootargs.parse(text)
