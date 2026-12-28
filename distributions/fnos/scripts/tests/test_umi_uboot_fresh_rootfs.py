# SPDX-License-Identifier: GPL-2.0-only
import hashlib
import json
import os
from pathlib import Path
import runpy
import tempfile
import unittest
from unittest.mock import Mock, patch

HERE = Path(__file__).resolve().parents[1]
BOOT = HERE.parents[2] / 'boot/loaders/u-boot'
INSTALL = runpy.run_path(str(HERE / 'install-umi-uboot-trial-rootfs.py'))
ROOT_UUID = '8d935809-5543-4c7a-9a29-f1d3c3a85842'
TRIMFS_SHA = 'a' * 64


class TrialBundleInstallTests(unittest.TestCase):
    def test_matching_overlay_hook_is_made_executable(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / 'root'
            bundle = Path(directory) / 'bundle'
            root.mkdir()
            hook_path = Path('etc/kernel/postinst.d/zz-umi-uboot-slot')
            source = bundle / hook_path
            source.parent.mkdir(parents=True)
            source.write_bytes(b'kernel hook\n')
            existing = root / hook_path
            existing.parent.mkdir(parents=True)
            existing.write_bytes(b'kernel hook\n')
            existing.chmod(0o644)
            chmod_calls = []

            with patch.object(Path, 'chmod', autospec=True,
                              side_effect=lambda target, mode: chmod_calls.append((target, mode))):
                INSTALL['install_bundle_files'](root, bundle)

            self.assertIn((existing, 0o755), chmod_calls)


@unittest.skipUnless(os.name == 'posix', 'offline publication requires Linux directory sync')
class FreshTrialRootTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.work = Path(temporary.name)
        self.root = self.work / 'root'
        self.official = self.work / 'official'
        self.bundle = self.work / 'bundle'
        self.root.mkdir()
        self.official.mkdir()
        self.bundle.mkdir()
        (self.root / 'var/lib/dpkg').mkdir(parents=True)
        package_names = sorted(INSTALL['PACKAGES'])
        (self.root / 'var/lib/dpkg/status').write_text('\n\n'.join(
            f'Package: {name}\nStatus: install ok installed' for name in package_names) + '\n')
        (self.root / 'etc/umi-build').mkdir(parents=True)
        (self.root / 'etc/umi-build/rootfs-policy.json').write_text(json.dumps({
            'root_uuid': ROOT_UUID,
            'userland_source': {'version': '1.2.1011', 'trimfs_sha256': TRIMFS_SHA},
        }))
        (self.root / 'usr/lib/modules').mkdir(parents=True)
        header = self.root / 'usr/src/linux-headers-6.18.18.c1193-trim'
        header.mkdir(parents=True)
        (header / 'Module.symvers').write_text('locked header source\n')
        (header / 'include/config').mkdir(parents=True)
        (header / 'include/config/kernel.release').write_text('6.18.18.c1193-trim\n')
        (header / 'include/config/auto.conf').write_text('CONFIG_MODULES=y\n')
        (self.root / 'boot').mkdir()

        official_tree = self.official / 'tree'
        modules = official_tree / 'usr/lib/modules/6.18.18.c1193-trim'
        modules.mkdir(parents=True)
        (modules / 'modules.dep').write_text('kernel/test.ko:\n')
        (modules / 'kernel').mkdir()
        (modules / 'kernel/test.ko').write_bytes(b'c1193-module')
        official_headers = official_tree / 'usr/src/linux-headers-6.18.18.c1193-trim'
        official_headers.mkdir(parents=True)
        (official_headers / 'Module.symvers').write_text('locked header source\n')
        (official_headers / 'include/config').mkdir(parents=True)
        (official_headers / 'include/config/kernel.release').write_text('6.18.18.c1193-trim\n')
        (official_headers / 'include/config/auto.conf').write_text('CONFIG_MODULES=y\n')
        official_boot = official_tree / 'boot'
        official_boot.mkdir()
        for name in INSTALL['BOOT_FILES']:
            (official_boot / name).write_bytes(name.encode())
        (self.official / 'audit.json').write_text(json.dumps({
            'profile': 'experimental-fnos-c1193', 'release': INSTALL['RELEASE'],
            'trimfs_sha256': TRIMFS_SHA,
        }))

        slots = runpy.run_path(str(BOOT / 'test-efi-slots.py'))['synthetic_slots'](self.work)
        self.slot, _ = slots
        meta = json.loads((self.slot / 'boot.json').read_text())
        meta['root_uuid'] = ROOT_UUID
        meta['release'] = INSTALL['RELEASE']
        (self.slot / 'boot.json').write_text(json.dumps(meta))

        entries = {
            'usr/lib/umi/distributions/fnos/scripts/umi_ota_trial.py': b'ota script\n',
            'etc/kernel/postinst.d/zz-umi-uboot-slot': b'kernel hook\n',
        }
        for unit in (*INSTALL['UNITS'], INSTALL['SOCKET'], INSTALL['SOCKET_SERVICE']):
            entries[f'etc/systemd/system/{unit}'] = b'[Unit]\n'
        for relative, data in entries.items():
            path = self.bundle / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        manifest = '\n'.join(
            f'{hashlib.sha256(data).hexdigest()}  {name}' for name, data in sorted(entries.items())) + '\n'
        sums = self.bundle / 'usr/lib/umi/SHA256SUMS'
        sums.parent.mkdir(parents=True, exist_ok=True)
        sums.write_text(manifest)

    def test_fresh_root_has_only_c1193_and_firstboot_enrollment(self):
        hook = self.root / 'etc/kernel/postinst.d/zz-umi-uboot-slot'
        hook.parent.mkdir(parents=True, exist_ok=True)
        hook.write_bytes(b'kernel hook\n')
        hook.chmod(0o644)
        reserve = Mock()
        with patch.dict(INSTALL['TRIAL'], reserve_page=reserve):
            report = INSTALL['install'](self.root, self.official, self.slot, self.bundle, ROOT_UUID)
        reserve.assert_called_once_with(self.slot / 'umi.dtb')
        self.assertEqual(report['release'], '6.18.18.c1193-trim')
        kernels = self.root / '.umi-boot/kernels'
        self.assertEqual(len(list(kernels.iterdir())), 1)
        self.assertTrue((self.root / '.umi-boot/current.bin').is_file())
        for name in ('previous.bin', 'trial.bin', 'requested'):
            self.assertFalse((self.root / '.umi-boot' / name).exists())
        wants = self.root / 'etc/systemd/system/multi-user.target.wants'
        for unit in INSTALL['UNITS']:
            self.assertEqual((wants / unit).readlink(), Path('/etc/systemd/system') / unit)
        socket = INSTALL['SOCKET']
        link = self.root / 'etc/systemd/system/sockets.target.wants' / socket
        self.assertEqual(link.readlink(), Path('/etc/systemd/system') / socket)
        self.assertFalse((self.root / 'etc/umi-ota-trial.enabled').exists())
        self.assertTrue((self.root / 'etc/umi-ota-trial.provisioned').is_file())
        self.assertTrue((self.root / 'usr/lib/modules/6.18.18.c1193-trim/modules.dep').is_file())
        self.assertEqual((self.root / 'etc/kernel/postinst.d/zz-umi-uboot-slot').stat().st_mode & 0o777, 0o755)

    def test_rejects_non_c1193_userland_kernel_package(self):
        status = self.root / 'var/lib/dpkg/status'
        status.write_text(status.read_text() + '\n\nPackage: linux-image-6.18.18.c1275-trim\n'
                          'Status: install ok installed\n')
        with self.assertRaisesRegex(ValueError, 'package database is not c1193-only'):
            INSTALL['install'](self.root, self.official, self.slot, self.bundle, ROOT_UUID)

    def test_rejects_wrong_fnOS_base(self):
        policy = self.root / 'etc/umi-build/rootfs-policy.json'
        value = json.loads(policy.read_text())
        value['userland_source']['version'] = '1.2.1202'
        policy.write_text(json.dumps(value))
        with self.assertRaisesRegex(ValueError, 'locked fnOS 1.2.1011'):
            INSTALL['install'](self.root, self.official, self.slot, self.bundle, ROOT_UUID)

    def test_rejects_header_mismatch(self):
        header = self.root / 'usr/src/linux-headers-6.18.18.c1193-trim/Module.symvers'
        header.write_text('wrong headers\n')
        with self.assertRaisesRegex(ValueError, 'header ABI differs'):
            INSTALL['install'](self.root, self.official, self.slot, self.bundle, ROOT_UUID)


class EnrollmentUnitTests(unittest.TestCase):
    def test_enrollment_only_enables_trials_after_successful_registration(self):
        unit = (Path(__file__).resolve().parents[4] /
                'devices/xiaomi/umi/rootfs-overlay/etc/systemd/system/umi-ota-enroll.service')
        text = unit.read_text()
        self.assertIn('ConditionPathExists=!/etc/umi-ota-trial.enabled', text)
        self.assertIn('ExecStart=/usr/bin/python3 /usr/lib/umi/distributions/fnos/scripts/umi_ota_trial.py enroll', text)
        self.assertIn('ExecStartPost=/usr/bin/touch /etc/umi-ota-trial.enabled', text)


if __name__ == '__main__':
    unittest.main()
