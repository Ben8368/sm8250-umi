"""Synthetic charging RAM image build handoff; never uses vendor images or a device."""
from pathlib import Path
import gzip
import hashlib
import os
import runpy
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[3]
PACK = 'tools/build/pack-charging-lab.sh'
FORMAT = 'boot/formats/android-boot-v2/pack-abl-v2.py'
DTBO_CHECK = 'devices/xiaomi/umi/boot/abl/tools/check-installed-dtbo.py'
LAB = 'platforms/qualcomm/sm8250/sources/board-lab'
FLAGS = ('CHARGER_UMI_RX1619', 'UMI_RX_LINK', 'UMI_RX_EPP', 'UMI_RX_BUCK')
IMAGE = 'arch/arm64/boot/Image'
PAYLOAD = (IMAGE, 'boot-csot.dtb', 'native-display-cmdline')


def write(root, rel, data):
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(data.encode() if isinstance(data, str) else data)
    return p


def checksum(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def seal(root, names, manifest='SHA256SUMS'):
    return write(root, manifest, ''.join(f'{checksum(root / n)}  {n}\n' for n in sorted(names)))


def dtc(text):
    return subprocess.check_output(['dtc', '-q', '-@', '-O', 'dtb'], input=text.encode())


@unittest.skipUnless(sys.platform.startswith('linux'), 'Linux charging lab tools')
class ChargingLabPackTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.repo = self.root / 'repo'
        self.work = self.repo / 'lab-work'  # Exercise supported in-tree build output.
        self.evidence = self.work / 'evidence'
        self.kout = self.work / 'kernel/csot-out'
        self.out = self.root / 'packed'
        for rel in (PACK, FORMAT, DTBO_CHECK, 'tools/build/charging-lab-evidence.py',
                    'tools/build/project_checkout.py',
                    f'{LAB}/tools/make_initramfs.py'):
            write(self.repo, rel, (ROOT / rel).read_bytes())
        write(self.repo, f'{LAB}/kernel/rescue.c', 'int main(void) { return 0; }\n')
        write(self.repo, f'{LAB}/tools/source_layout.py', 'RESCUE_FILES = ("rescue.c",)\n')
        # The real packer still validates the donor SHA and Android v2 layout.
        header = bytearray(4096)
        header[:8] = b'ANDROID!'
        struct.pack_into('<10I', header, 8, 0, 0x8000, 0, 0x20000, 0, 0, 0, 4096, 2, 0)
        struct.pack_into('<IQIIQ', header, 1632, 0, 0, 1660, 0, 0x40000)
        self.donor = write(self.work, 'donor.img', header)
        write(self.repo, 'platforms/qualcomm/sm8250/kernel/source.sh',
              f'umi_boot_donor_url=fixture/donor.img\numi_boot_donor_sha256={checksum(self.donor)}\n')
        self.git('init', '-q')
        self.git('add', 'tools', 'devices', 'platforms', 'boot')
        self.commit('fixture')
        argv = '#!/usr/bin/env python3\nfrom pathlib import Path\nimport sys\na = sys.argv\n'
        self.stub('fixture-gcc', argv + '''if '--version' in a:
    print('synthetic test compiler')
else:
    assert Path(a[-1]).name == 'rescue.c'
    Path(a[a.index('-o')+1]).write_bytes(b'fixture init')
''')
        self.stub('unpack_bootimg', argv + f'''import runpy
unpack = runpy.run_path({str(self.repo / FORMAT)!r})['split_boot']
_, *parts = unpack(Path(a[a.index('--boot_img')+1]).read_bytes())
out = Path(a[a.index('--out')+1]); out.mkdir()
for name, part in zip(('kernel', 'ramdisk', 'dtb'), parts):
    (out / name).write_bytes(part)
''')
        # With a deliberately tiny load window, do not depend on host libdeflate installation.
        self.stub('libdeflate-gzip', '#!/usr/bin/env sh\nexec gzip -nc\n')
        base = dtc('/dts-v1/; / { quarantine: abl_ovf { status = "disabled"; }; };')
        overlay = dtc('/dts-v1/; /plugin/; / { fragment@0 { target = <&quarantine>; '
                      '__overlay__ { fixture = <1>; }; }; };')
        table = struct.pack('>8I', 0xD7B7AB1E, 64 + len(overlay), 32, 32, 1, 32, 4096, 0)
        self.dtbo = write(self.root, 'stock.dtbo', table + struct.pack('>8I', len(overlay), 64, *[0]*6) + overlay)
        contents = {IMAGE: b'synthetic ARM64 kernel image', 'boot-csot.dtb': base,
                    'native-display-cmdline': 'rdinit=/init\n',
                    'include/config/kernel.release': '6.18.67-csot-lab\n'}
        for name, data in contents.items():
            self.kernel_file(name, data)
        for name, data in {'kernel-source.tsv': '6.18.67\t' + '1'*40 + '\n',
                           'armbian-patches.tsv': 'fixture\n'}.items():
            write(self.kout, name, data)
            write(self.evidence, name, data)
        write(self.kout, 'refresh', '90\n')
        write(self.evidence, 'profile', 'lab-90\n')
        write(self.evidence, 'project.sha', self.git('rev-parse', 'HEAD'))
        write(self.evidence, 'project-status.txt', '')
        write(self.evidence, 'kernel-toolchain.txt', 'fixture compiler\n')
        write(self.evidence, 'build.log', 'synthetic kernel build passed\n')
        self.select('off')
        self.seal_payload()

    def git(self, *args):
        return subprocess.check_output(['git', '-C', self.repo, *args], text=True)

    def commit(self, msg):
        self.git('-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.invalid',
                 '-c', 'commit.gpgsign=false', 'commit', '-qm', msg)

    def stub(self, name, text):
        write(self.root, f'bin/{name}', text).chmod(0o755)

    def kernel_file(self, name, data):
        write(self.kout, name, data)
        write(self.evidence / 'kernel', name, data)

    def seal_payload(self):
        self.kernel_file('SHA256SUMS', seal(self.kout, PAYLOAD).read_bytes())
        self.seal_metadata()

    def seal_metadata(self, exclude=()):
        seal(self.evidence, {p.relative_to(self.evidence).as_posix() for p in self.evidence.iterdir()
                            if p.is_file() and p.name not in ('SHA256SUMS', *exclude)}
             | {'kernel/.config', 'kernel/include/config/kernel.release', 'kernel/SHA256SUMS'})

    def select(self, profile):
        count = ('off', 'observe', 'link', 'epp', 'buck').index(profile)
        enabled = set(FLAGS[:count])
        if profile == 'observe':
            enabled.add('UMI_RX_DIAGNOSTIC')
        symbols = (*FLAGS, 'UMI_RX_DIAGNOSTIC')
        # Model olddefconfig: dependency-hidden symbols are absent; visible
        # disabled symbols can still be explicitly unset.
        visible_unset = dict(off='CHARGER_UMI_RX1619', observe='UMI_RX_LINK', link='UMI_RX_EPP', epp='UMI_RX_BUCK')
        config = ''.join(f'CONFIG_{key}=y\n' for key in symbols if key in enabled)
        if profile in visible_unset:
            config += f'# CONFIG_{visible_unset[profile]} is not set\n'
        self.kernel_file('.config', config)
        write(self.kout, 'wireless-rx-profile', profile + '\n')
        write(self.evidence, 'wireless-rx-profile', profile + '\n')
        if count:
            sources = ['board-lab-inputs/kernel/power/binding,fixture.yaml', *(
                'linux/drivers/power/supply/umi-wired/' + n for n in ('rx1619.c', 'rx1619-mailbox.h'))]
            for name in sources:
                write(self.work / 'kernel', name, 'fixture\n')
            name = 'wireless-rx-source.sha256'
            seal(self.work / 'kernel', sources, f'csot-out/{name}')
            write(self.evidence, name, (self.kout / name).read_bytes())
        if (self.kout / 'SHA256SUMS').exists():
            self.seal_metadata()

    def pack(self, index='0'):
        env = dict(os.environ, PATH=str(self.root / 'bin') + ':' + os.environ['PATH'], CROSS_COMPILE='fixture-')
        return subprocess.run(['bash', self.repo / PACK, self.work, self.dtbo, index, self.out],
                              env=env, capture_output=True, text=True)

    def rejected(self, why, index='0'):
        result = self.pack(index)
        self.assertNotEqual(result.returncode, 0, result.stdout)
        self.assertIn(why, result.stderr)
        self.assertFalse(self.out.exists())
        self.assertFalse(list(self.root.glob('packed.work.*')))

    def test_build_pack_unpack_and_seal_both_variants(self):
        fmt = runpy.run_path(str(self.repo / FORMAT))
        for rx in ('off', 'buck'):
            with self.subTest(rx=rx):
                self.select(rx)
                self.out = self.root / f'packed-{rx}'
                result = self.pack()
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                boot = self.out / f'boot-umi-lab-90-rx-{rx}.img'
                _, kernel, initrd, dtb = fmt['split_boot'](boot.read_bytes())
                self.assertEqual(gzip.decompress(kernel), (self.kout / IMAGE).read_bytes())
                self.assertIn(b'fixture init', gzip.decompress(initrd))
                self.assertEqual(dtb, (self.kout / 'boot-csot.dtb').read_bytes())
                self.assertIn('overlay preflight passed', (self.out / 'dtbo-preflight.txt').read_text())
                entries = (self.out / 'SHA256SUMS').read_text().splitlines()
                self.assertEqual({n.split('  ./', 1)[1] for n in entries},
                                 {p.name for p in self.out.iterdir() if p.name != 'SHA256SUMS'})
                subprocess.run(['sha256sum', '--quiet', '-c', 'SHA256SUMS'], cwd=self.out, check=True)

    def test_active_config_matches_each_profile_including_observe_interlock(self):
        for rx in ('observe', 'link', 'epp'):
            with self.subTest(rx=rx):
                self.select(rx)
                self.out = self.root / f'packed-{rx}'
                result = self.pack()
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.select('observe')
        self.out = self.root / 'packed'
        self.kernel_file('.config', 'CONFIG_CHARGER_UMI_RX1619=y\n'
                                    '# CONFIG_UMI_RX_LINK is not set\n'
                                    '# CONFIG_UMI_RX_EPP is not set\n'
                                    '# CONFIG_UMI_RX_BUCK is not set\n'
                                    '# CONFIG_UMI_RX_DIAGNOSTIC is not set\n')
        self.seal_metadata()
        self.rejected('CONFIG_UMI_RX_DIAGNOSTIC')

    def test_missing_or_invalid_enabled_symbols_are_rejected(self):
        self.select('buck')
        for receiver in ('', 'CONFIG_CHARGER_UMI_RX1619=m\n', '# CONFIG_CHARGER_UMI_RX1619 is not set\n'):
            with self.subTest(receiver=receiver):
                self.kernel_file('.config', receiver + 'CONFIG_UMI_RX_LINK=y\n'
                                            'CONFIG_UMI_RX_EPP=y\nCONFIG_UMI_RX_BUCK=y\n')
                self.seal_metadata()
                self.rejected('CONFIG_CHARGER_UMI_RX1619')

    def test_duplicate_or_enabled_disabled_symbols_are_rejected(self):
        for link in ('# CONFIG_UMI_RX_LINK is not set\n' * 2, 'CONFIG_UMI_RX_LINK=y\n'):
            with self.subTest(link=link):
                self.kernel_file('.config', '# CONFIG_CHARGER_UMI_RX1619 is not set\n' + link)
                self.seal_metadata()
                self.rejected('CONFIG_UMI_RX_LINK')

    def test_build_log_is_required_and_included_in_final_bundle(self):
        (self.evidence / 'build.log').unlink()
        self.seal_metadata()
        self.rejected('missing or empty lab kernel build log')
        write(self.evidence, 'build.log', 'reconstructed only for test\n')
        self.seal_metadata()
        result = self.pack()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        entries = (self.out / 'SHA256SUMS').read_text()
        self.assertIn('  ./build.log', entries)

    def test_missing_build_manifest_or_unsealed_profile(self):
        (self.evidence / 'SHA256SUMS').unlink()
        self.rejected('SHA256SUMS')
        self.seal_metadata(exclude=('wireless-rx-profile',))
        self.rejected('missing=[\'wireless-rx-profile\']')

    def test_profile_tamper_and_mode_mislabel(self):
        self.select('buck')
        write(self.evidence, 'wireless-rx-profile', 'off\n')
        self.rejected('checksum mismatch for wireless-rx-profile')
        self.seal_metadata()
        self.rejected('kernel build and evidence disagree: wireless-rx-profile')
        write(self.kout, 'wireless-rx-profile', 'off\n')
        self.rejected('RX profile off disagrees with effective .config')

    def test_missing_active_source_checksums_or_changed_staged_driver(self):
        self.select('link')
        self.seal_metadata(exclude=('wireless-rx-source.sha256',))
        self.rejected('missing wireless source checksums')
        self.seal_metadata()
        write(self.work / 'kernel', 'linux/drivers/power/supply/umi-wired/rx1619.c', 'changed\n')
        self.rejected('checksum mismatch for linux/drivers/power/supply/umi-wired/rx1619.c')

    def test_dirty_source_and_different_head(self):
        source = write(self.repo, f'{LAB}/kernel/rescue.c', 'changed\n')
        self.rejected('require a clean source checkout')
        self.git('add', source)
        self.commit('different source')
        self.rejected('project SHA does not match')

    def test_bad_dtbo_leaves_no_output(self):
        self.rejected('DTBO preflight failed (index 1)', index='1')
        overlay = dtc('/dts-v1/; /plugin/; / { fragment@0 { target-path = "/"; '
                      '__overlay__ { fixture = <1>; }; }; };')
        table = struct.pack('>8I', 0xD7B7AB1E, 64 + len(overlay), 32, 32, 1, 32, 4096, 0)
        self.dtbo.write_bytes(table + struct.pack('>8I', len(overlay), 64, *[0]*6) + overlay)
        self.rejected('overlay modified the live hardware tree')

    def test_unsealed_compiled_config_and_payload_are_rejected(self):
        write(self.evidence / 'kernel', '.config', 'CONFIG_UMI_RX_BUCK=y\n')
        self.rejected('checksum mismatch for kernel/.config')
        self.select('off')
        self.kernel_file(IMAGE, b'changed payload after build')
        self.seal_metadata()
        self.rejected('checksum mismatch for arch/arm64/boot/Image')

    def test_segment_outside_donor_load_window(self):
        # Even a valid compressed header cannot fit in this eight-byte window.
        header = bytearray(self.donor.read_bytes())
        struct.pack_into('<I', header, 20, 0x8008)
        self.donor.write_bytes(header)
        src = 'platforms/qualcomm/sm8250/kernel/source.sh'
        write(self.repo, src, f'umi_boot_donor_url=fixture/donor.img\numi_boot_donor_sha256={checksum(self.donor)}\n')
        self.git('add', src)
        self.commit('synthetic small window')
        write(self.evidence, 'project.sha', self.git('rev-parse', 'HEAD'))
        self.seal_metadata()
        self.rejected('boot segments overlap')


if __name__ == '__main__':
    unittest.main()
