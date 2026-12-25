# SPDX-License-Identifier: GPL-2.0-only
"""Reproducible compatibility steps for the experimental c1193 slot."""
import hashlib
import io
import struct
import tarfile
from pathlib import Path

MSM_ORIGINAL_SHA256 = 'b8908e99d5f957c192a0aac5962a0bf76c24bf286398e588fcc4e1298598e184'
MSM_PATCHED_SHA256 = '6b0dbb489f5602a9472edd8f5b62879cbd5cb6cd8ee377e3e69417c70f9e8510'
# This generic ZAP reaches PAS init and returns -EINVAL on Umi.
ZAP_PAS_REJECTED = '0624d84e0ecc5e08dce55e33c4e0e34a4c1221bb8b9b2716c699a2cb79fe99de'
FIRMWARE_FILES = ('qcom/a650_sqe.fw', 'qcom/a650_gmu.bin')
ZAP_UMI = 'qcom/sm8250/xiaomi/umi/a650_zap.mbn'
ZAP_RUNTIME = 'qcom/sm8250/a650_zap.mbn'


def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def patch_msm_bytes(data):
    """Set FBINFO_VIRTFB on the c1193 msm fbdev info after drm_fb_helper_fill_info."""
    data = bytearray(data)
    if data[:4] != b'\x7fELF' or data[4] != 2:
        raise ValueError('expected a 64-bit ELF module')
    if hashlib.sha256(data).hexdigest() == MSM_PATCHED_SHA256:
        return bytes(data)
    if hashlib.sha256(data).hexdigest() != MSM_ORIGINAL_SHA256:
        raise ValueError('msm.ko differs from the verified c1193 module')
    e_shoff = struct.unpack_from('<Q', data, 0x28)[0]
    e_shentsize = struct.unpack_from('<H', data, 0x3a)[0]
    e_shnum = struct.unpack_from('<H', data, 0x3c)[0]
    if e_shentsize != 64:
        raise ValueError('unexpected section header size')
    sections = []
    for index in range(e_shnum):
        offset = e_shoff + index * 64
        sections.append([offset, *struct.unpack_from('<IIQQQQIIQQ', data, offset)])
    shstr = sections[struct.unpack_from('<H', data, 0x3e)[0]]
    for section in sections:
        start = shstr[5] + section[1]
        section.append(data[start:data.index(b'\0', start)].decode())
    text = next(s for s in sections if s[-1] == '.text')
    rela = next(s for s in sections if s[-1] == '.rela.text')
    text_off, text_size = text[5], text[6]
    if (text_off != 0x40 or text_size != 0xa8e80
            or data[text_off + 0x187b4:text_off + 0x187b8] != bytes.fromhex('00000094')):
        raise ValueError('unexpected msm fbdev probe layout')
    relocation = None
    for index in range(rela[6] // 24):
        offset = rela[5] + index * 24
        if struct.unpack_from('<Q', data, offset)[0] == 0x187b4:
            relocation = offset
            break
    if relocation is None:
        raise ValueError('missing msm fbdev fill_info relocation')
    cave = text_size
    struct.pack_into('<Q', data, relocation, cave)
    delta = cave - 0x187b4
    if not -(1 << 25) <= delta >> 2 < (1 << 25):
        raise ValueError('branch out of range')
    data[text_off + 0x187b4:text_off + 0x187b8] = struct.pack(
        '<I', 0x94000000 | ((delta >> 2) & 0x03ffffff))
    back = 0x187b8 - (cave + 16)
    code = struct.pack(
        '<IIIII', 0x94000000, 0xb9400a81, 0x321e0021, 0xb9000a81,
        0x14000000 | ((back >> 2) & 0x03ffffff)) + b'\x1f\x20\x03\xd5'
    data[text_off + text_size:text_off + text_size] = code
    for section in sections:
        if section[5] >= text_off + text_size and section[2] != 8:
            section[5] += len(code)
    text[6] += len(code)
    new_shoff = e_shoff + len(code)
    struct.pack_into('<Q', data, 0x28, new_shoff)
    for section in sections:
        struct.pack_into('<IIQQQQIIQQ', data, new_shoff + section[0] - e_shoff,
                         *section[1:11])
    if hashlib.sha256(data).hexdigest() != MSM_PATCHED_SHA256:
        raise ValueError('msm patch digest mismatch')
    return bytes(data)


def patch_msm_fbdev(tree, release):
    path = tree / 'usr/lib/modules' / release / 'kernel/drivers/gpu/drm/msm/msm.ko'
    if sha(path) == MSM_PATCHED_SHA256:
        return dict(original_sha256=MSM_ORIGINAL_SHA256, patched_sha256=MSM_PATCHED_SHA256)
    path.write_bytes(patch_msm_bytes(path.read_bytes()))
    return dict(original_sha256=MSM_ORIGINAL_SHA256, patched_sha256=MSM_PATCHED_SHA256)


def load_firmware(archive, expected_sha256):
    archive = Path(archive)
    if sha(archive) != expected_sha256:
        raise ValueError('unrecognized Umi firmware archive')
    with tarfile.open(archive, 'r:') as tar:
        entries = {}
        for member in tar.getmembers():
            name = member.name.removeprefix('./')
            if member.isfile() and name.startswith('qcom/'):
                entries[name] = member
        selected = {}
        for name in FIRMWARE_FILES:
            if name not in entries or not 0 < entries[name].size <= 16 << 20:
                raise ValueError(f'missing firmware {name}')
            selected[name] = tar.extractfile(entries[name]).read()
        zap = ZAP_UMI if ZAP_UMI in entries else ZAP_RUNTIME
        if zap not in entries or not 0 < entries[zap].size <= 16 << 20:
            raise ValueError('missing Umi ZAP firmware')
        data = tar.extractfile(entries[zap]).read()
        if hashlib.sha256(data).hexdigest() == ZAP_PAS_REJECTED:
            raise ValueError('rejected generic ZAP firmware for Umi')
        selected[ZAP_RUNTIME] = data
    return selected


def install_firmware(stage, files):
    for name, data in files.items():
        path = stage / 'usr/lib/firmware' / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)


