# SPDX-License-Identifier: GPL-2.0-only
import hashlib
import json
import io
import runpy
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import tarfile
import unittest
from unittest.mock import patch
from pathlib import PurePosixPath


TOOL = Path(__file__).resolve().parents[4] / 'tools/verify/official-kernel-audit.py'
RELEASE = '6.18.18.c1276-trim'


def extract_test_bundle(tar, destination):
    """Extract generated regular files safely on Python 3.11 and newer."""
    if getattr(tarfile, 'data_filter', None):
        tar.extractall(destination, filter='data')
        return
    for member in tar:
        path = PurePosixPath(member.name)
        if (path.is_absolute() or '..' in path.parts or '\\' in member.name
                or not member.isfile()):
            raise ValueError('unsafe generated bundle member')
        target = destination.joinpath(*path.parts)
        target.parent.mkdir(parents=True, exist_ok=True)
        with tar.extractfile(member) as source, target.open('wb') as output:
            shutil.copyfileobj(source, output)
        target.chmod(member.mode & 0o777)


class KernelAuditTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def run_tool(self, *args):
        return subprocess.run([sys.executable, str(TOOL), '--release', RELEASE, *args],
                              text=True, capture_output=True)

    def test_builtin_bsp_module_uses_kernel_config_name(self):
        initrd = runpy.run_path(str(Path(__file__).parents[1] / 'umi_uboot_initrd.py'))
        tree = self.root
        release = '6.18.18.c1275-trim'
        modules = tree / 'usr/lib/modules' / release
        modules.mkdir(parents=True)
        (modules / 'modules.builtin').write_text(
            'kernel/drivers/interconnect/qcom/qnoc-sm8250.ko\n')
        (tree / 'boot').mkdir()
        config = tree / 'boot' / f'config-{release}'
        config.write_text('CONFIG_INTERCONNECT_QCOM_SM8250=y\n')
        self.assertTrue(initrd['is_builtin'](tree, release, 'sm8250'))
        config.write_text('CONFIG_INTERCONNECT_QCOM_SM8250=m\n')
        self.assertFalse(initrd['is_builtin'](tree, release, 'sm8250'))

    def test_transaction_is_not_package_evidence(self):
        log = self.root / 'ota.log'
        log.write_text(f"trim-update: 'linux-image-{RELEASE}' update successfully.\n")
        proc = self.run_tool('--ota-log', log)
        self.assertEqual(proc.returncode, 2)
        report = json.loads(proc.stdout)
        self.assertEqual(report['ota_transaction']['reported_success'], [f'linux-image-{RELEASE}'])
        self.assertEqual(len(report['missing']), 3)

    def test_tree_inventory_reports_gaps_separately(self):
        (self.root / 'boot').mkdir()
        (self.root / 'boot' / ('config-' + RELEASE)).write_text(
            'CONFIG_SM_GCC_8250=y\n# CONFIG_PINCTRL_SM8250 is not set\nCONFIG_SCSI_UFS_QCOM=m\n')
        proc = self.run_tool('--root', self.root)
        self.assertEqual(proc.returncode, 2)
        report = json.loads(proc.stdout)
        self.assertIn('symvers', report['missing'])
        self.assertIn('PINCTRL_SM8250', report['umi']['driver_gaps'])
        self.assertNotIn('SM_GCC_8250', report['umi']['driver_gaps'])
        self.assertIn('SCSI_UFS_QCOM', report['umi']['early_modules'])
        self.assertIn('ARM_SMMU', report['umi']['builtin_review'])

    def test_early_modules_copy_dependencies_and_retain_vendor_order(self):
        builder = runpy.run_path(str(Path(__file__).parents[1] / 'build-umi-official.py'))
        tree, stage = (self.root / name for name in ('tree', 'initrd'))
        base = Path('usr/lib/modules') / builder['REL']
        dependency = Path('kernel/drivers/iio/adc/qcom-vadc-common.ko')
        early = builder['EARLY']
        vendor = tree / base / dependency
        vendor.parent.mkdir(parents=True)
        vendor.write_bytes(b'vendor module')
        modules = stage / 'conf/modules'
        modules.parent.mkdir(parents=True)
        modules.write_text('ath11k_pci\n')

        def resolve(_, name):
            return [dependency] if name == 'qcom-spmi-adc5' else []

        prepare = builder['prepare_early_modules']
        with patch.dict(prepare.__globals__, module_dependencies=resolve), patch('subprocess.run'):
            prepare(tree, stage)
            names = modules.read_text().splitlines()
            for name in early:
                self.assertLess(names.index(name), names.index('ath11k_pci'))
            self.assertLess(names.index('qcom_pmic_tcpm'), names.index('qcom_pm8150b_charger'))
            self.assertLess(names.index('simpledrm'), names.index('msm'))
            copy = stage / base / dependency
            self.assertEqual(copy.read_bytes(), vendor.read_bytes())
            copy.write_bytes(b'wrong')
            with self.assertRaisesRegex(ValueError, 'inconsistent initrd module'):
                prepare(tree, stage)

    def test_early_modules_replace_only_the_patched_msm(self):
        builder = runpy.run_path(str(Path(__file__).parents[1] / 'build-umi-official.py'))
        tree, stage = (self.root / name for name in ('tree', 'initrd'))
        base = Path('usr/lib/modules') / builder['REL']
        msm = Path(builder['COMPAT']['MSM_MODULE_PATH'])
        source = tree / base / msm
        source.parent.mkdir(parents=True)
        source.write_bytes(b'patched' + builder['COMPAT']['MSM_MAGIC'])
        staged = stage / base / msm
        staged.parent.mkdir(parents=True)
        staged.write_bytes(b'\x7fELF' + b' original vendor msm drm_fb_helper_fill_info')
        modules = stage / 'conf/modules'
        modules.parent.mkdir(parents=True)
        modules.write_text('ath11k_pci\n')

        def resolve(_, name):
            return [msm] if name == 'msm' else []

        prepare = builder['prepare_early_modules']
        with patch.dict(prepare.__globals__, module_dependencies=resolve), patch('subprocess.run'):
            prepare(tree, stage)
            self.assertEqual(staged.read_bytes(), source.read_bytes())
            staged.write_bytes(b'unexpected replacement')
            with self.assertRaisesRegex(ValueError, 'inconsistent initrd module'):
                prepare(tree, stage)

    def test_load_firmware_uses_verified_archive_snapshot(self):
        compat = runpy.run_path(str(Path(__file__).parents[1] / 'umi_official_compat.py'))
        files = {'qcom/a650_sqe.fw': b'sqe', 'qcom/a650_gmu.bin': b'gmu',
                 'qcom/sm8250/a650_zap.mbn': b'zap'}
        archive = self.root / 'firmware.tar'
        for mode in ('w', 'w:gz'):
            with self.subTest(mode=mode):
                with __import__('tarfile').open(archive, mode) as tar:
                    for name, data in files.items():
                        info = __import__('tarfile').TarInfo(name)
                        info.size = len(data)
                        tar.addfile(info, io.BytesIO(data))
                digest = hashlib.sha256(archive.read_bytes()).hexdigest()
                self.assertEqual(compat['load_firmware'](archive, digest), files)
                with self.assertRaisesRegex(ValueError, 'unrecognized Umi firmware archive'):
                    compat['load_firmware'](archive, '0' * 64)

    def test_package_inventory_without_dpkg_query(self):
        inventory = runpy.run_path(str(Path(__file__).parents[1] / 'build-umi-official.py'))[
            'package_inventory']
        with patch('shutil.which', return_value=None):
            packages, status = inventory()
        self.assertIn('NOT AVAILABLE', packages)
        self.assertEqual(status, 'unavailable: dpkg-query not installed')

    def test_network_overlay_preserves_existing_ovs_and_standalone_profiles(self):
        builder = runpy.run_path(str(Path(__file__).parents[1] / 'build-umi-official.py'))
        archive = self.root / 'rootfs-network-overlay.tar'
        files = builder['network_support_bundle'](archive)
        with __import__('tarfile').open(archive) as tar:
            self.assertEqual(set(tar.getnames()), set(files))
            profiles = Path('etc/NetworkManager/system-connections')
            self.assertFalse(any(profiles in Path(name).parents for name in files))
            self.assertEqual(tar.getmember('usr/local/sbin/umi-usb-network').mode, 0o755)
            for method in ('disabled', 'auto', 'manual'):
                with self.subTest(method=method):
                    target = self.root / method
                    key = target / profiles / 'umi-usb-setup.nmconnection'
                    key.parent.mkdir(parents=True)
                    original = f'[ipv4]\nmethod={method}\n'
                    if method == 'manual':
                        original += 'address1=172.16.42.1/24\n'
                    key.write_text(original)
                    extract_test_bundle(tar, target)
                    self.assertEqual(key.read_text(), original)
            timeout = tar.extractfile(
                'etc/systemd/system/NetworkManager-wait-online.service.d/50-umi-timeout.conf').read()
            config = tar.extractfile('etc/NetworkManager/conf.d/90-umi-usb-setup.conf').read()
        self.assertIn('usr/local/sbin/umi-usb-network', files)
        self.assertIn(b'ExecStart=\nExecStart=/usr/bin/nm-online -s -q --timeout=15', timeout)
        self.assertIn(b'no-auto-default+=interface-name:umiusb0', config)

    def test_duplicate_archive_paths_follow_last_member(self):
        builder = runpy.run_path(str(Path(__file__).parents[1] / 'build-umi-official.py'))
        archive = self.root / 'duplicate.tar'
        with __import__('tarfile').open(archive, 'w') as tar:
            for content in (b'first', b'last'):
                member = __import__('tarfile').TarInfo('file')
                member.size = len(content)
                member.mode = 0o644
                tar.addfile(member, io.BytesIO(content))
        path = self.root / 'tree/file'
        with __import__('tarfile').open(archive, 'r|') as tar:
            results = [builder['extract_member'](tar, member, path) for member in tar]
        self.assertEqual(results, [(False, False), (True, True)])
        self.assertEqual(path.read_bytes(), b'last')

    def test_bsp_symbol_versions(self):
        check = runpy.run_path(str(Path(__file__).parents[1] / 'official_c1193_bsp.py'))['check_versions']
        symbols = {'driver': '0x12345678'}
        self.assertEqual(check('0x12345678 driver', symbols), 1)
        for text in ('', '0x12345678 other', '0x11111111 driver', 'malformed'):
            with self.assertRaises(ValueError):
                check(text, symbols)

    def deb(self, prefix, files, arch='arm64'):
        name = prefix + RELEASE
        tree = self.root / name
        (tree / 'DEBIAN').mkdir(parents=True, exist_ok=True)
        (tree / 'DEBIAN/control').write_text(
            f'Package: {name}\nVersion: 1\nArchitecture: {arch}\nMaintainer: Fixture <test@example.com>\nDescription: fixture\n')
        for path, text in files.items():
            path = tree / path
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)
        path = self.root / (name + '.deb')
        subprocess.run(['dpkg-deb', '--build', str(tree), str(path)], check=True, capture_output=True)
        return path

    @unittest.skipUnless(shutil.which('dpkg-deb'), 'needs dpkg-deb')
    def test_package_inventory_and_inconsistent_headers(self):
        config = ('CONFIG_ARM64=y\nCONFIG_MODULES=y\nCONFIG_MODVERSIONS=y\n'
                  'CONFIG_MODULE_SIG=y\nCONFIG_MODULE_SIG_FORCE=y\n')
        image = self.deb('linux-image-', {'boot/config-' + RELEASE: config})
        modules = self.deb('linux-modules-trim-', {f'usr/lib/modules/{RELEASE}/kernel/example.ko.xz': 'fixture'})
        base = f'usr/src/linux-headers-{RELEASE}/'
        files = {base + 'Makefile': '# fixture', base + 'include/config/kernel.release': RELEASE,
                 base + 'Module.symvers': '0x12345678\tfixture\tvmlinux\tEXPORT_SYMBOL\t\n'}
        headers = self.deb('linux-headers-', files)
        proc = self.run_tool(image, modules, headers)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        report = json.loads(proc.stdout)
        self.assertEqual(report['packages']['headers']['symbol_crc_rows'], 1)
        self.assertEqual(report['packages']['image']['config']['MODULE_SIG_FORCE'], 'y')
        self.assertEqual(report['packages']['modules']['module_file_count'], 1)
        files[base + 'include/config/kernel.release'] = 'wrong-abi'
        files[base + 'Module.symvers'] = ''
        self.deb('linux-headers-', files)
        proc = self.run_tool(image, modules, headers)
        self.assertEqual(proc.returncode, 2)
        self.assertEqual(len(json.loads(proc.stdout)['missing']), 2)

    @unittest.skipUnless(shutil.which('dpkg-deb'), 'needs dpkg-deb')
    def test_wrong_arch_and_duplicate_inputs(self):
        path = self.deb('linux-image-', {}, 'amd64')
        self.assertEqual(self.run_tool(path).returncode, 1)
        path = self.deb('linux-image-', {})
        self.assertEqual(self.run_tool(path, path).returncode, 1)


