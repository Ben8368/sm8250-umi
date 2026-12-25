# SPDX-License-Identifier: GPL-2.0-only
import json
import io
import runpy
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch


TOOL = Path(__file__).resolve().parents[4] / 'tools/verify/official-kernel-audit.py'
RELEASE = '6.18.18.c1276-trim'


class KernelAuditTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def run_tool(self, *args):
        return subprocess.run([sys.executable, str(TOOL), '--release', RELEASE, *args],
                              text=True, capture_output=True)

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

    def test_early_qrtr_and_usb_before_vendor_list(self):
        builder = runpy.run_path(str(Path(__file__).parents[1] / 'build-umi-official.py'))
        source, dest, modules = (self.root / name for name in ('tree', 'initrd', 'modules'))
        for name in builder['PRELOAD']:
            file = source / 'kernel' / (name + '.ko')
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_bytes(name.encode())
        modules.write_text('ath11k_pci\n')
        builder['prepare_early_modules'](source, dest, modules)
        names = modules.read_text().splitlines()
        for name in ('qrtr', 'libcomposite', 'usb_f_acm', 'usb_f_ncm'):
            self.assertLess(names.index(name), names.index('ath11k_pci'))
        qrtr = dest / 'kernel/net/qrtr/qrtr.ko'
        self.assertEqual(qrtr.read_bytes(), b'net/qrtr/qrtr')
        qrtr.write_bytes(b'wrong')
        with self.assertRaises(ValueError):
            builder['prepare_early_modules'](source, dest, modules)

    def test_package_inventory_without_dpkg_query(self):
        inventory = runpy.run_path(str(Path(__file__).parents[1] / 'build-umi-official.py'))[
            'package_inventory']
        with patch('shutil.which', return_value=None):
            packages, status = inventory()
        self.assertIn('NOT AVAILABLE', packages)
        self.assertEqual(status, 'unavailable: dpkg-query not installed')

    def test_pwrkey_pon_module_does_not_require_unexported_reboot_mode(self):
        builder = runpy.run_path(str(Path(__file__).parents[1] / 'build-umi-official.py'))
        source = self.root / 'qcom-pon.c'
        source.write_text('''#include <linux/reboot-mode.h>
struct qcom_pon {
	struct reboot_mode_driver reboot_mode;
	long reason_shift;
};
static int qcom_pon_reboot_mode_write(struct reboot_mode_driver *reboot,
					    unsigned int magic)
{
	return 0;
}

static int qcom_pon_probe(struct platform_device *pdev)
{
	long reason_shift;
	reason_shift = (long)of_device_get_match_data(&pdev->dev);

	if (reason_shift != NO_REASON_SHIFT) {
		devm_reboot_mode_register(&pdev->dev, &pon->reboot_mode);
	}
	platform_set_drvdata(pdev, pon);
	return devm_of_platform_populate(&pdev->dev);
}
''')
        builder['pwrkey_only_pon'](source)
        text = source.read_text()
        self.assertNotIn('reboot-mode.h', text)
        self.assertNotIn('devm_reboot_mode_register', text)
        self.assertIn('devm_of_platform_populate', text)

    def test_network_overlay_keeps_usb_profile_static_and_bundles_files(self):
        builder = runpy.run_path(str(Path(__file__).parents[1] / 'build-umi-official.py'))
        archive = self.root / 'rootfs-network-overlay.tar'
        files = builder['network_support_bundle'](archive)
        with __import__('tarfile').open(archive) as tar:
            names = set(tar.getnames())
            connection = tar.extractfile(
                'etc/NetworkManager/system-connections/umi-usb-setup.nmconnection').read()
        self.assertEqual(len(files), 5)
        self.assertIn('usr/local/sbin/umi-usb-network', names)
        self.assertIn(b'method=manual', connection)
        self.assertNotIn(b'method=auto', connection)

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
        check = runpy.run_path(str(Path(__file__).parents[1] / 'build-umi-official.py'))['check_versions']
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


if __name__ == '__main__':
    unittest.main()