def canonical_runtime_dtb(source, dest, output):
    import shutil
    shutil.copyfile(source, dest)
    output('fdtput', '-t', 's', str(dest), '/', 'compatible',
           'qcom,kona-mtp', 'qcom,kona', 'qcom,mtp', 'qcom,sm8250')
    if output('fdtget', '-t', 's', str(dest), '/', 'compatible') != (
            'qcom,kona-mtp qcom,kona qcom,mtp qcom,sm8250'):
        raise ValueError('failed to set canonical Umi root compatible')


def network_support_bundle(repo, destination):
    overlay = repo / 'devices/xiaomi/umi/rootfs-overlay'
    names = {'etc/NetworkManager/conf.d/90-umi-usb-setup.conf': 0o644,
             'etc/systemd/network/10-umi-usb-setup.link': 0o644,
             'usr/lib/systemd/system/umi-usb-network.service': 0o644,
             'usr/local/sbin/umi-usb-network': 0o755}
    files = {name: (overlay / name, mode) for name, mode in names.items()}
    timeout = 'etc/systemd/system/NetworkManager-wait-online.service.d/50-umi-timeout.conf'
    files[timeout] = (repo / 'distributions/fnos/overlays/c1193' / timeout, 0o644)
    digests = {}
    with tarfile.open(destination, 'x') as tar:
        for name, (path, mode) in files.items():
            if path.is_symlink() or not path.is_file():
                raise ValueError(f'missing safe USB network support file: {name}')
            data = path.read_bytes()
            member = tarfile.TarInfo(name)
            member.mode = mode
            member.size = len(data)
            tar.addfile(member, io.BytesIO(data))
            digests[name] = hashlib.sha256(data).hexdigest()
    return digests