class QseecomImagePatchTests(unittest.TestCase):
    RELEASE = '6.18.18.c1275-trim'
    BASE = 0xffff800080000000
    RVA = 0x20000
    SYMBOL = 'qcom_scm_qseecom_get_version'

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.compat = runpy.run_path(str(Path(__file__).parents[1] / 'umi_official_compat.py'))
        boot = self.root / 'boot'
        boot.mkdir()
        (boot / ('config-' + self.RELEASE)).write_text('CONFIG_QCOM_QSEECOM=y\n')
        self.write_map(self.SYMBOL)
        image = bytearray(0x30000)
        image[:2] = b'MZ'
        struct.pack_into('<I', image, 0x3c, 0x40)
        image[0x40:0x44] = b'PE\0\0'
        struct.pack_into('<H', image, 0x46, 1)
        struct.pack_into('<H', image, 0x54, 0)
        struct.pack_into('<IIII', image, 0x58 + 8, 0x20000, 0x10000, 0x20000, 0x10000)
        struct.pack_into('<IIII', image, self.RVA, 0xd503201f, 0xd503201f,
                         0xd503233f, 0xa9b57bfd)
        self.image = bytes(image)

    def write_map(self, symbol):
        lines = f'{self.BASE:016x} T _text\n'
        if symbol:
            lines += f'{self.BASE + self.RVA:016x} t {symbol}\n'
        (self.root / 'boot' / ('System.map-' + self.RELEASE)).write_text(lines)

    def patch(self, image=None):
        return self.compat['patch_qseecom_image'](
            self.image if image is None else image, self.root, self.RELEASE)

    def test_skips_version_query_at_body_entry(self):
        patched, report = self.patch()
        self.assertEqual(struct.unpack_from('<II', patched, self.RVA), (0xd503201f, 0xd503201f))
        self.assertEqual(struct.unpack_from('<II', patched, self.RVA + 8), (0x12800000, 0xd65f03c0))
        self.assertTrue(report['enabled'])
        self.assertEqual(report['offset'], hex(self.RVA))
        again, report = self.patch(patched)
        self.assertEqual(again, patched)
        self.assertTrue(report['already_patched'])

    def test_disabled_without_qseecom_config(self):
        (self.root / 'boot' / ('config-' + self.RELEASE)).write_text('# CONFIG_QCOM_QSEECOM is not set\n')
        patched, report = self.patch()
        self.assertEqual(patched, self.image)
        self.assertEqual(report, {'enabled': False})

    def test_missing_symbol_and_unknown_prologue_fail(self):
        self.write_map(None)
        with self.assertRaisesRegex(ValueError, 'missing qcom_scm_qseecom_get_version'):
            self.patch()
        self.write_map(self.SYMBOL)
        broken = bytearray(self.image)
        struct.pack_into('<I', broken, self.RVA + 8, 0xd503245f)
        with self.assertRaisesRegex(ValueError, 'unexpected qcom_scm_qseecom_get_version prologue'):
            self.patch(bytes(broken))


if __name__ == '__main__':
    unittest.main()
